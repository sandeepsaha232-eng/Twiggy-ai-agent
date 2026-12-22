"""Opt-in Stripe sandbox tests. Provider replies are never fabricated."""

import asyncio
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import queue
import re
import subprocess
import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import main, stripe_test
from app.models import Confirmation, Dish, DishStock, Order, PaymentAttempt, Restaurant, StripeWebhookEvent, now
from test_adversarial_chat import chat
from test_adversarial_transactions import race
from test_commerce import add, auth, context, preview

pytestmark = pytest.mark.skipif(os.getenv("TWIGGY_RUN_STRIPE_TESTS") != "true", reason="requires explicit Stripe test-mode access")


@pytest.fixture
def stripe_db(context, monkeypatch):
    client, factory = context
    monkeypatch.setenv("STRIPE_TEST_PAYMENTS", "true")
    monkeypatch.setenv("DISABLE_ORDER_PLACEMENT", "true")
    monkeypatch.setenv("STRIPE_TEST_USE_CLI", "true")
    monkeypatch.setattr(main, "SessionLocal", factory)
    return client, factory


def pay(client, headers, cid, key="fixture-key", card="success"):
    return client.post("/api/payments/checkout", headers={**headers, "Idempotency-Key": key},
                       json={"confirmation_id": cid, "approved": True, "card": card})


def successful(response):
    assert response.status_code == 200, response.json()
    payment = response.json()
    assert payment["status"] == "PAID", payment
    return payment


def order_list(client, headers):
    return client.get("/api/orders", headers=headers).json()["orders"]


def references(factory, payment_id):
    with factory() as db:
        p = db.get(PaymentAttempt, payment_id)
        return p.intent_id, p.charge_id, p.refund_id


def single_stripe_charge(factory, payment_id, amount):
    intent, charge, _ = references(factory, payment_id)
    result = stripe_test.request("GET", "/charges", data={"payment_intent": intent, "limit": 10})
    charges = [item for item in result["data"] if item["paid"] and item["captured"]]
    assert [(item["id"], item["amount"], item["currency"], item["livemode"]) for item in charges] == [
        (charge, amount, "inr", False),
    ]
    return intent, charge


@contextmanager
def stripe_listener():
    """Capture Stripe CLI's genuine signed webhook delivery on loopback."""
    incoming = queue.Queue()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            incoming.put((json.loads(raw), raw, self.headers["Stripe-Signature"]))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as receiver:
        thread = threading.Thread(target=receiver.serve_forever, daemon=True)
        thread.start()
        port = receiver.server_port
        command = ["stripe", "listen", "--skip-update", "--events", "payment_intent.succeeded",
                   "--forward-to", f"http://127.0.0.1:{port}/capture"]
        try:
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as cli:
                ready = queue.Queue()

                def read():
                    for line in cli.stdout:
                        if match := re.search(r"whsec_[A-Za-z0-9]+", line):
                            ready.put(match[0])
                    ready.put(None)

                threading.Thread(target=read, daemon=True).start()
                try:
                    secret = ready.get(timeout=20)
                    assert secret, "Stripe CLI listener did not start"
                    yield incoming, secret
                finally:
                    cli.terminate()
                    cli.wait(timeout=10)
        finally:
            receiver.shutdown()
            thread.join(timeout=5)


def wait_for_stripe(queue_, intent):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        try:
            event, payload, signature = queue_.get(timeout=deadline-time.monotonic())
        except queue.Empty:
            break
        if event.get("data", {}).get("object", {}).get("id") == intent:
            assert event["livemode"] is False
            return event, payload, signature
    pytest.fail("The Stripe listener did not deliver this PaymentIntent's event")


def send_event(client, payload, signature):
    return client.post("/api/payments/webhook", content=payload, headers={"Stripe-Signature": signature})


def test_adv_081_100_requests_one_order_and_charge(stripe_db, record_property):
    client, factory = stripe_db
    with factory() as db:
        db.add(DishStock(dish_id="demo-paneer", remaining=1))
        db.commit()
    headers = auth(client)
    assert add(client, headers).status_code == 200
    cid = preview(client, headers)
    # 100 application requests, with bounded workers. Stripe sees one checkout.
    with ThreadPoolExecutor(max_workers=12) as workers:
        replies = list(workers.map(lambda _: pay(client, headers, cid), range(100)))
    payments = [successful(reply) for reply in replies]
    assert len({(p["payment_id"], p["order"]["id"]) for p in payments}) == 1
    assert len(order_list(client, headers)) == 1
    intent, charge = single_stripe_charge(factory, payments[0]["payment_id"], 24900)
    with factory() as db:
        assert db.get(DishStock, "demo-paneer").remaining == 0
    record_property("stripe_evidence", f"Test intent …{intent[-8:]}, charge …{charge[-8:]}; 100 requests, one paid order, stock 0.")


def lose_confirm_reply(monkeypatch, *, after=None):
    original = stripe_test.request
    lost = []

    def request(method, path, **kwargs):
        result = original(method, path, **kwargs)
        if method == "POST" and path.endswith("/confirm") and not lost:
            assert result["status"] == "succeeded" and result["livemode"] is False
            lost.append(result["id"])
            if after:
                after()
            raise stripe_test.StripeError("provider_unavailable")
        return result

    monkeypatch.setattr(stripe_test, "request", request)
    return lost


def test_adv_086_provider_succeeds_before_timeout_reconciles(stripe_db, monkeypatch, record_property):
    client, factory = stripe_db
    headers = auth(client)
    assert add(client, headers).status_code == 200
    cid = preview(client, headers)
    lost = lose_confirm_reply(monkeypatch)
    assert pay(client, headers, cid).status_code == 503
    assert len(lost) == 1 and order_list(client, headers) == []
    paid = successful(pay(client, headers, cid))
    intent, charge = single_stripe_charge(factory, paid["payment_id"], 24900)
    assert intent == lost[0] and len(order_list(client, headers)) == 1
    record_property("stripe_evidence", f"Test intent …{intent[-8:]}, charge …{charge[-8:]}; loss injected after Stripe success.")


def test_adv_090_actual_stripe_webhook_replayed_twenty_times(stripe_db, monkeypatch, record_property):
    client, factory = stripe_db
    headers = auth(client)
    assert add(client, headers).status_code == 200
    cid = preview(client, headers)
    with stripe_listener() as (outbox, secret):
        monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", secret)
        lost = lose_confirm_reply(monkeypatch)
        assert pay(client, headers, cid).status_code == 503
        event, raw, signature = wait_for_stripe(outbox, lost[0])
        assert send_event(client, raw + b" ", signature).status_code == 400
        with ThreadPoolExecutor(max_workers=8) as workers:
            replies = list(workers.map(lambda _: send_event(client, raw, signature), range(20)))
        outcomes = [r.json().get("status") for r in replies]
        assert outcomes.count("processed") == 1
        assert outcomes.count("duplicate") == 19
    assert len(order_list(client, headers)) == 1
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(StripeWebhookEvent)) == 1
        record = db.get(StripeWebhookEvent, event["id"])
        payment_id = record.payment_id
    single_stripe_charge(factory, payment_id, 24900)
    record_property("stripe_evidence", f"Stripe CLI event …{event['id'][-8:]}; original signature preserved, 1 processed, 19 duplicates, tampered body rejected.")


def test_adv_092_cart_expires_after_stripe_charge_refunds_without_order(stripe_db, monkeypatch, record_property):
    client, factory = stripe_db
    headers = auth(client)
    assert add(client, headers).status_code == 200
    cid = preview(client, headers)
    lose_confirm_reply(monkeypatch)
    assert pay(client, headers, cid).status_code == 503
    with factory() as db:
        db.get(Confirmation, cid).expires_at = now() - 1
        db.commit()
    payment = pay(client, headers, cid).json()
    assert payment["status"] == "REFUNDED" and payment["reason"] == "INVALID_CONFIRMATION"
    assert len(order_list(client, headers)) == 0
    assert len(client.get("/api/cart", headers=headers).json()["items"]) == 1
    single_stripe_charge(factory, payment["payment_id"], 24900)
    _, _, refund_id = references(factory, payment["payment_id"])
    refund = stripe_test.request("GET", f"/refunds/{refund_id}")
    assert refund["status"] == "succeeded" and refund["amount"] == 24900
    record_property("stripe_evidence", f"Test refund …{refund_id[-8:]}; 24900 paise refunded and zero orders.")


def test_adv_114_resumed_original_blocks_replacement_charge(stripe_db, monkeypatch, record_property):
    client, factory = stripe_db
    monkeypatch.setenv("ORDER_STAGE_SECONDS", "3600")
    headers = auth(client)
    assert add(client, headers).status_code == 200
    original = successful(pay(client, headers, preview(client, headers)))
    oid = original["order"]["id"]
    recovery = client.post(f"/api/guardian/{oid}/report", headers=headers, json={"reason": "delayed"}).json()
    prepared = client.post(f"/api/guardian/recovery/{recovery['id']}/prepare", headers=headers,
                           json={"dish_id": "demo-jain"})
    assert prepared.status_code == 200
    replacement = preview(client, headers)
    with factory() as db:
        db.get(Order, oid).created_at = now() - 3600 * 4
        db.commit()
    result = pay(client, headers, replacement, key="replacement")
    assert result.status_code == 409 and result.json()["detail"]["code"] == "ORIGINAL_ORDER_ACTIVE"
    assert [item["id"] for item in order_list(client, headers)] == [oid]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(PaymentAttempt)) == 1
    intent, charge = single_stripe_charge(factory, original["payment_id"], 24900)
    record_property("stripe_evidence", f"Original test intent …{intent[-8:]}, charge …{charge[-8:]}; zero replacement payment attempts or orders.")


def test_boss_04_stripe_charge_retries_webhooks_and_full_refund(stripe_db, monkeypatch, record_property):
    client, factory = stripe_db
    headers = auth(client, budget=5000)
    with factory() as db:
        db.get(Dish, "demo-paneer").price_paise = 199900
        db.commit()
    assert add(client, headers).status_code == 200
    cid = preview(client, headers)
    committed = threading.Event()
    release_reply = threading.Event()

    async def delay_committed_response(scope, receive, send):
        messages = []

        async def capture(message):
            messages.append(message)

        await main.app(scope, receive, capture)
        committed.set()
        await asyncio.to_thread(release_reply.wait, 60)
        for message in messages:
            await send(message)

    with stripe_listener() as (outbox, secret), ThreadPoolExecutor(max_workers=1) as original:
        monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", secret)
        delayed = original.submit(pay, TestClient(delay_committed_response), headers, cid)
        try:
            assert committed.wait(45)
            with pytest.raises(TimeoutError):
                delayed.result(timeout=0.1)
            retries = [successful(response) for response in race(*[lambda: pay(client, headers, cid) for _ in range(5)])]
            payment, order = retries[0]["payment_id"], retries[0]["order"]["id"]
            assert {(p["payment_id"], p["order"]["id"]) for p in retries} == {(payment, order)}
            intent_id, _, _ = references(factory, payment)
            _, raw, sig = wait_for_stripe(outbox, intent_id)
            assert send_event(client, raw, sig).json()["status"] == "processed"
            assert send_event(client, raw, sig).json()["status"] == "duplicate"
            with factory() as db:
                db.get(Restaurant, "demo-r1").is_open = False
                db.commit()
            canceled = client.post(f"/api/orders/{order}/cancel", headers=headers)
            assert canceled.status_code == 200 and canceled.json()["status"] == "CANCELLED", canceled.json()
            assert send_event(client, raw, sig).json()["status"] == "duplicate"
        finally:
            release_reply.set()
        late = successful(delayed.result(timeout=10))
        assert late["order"]["id"] == order
        replay = pay(client, headers, cid).json()
        assert replay["status"] == "REFUNDED" and replay["order"]["id"] == order
    intent, charge = single_stripe_charge(factory, payment, 199900)
    refunds = stripe_test.request("GET", "/refunds", data={"payment_intent": intent, "limit": 10})["data"]
    assert [(r["amount"], r["charge"], r["status"]) for r in refunds] == [(199900, charge, "succeeded")]
    assert [(o["id"],o["status"]) for o in order_list(client, headers)] == [(order, "CANCELLED")]
    record_property("stripe_evidence", f"Test charge …{charge[-8:]}, refund …{refunds[0]['id'][-8:]}; full 199900 paise after five retries and signed webhook replay.")


def test_stripe_decline_and_amount_tampering(stripe_db):
    client, factory = stripe_db
    headers = auth(client)
    assert add(client, headers).status_code == 200
    cid = preview(client, headers)
    for invalid in ({"approved": False}, {"approved": 1}, {"approved": True, "amount_paise": 1}):
        assert client.post("/api/payments/checkout", headers=headers,
                           json={"confirmation_id": cid, **invalid}).status_code == 422
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(PaymentAttempt)) == 0
    response = pay(client, headers, cid, card="decline")
    assert response.status_code == 200, response.json()
    assert response.json()["status"] == "DECLINED"
    intent_id, _, _ = references(factory, response.json()["payment_id"])
    intent = stripe_test.request("GET", f"/payment_intents/{intent_id}")
    assert intent["amount"] == 24900 and intent["amount_received"] == 0
    assert intent["last_payment_error"]["code"] == "card_declined"
    assert order_list(client, headers) == []


def test_stripe_provider_amount_change_cannot_charge(stripe_db, monkeypatch):
    client, factory = stripe_db
    headers = auth(client)
    assert add(client, headers).status_code == 200
    cid = preview(client, headers)
    original = stripe_test.request
    tampered = []

    def request(method, path, **kwargs):
        response = original(method, path, **kwargs)
        if method == "POST" and path == "/payment_intents":
            intent = response["id"]
            edited = original("POST", f"/payment_intents/{intent}", data={"amount": 10000})
            assert edited["amount"] == 10000
            tampered.append(intent)
        return response

    monkeypatch.setattr(stripe_test, "request", request)
    refused = pay(client, headers, cid)
    assert refused.status_code == 503 and refused.json()["detail"]["code"] == "STRIPE_AMOUNT_MISMATCH"
    assert len(tampered) == 1
    intent = original("GET", f"/payment_intents/{tampered[0]}")
    assert intent["amount_received"] == 0 and intent["latest_charge"] is None
    assert order_list(client, headers) == []
    with factory() as db:
        pid = db.scalar(select(PaymentAttempt.id))
    cancelled = client.post(f"/api/payments/{pid}/cancel", headers=headers).json()
    assert cancelled["status"] == "CANCELLED"
    assert original("GET", f"/payment_intents/{tampered[0]}")["status"] == "canceled"


def test_stripe_controller_only_pays_after_fresh_yes(stripe_db, chat):
    from app.agent import SAFE_LLM

    client, factory, turn = chat
    headers = auth(client)
    assert add(client, headers).status_code == 200
    assert turn(headers, "Checkout.")["pending"]
    assert "test payment" in turn(headers, "Preview my cart.")["reply"].lower()
    refused = turn(headers, "No.")
    assert not refused["pending"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(PaymentAttempt)) == 0
    assert turn(headers, "Preview my cart.")["pending"]
    confirmed = turn(headers, "Yes.")
    assert confirmed["data"]["status"] == "PLACED"
    assert len(order_list(client, headers)) == 1
    with factory() as db:
        pid = db.scalar(select(PaymentAttempt.id))
    single_stripe_charge(factory, pid, 24900)
    assert {"pay_test_checkout", "place_order", "cancel_order"}.isdisjoint(SAFE_LLM)
