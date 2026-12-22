"""Stripe API transport restricted to test-mode credentials and objects."""

import json
import os
import subprocess

import httpx

API_VERSION = "2024-06-20"

class StripeError(Exception):
    def __init__(self, code, intent=None):
        super().__init__(code)
        self.code = code
        self.intent = intent


def request(method, path, *, data=None, key=None):
    secret = os.getenv("STRIPE_SECRET_KEY") or os.getenv("STRIPE_API_KEY")
    if secret:
        if not secret.startswith(("sk_test_", "rk_test_")):
            raise StripeError("test_key_required")
        headers = {"Stripe-Version": API_VERSION}
        if key:
            headers["Idempotency-Key"] = key
        try:
            with httpx.Client(timeout=15, trust_env=False) as client:
                fields = {"params": data} if method == "GET" else {"data": data}
                response = client.request(method, "https://api.stripe.com/v1" + path,
                                          auth=(secret, ""), headers=headers, **fields)
            body = response.json()
        except (httpx.HTTPError, ValueError):
            raise StripeError("provider_unavailable") from None
    elif os.getenv("STRIPE_TEST_USE_CLI") == "true":
        # The CLI defaults to test mode. Never pass --live or an API key on argv.
        command = ["stripe", method.lower(), "/v1" + path, "--stripe-version", API_VERSION]
        for name, value in (data or {}).items():
            command.extend(("-d", f"{name}={value}"))
        if key:
            command.extend(("--idempotency", key))
        try:
            completed = subprocess.run(command, capture_output=True, text=True, timeout=18)
            body = json.loads(completed.stdout)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            raise StripeError("provider_unavailable") from None
        if completed.returncode and "error" not in body:
            raise StripeError("provider_unavailable")
    else:
        raise StripeError("test_credentials_missing")

    if error := body.get("error"):
        raise StripeError(error.get("code") or "provider_rejected", error.get("payment_intent"))
    objects = body.get("data", []) if body.get("object") == "list" else [body]
    # Stripe's Refund object omits livemode. It is requested with test credentials
    # and the payment service verifies its link to the already-validated intent.
    if any(obj.get("livemode") is not False and not
           (obj.get("object") == "refund" and "livemode" not in obj) for obj in objects):
        raise StripeError("unexpected_provider_mode")
    return body
