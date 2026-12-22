"""Approval-bound Stripe test payments and synthetic order reconciliation."""

import hashlib
import hmac
import json
import os
import re
import time

from fastapi import HTTPException
from sqlalchemy import select

from . import commerce as c, stripe_test
from .models import Order, PaymentAttempt, StripeWebhookEvent, User, now

CARDS = {"success": "pm_card_visa", "decline": "pm_card_chargeDeclined"}
TERMINAL = {"PAID", "DECLINED", "CANCELLED", "REFUNDED"}

def enabled():
    return os.getenv("STRIPE_TEST_PAYMENTS", "").lower() == "true"

def require_enabled():
    if not enabled():
        c.fail("TEST_PAYMENT_DISABLED", "Stripe test payments are disabled.", 404)

def provider(*args, **kwargs):
    try:
        return stripe_test.request(*args, **kwargs)
    except stripe_test.StripeError:
        c.fail("STRIPE_UNAVAILABLE", "Stripe test payment state could not be verified. Retry the same checkout.", 503)

def lock_database(db):
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")

def lock_user(db, user_id):
    return db.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))

def resume_lock(db, user_id, payment_id):
    lock_database(db)
    user = lock_user(db, user_id)
    return user, db.get(PaymentAttempt, payment_id, populate_existing=True)

def view(db, attempt):
    order = db.get(Order, attempt.order_id) if attempt.order_id else None
    return {"payment_id": attempt.id, "status": attempt.status, "reason": attempt.reason,
            "amount_paise": attempt.amount_paise, "currency": "inr", "test_mode": True,
            "order": c.order_view(order) if order else None}

def owned(db, user, payment_id):
    attempt = db.get(PaymentAttempt, payment_id)
    if attempt is None or attempt.user_id != user.id:
        c.fail("NOT_FOUND", "Payment not found.", 404)
    return attempt

def start(db, user, confirmation_id, card, checkout_key=None):
    require_enabled()
    existing = db.scalar(select(PaymentAttempt).where(PaymentAttempt.confirmation_id == confirmation_id,
                                                       PaymentAttempt.user_id == user.id))
    if checkout_key:
        keyed = db.scalar(select(PaymentAttempt).where(PaymentAttempt.user_id == user.id,
                                                       PaymentAttempt.checkout_key == checkout_key))
        if keyed is not None and keyed.confirmation_id != confirmation_id:
            c.fail("IDEMPOTENCY_CONFLICT", "This key is bound to another preview.")
    if existing is not None:
        if card != existing.card:
            c.fail("IDEMPOTENCY_CONFLICT", "Use a fresh preview to change the test card.")
        if existing.status in TERMINAL:
            return view(db, existing)
        return advance(db, user, existing, can_confirm=True)

    active = db.scalar(select(PaymentAttempt.id).where(PaymentAttempt.user_id == user.id,
                       PaymentAttempt.status.in_(["PENDING", "REFUND_PENDING"])).limit(1))
    if active:
        c.fail("PAYMENT_PENDING", "Reconcile the previous payment before starting another.")
    _, snapshot = c.approved_checkout(db, user, confirmation_id)
    amount = c.paise(snapshot["total"])
    if amount <= 0:
        c.fail("INVALID_PAYMENT_AMOUNT", "A positive payable total is required.")
    attempt = PaymentAttempt(user_id=user.id, confirmation_id=confirmation_id, checkout_key=checkout_key,
                             card=card, amount_paise=amount)
    db.add(attempt)
    db.flush()
    uid, pid = user.id, attempt.id
    # Persist the stable provider key before making any remote request.
    db.commit()
    return advance(db, *resume_lock(db, uid, pid), can_confirm=True)

def checkout_problem(db, user, attempt):
    if attempt.cancellation_requested:
        return "CANCEL_REQUESTED"
    try:
        _, snapshot = c.approved_checkout(db, user, attempt.confirmation_id)
        if c.paise(snapshot["total"]) != attempt.amount_paise:
            return "AMOUNT_CHANGED"
    except HTTPException as exc:
        return exc.detail["code"]
    return None

def check_intent(attempt, intent):
    if (intent.get("livemode") is not False or intent.get("object") != "payment_intent"
        or not re.fullmatch(r"pi_[A-Za-z0-9]+", str(intent.get("id", "")))
        or (attempt.intent_id and intent["id"] != attempt.intent_id)
        or intent.get("metadata", {}).get("twiggy_payment_id") != attempt.id):
        c.fail("STRIPE_INTENT_MISMATCH", "Stripe did not return the expected test payment.", 503)

def apply_provider_state(db, user, attempt, intent):
    check_intent(attempt, intent)
    state = intent["status"]
    if state == "succeeded":
        charge = intent.get("latest_charge")
        if not isinstance(charge, str) or not re.fullmatch(r"ch_[A-Za-z0-9]+", charge):
            c.fail("STRIPE_CHARGE_MISSING", "Stripe has not returned a charge reference.", 503)
        attempt.charge_id = charge
        problem = checkout_problem(db, user, attempt) if not attempt.order_id else None
        if (intent.get("amount_received") != attempt.amount_paise or intent.get("amount") != attempt.amount_paise
            or intent.get("currency") != "inr"):
            problem = "AMOUNT_MISMATCH"
        if attempt.cancellation_requested or attempt.status == "REFUND_PENDING" or problem:
            attempt.reason = attempt.reason or problem or "CANCEL_REQUESTED"
            refund(db, attempt, intent)
        elif not attempt.order_id:
            try:
                with db.begin_nested():
                    confirmation, snapshot = c.approved_checkout(db, user, attempt.confirmation_id)
                    order = c.create_approved_order(db, user, confirmation, snapshot)
                    attempt.order_id = order.id
                    attempt.status = "PAID"
            except HTTPException as exc:
                attempt.reason = exc.detail["code"]
                refund(db, attempt, intent)
    elif state == "canceled":
        attempt.status = "CANCELLED"
    elif state == "requires_payment_method" and intent.get("last_payment_error"):
        attempt.status = "DECLINED"
        attempt.reason = "CARD_DECLINED"

def refund(db, attempt, intent):
    attempt.status = "REFUND_PENDING"
    if attempt.refund_id:
        response = provider("GET", f"/refunds/{attempt.refund_id}")
    else:
        response = provider("POST", "/refunds", key=f"twiggy-refund-{attempt.id}",
                            data={"payment_intent": attempt.intent_id, "metadata[twiggy_payment_id]": attempt.id})
    if (response.get("payment_intent") != attempt.intent_id
        or response.get("amount") != intent.get("amount_received") or response.get("currency") != intent.get("currency")
        or not re.fullmatch(r"re_[A-Za-z0-9]+", str(response.get("id", "")))):
        c.fail("STRIPE_REFUND_MISMATCH", "Stripe did not return the expected full refund.", 503)
    attempt.refund_id = response["id"]
    if response.get("status") == "succeeded":
        attempt.status = "REFUNDED"
    elif response.get("status") in {"failed", "canceled"}:
        attempt.reason = "REFUND_REQUIRES_REVIEW"
    if attempt.order_id:
        order = db.get(Order, attempt.order_id)
        order.cancelled_at = order.cancelled_at or now()

def advance(db, user, attempt, *, can_confirm=False, commit=True):
    if attempt.status in TERMINAL and not (attempt.status == "PAID" and attempt.cancellation_requested):
        return view(db, attempt)
    if attempt.intent_id is None:
        if problem := checkout_problem(db, user, attempt):
            attempt.status, attempt.reason = "CANCELLED", problem
            if commit:
                db.commit()
            return view(db, attempt)
        if not can_confirm:
            return view(db, attempt)
        intent = provider("POST", "/payment_intents", key=f"twiggy-create-{attempt.id}", data={
            "amount": attempt.amount_paise, "currency": "inr", "payment_method_types[]": "card",
            "metadata[twiggy_payment_id]": attempt.id,
        })
        check_intent(attempt, intent)
        attempt.intent_id = intent["id"]
        uid, pid = user.id, attempt.id
        # A confirm may succeed even if its response is lost. Save its target first.
        db.commit()
        user, attempt = resume_lock(db, uid, pid)
    intent = provider("GET", f"/payment_intents/{attempt.intent_id}")
    check_intent(attempt, intent)
    already_declined = intent["status"] == "requires_payment_method" and intent.get("last_payment_error")
    if intent["status"] in {"requires_confirmation", "requires_payment_method", "requires_action"} and not already_declined:
        if problem := checkout_problem(db, user, attempt):
            attempt.reason = problem
            intent = provider("POST", f"/payment_intents/{attempt.intent_id}/cancel", key=f"twiggy-cancel-{attempt.id}")
        elif can_confirm and intent["status"] != "requires_action":
            if intent.get("amount") != attempt.amount_paise or intent.get("currency") != "inr":
                c.fail("STRIPE_AMOUNT_MISMATCH", "Stripe amount differs from the approved preview.", 503)
            try:
                intent = stripe_test.request("POST", f"/payment_intents/{attempt.intent_id}/confirm",
                                             key=f"twiggy-confirm-{attempt.id}", data={
                                                 "payment_method": CARDS[attempt.card],
                                                 "error_on_requires_action": "true",
                                             })
            except stripe_test.StripeError as exc:
                if exc.code not in {"card_declined", "authentication_required"}:
                    c.fail("STRIPE_UNAVAILABLE", "Stripe response was inconclusive. Retry the same checkout.", 503)
                intent = provider("GET", f"/payment_intents/{attempt.intent_id}")
    apply_provider_state(db, user, attempt, intent)
    if commit:
        db.commit()
    return view(db, attempt)

def cancel(db, user, attempt):
    require_enabled()
    if attempt.status in {"CANCELLED", "REFUNDED", "DECLINED"}:
        return view(db, attempt)
    attempt.cancellation_requested = True
    uid, pid = user.id, attempt.id
    db.commit()
    return advance(db, *resume_lock(db, uid, pid))

def cancel_order(db, user, order_id):
    attempt = db.scalar(select(PaymentAttempt).where(PaymentAttempt.user_id == user.id,
                                                     PaymentAttempt.order_id == order_id))
    if attempt is None:
        return c.cancel_order(db, user, order_id)
    return cancel(db, user, attempt)["order"]

def verify_webhook(raw, header, secret, *, timestamp=None):
    if not secret or not secret.startswith("whsec_"):
        c.fail("WEBHOOK_NOT_CONFIGURED", "Stripe webhook verification is unavailable.", 503)
    try:
        pieces = [part.split("=", 1) for part in header.split(",")]
        stamp, = [value for field, value in pieces if field == "t"]
        signatures = [value for field, value in pieces if field == "v1"]
        if abs((time.time() if timestamp is None else timestamp) - int(stamp)) > 300:
            raise ValueError
        expected = hmac.new(secret.encode(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected, value) for value in signatures):
            raise ValueError
        event = json.loads(raw)
        if event.get("livemode") is not False or event.get("object") != "event":
            raise ValueError
        return event
    except (ValueError, AttributeError, TypeError, UnicodeError):
        c.fail("INVALID_WEBHOOK", "Stripe signature or event is invalid.", 400)

def webhook(db, event):
    event_type = event.get("type")
    if event_type not in {"payment_intent.succeeded", "payment_intent.payment_failed",
                          "payment_intent.canceled", "refund.updated", "refund.created"}:
        return {"status": "ignored"}
    obj = event.get("data", {}).get("object", {})
    payment_id = obj.get("metadata", {}).get("twiggy_payment_id")
    event_id = event.get("id")
    if not isinstance(payment_id, str) or not re.fullmatch(r"evt_[A-Za-z0-9]+", str(event_id)):
        return {"status": "ignored"}
    lock_database(db)
    attempt = db.get(PaymentAttempt, payment_id)
    if not attempt:
        return {"status": "ignored"}
    uid = attempt.user_id
    user = lock_user(db, uid)
    db.refresh(attempt)
    if db.get(StripeWebhookEvent, event_id):
        return {"status": "duplicate"}
    expected_intent = obj.get("payment_intent") if event_type.startswith("refund.") else obj.get("id")
    if attempt.intent_id != expected_intent:
        return {"status": "ignored"}
    # The signed event identifies a payment. Always reconcile against current provider state.
    advance(db, user, attempt, commit=False)
    db.add(StripeWebhookEvent(id=event_id, payment_id=payment_id, event_type=event_type))
    db.commit()
    return {"status": "processed"}
