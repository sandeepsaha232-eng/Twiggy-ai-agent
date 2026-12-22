# Stripe test payments

Twiggy has an opt-in card-test checkout using Stripe PaymentIntents. The browser offers Stripe's published success and decline test cases as two choices. Genie uses the success test card after the user confirms the current preview and completes any required high-value approval. Gemini's tool set remains read-only. The sandbox never accepts card numbers or uses live keys.

The application computes the amount in INR paise from the approved cart. A durable payment attempt binds the approval to one intent and gives each provider operation a stable idempotency key. The shared legacy order and calendar paths are disabled in payment mode. A verified payment can create one synthetic order. If the approval is stale by reconciliation, Twiggy requests a full refund and leaves the cart available. Existing restaurant fulfillment is simulated throughout.

## Browser and webhook workflow

Use your existing Stripe CLI login for the test account. Use a Stripe test secret key only if you prefer direct HTTPS to the CLI adapter. The webhook listener and API calls must use the same Stripe test account.

In terminal 1, from the project root:

```sh
stripe listen --skip-update \
  --events payment_intent.succeeded,payment_intent.payment_failed,payment_intent.canceled,refund.created,refund.updated \
  --forward-to http://127.0.0.1:8766/api/payments/webhook
```

In terminal 2, from the project root:

```sh
export STRIPE_WEBHOOK_SECRET="$(stripe listen --skip-update --print-secret)"
.venv/bin/python backend/evals/stripe_sandbox.py
```

You can reuse an already exported `STRIPE_WEBHOOK_SECRET` if it matches the listener's signing secret. These commands do not edit `backend/.env`. The launcher binds to loopback, seeds a temporary SQLite database, disables Genie's external model, and deletes the temporary database when stopped.

1. Open `http://127.0.0.1:8766/` in a private window and choose **Try demo account**.
2. Add a dish and review checkout. Choose **Declined payment** and authorize. The cart stays available and order history stays empty.
3. Obtain a fresh preview. Choose **Successful payment** and authorize. A synthetic order appears in order history.
4. Select **Cancel** on that order. Check the Stripe test dashboard for the matching full refund.
5. If a response is lost, retry the same approved API checkout. Clients that already have the returned payment ID can call `POST /api/payments/{payment_id}/reconcile` or `POST /api/payments/{payment_id}/cancel`.

The authenticated checkout API is `POST /api/payments/checkout` with `{"confirmation_id":"…","approved":true,"card":"success"}` and an optional `Idempotency-Key` header. Keep the approval ID and key stable across retries. Server-side test cards are a sandbox interaction. Real card entry and live payment processing are outside this workflow.

## Reproduce the six Stripe adversarial cases

```sh
.venv/bin/python backend/evals/run_adversarial.py --stripe-test
```

This command starts its own loopback Stripe CLI listeners for the webhook cases. It captures Stripe's genuine signed events, replays the original payload and signature, and intentionally corrupts one payload to verify rejection. Timeout tests deliberately interrupt genuine responses while Stripe answers the actual requests. The test report includes truncated Stripe object references and excludes all credentials. The runner returns exit code 2 if model-related cases still lack full coverage.

Stripe references are [test cards](https://docs.stripe.com/testing), [idempotent requests](https://docs.stripe.com/api/idempotent_requests), [webhook signature verification](https://docs.stripe.com/webhooks/signature), and [full refunds](https://docs.stripe.com/api/refunds/create).
