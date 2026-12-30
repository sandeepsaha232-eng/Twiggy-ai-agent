# Twiggy Genie

Twiggy Genie is a food-ordering demo built for the AccioJob India AI Open hackathon. Open the Twiggy homepage, sign in, and continue to Genie with the same account. Ask for meals by cuisine, budget, diet, or delivery time, inspect dish details, and review your cart before checkout.

This lightweight demo branch replaces the previous synthetic seed of 120 restaurants and 3,000 dishes with 10 Bengaluru restaurants and exactly 20 menu offers for 10 canonical dishes. The submitted organizer dataset and the existing AccioJob live submission remain on `main` and are unchanged by this branch. All orders and fulfillment are simulated. Stripe checkout is opt-in and accepts only Stripe test methods.

With `AUTO_SEED_SYNTHETIC=true`, startup synchronizes the database to the checked-in demo catalogue. The sync preserves accounts, orders, and carts whose dishes remain in the demo menu. It stops safely if a removed dish is still referenced by an active cart or evaluator fixture. Use a separate demo database for this branch; do not point it at the submitted hackathon database.

For persistent likes, dislikes, semantic retrieval and read-only team access, see [Food memory setup and API](backend/FOOD-MEMORY.md). Download the local embedding model before using food memory.

## Run the full app locally

Use Python 3.12+ and Node.js 22.12+ or 24 LTS. Run these commands from the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm --prefix Landing-page-frontend ci
npm --prefix Landing-page-frontend run build
```

Start the backend with a fresh disposable database:

```bash
cd backend
twiggy_tmp=$(mktemp -d)
DATABASE_URL="sqlite:///$twiggy_tmp/twiggy.db" \
  AUTO_SEED_SYNTHETIC=true ENABLE_EVAL_TOKEN=true LLM_API_KEY="" \
  STRIPE_TEST_PAYMENTS=false DISABLE_ORDER_PLACEMENT=true \
  GENIE_MCP_URL=http://127.0.0.1:8781/mcp \
  MCP_RESOURCE_URL=http://127.0.0.1:8781/mcp \
  MCP_ISSUER_URL=http://127.0.0.1:8781 \
  MCP_ALLOWED_HOSTS=127.0.0.1:8781 \
  ../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8781
```

Open [the Twiggy homepage](http://127.0.0.1:8781/). Sign up or log in to open [Genie](http://127.0.0.1:8781/genie). Genie also offers a demo account. A built landing page is served at `/` and Genie is served at `/genie`. Before the landing page is built, the backend serves Genie at both paths.

For frontend development, keep the backend running and run `npm --prefix Landing-page-frontend run dev -- --host 127.0.0.1` from the repository root. Open [the Vite homepage](http://127.0.0.1:3000/) and stay on that origin. Vite proxies Genie and its API to port 8781. Set `TWIGGY_BACKEND_URL` before starting Vite if the backend uses another port.

## What you can try

- Ask Genie for a Jain-friendly meal under ₹300 or browse **Explore food**. Open a card to inspect the dish and add a quantity to your cart.
- Select **Budget** in Genie or **Edit budget** in the cart to save a new spending limit. The app keeps dietary and ingredient restrictions in place.
- Explore Smart Portions, the Value Engine’s synthetic coupons, Feast group planning, and Guardian’s recovery suggestions.
- Review a cart to see its total before approving it. This quick start leaves order placement and payments disabled. For genuine Stripe test transactions, follow the [isolated Stripe workflow](backend/evals/stripe_test_payments.md) and open `/genie` on the sandbox origin.

## Architecture

| Path | Role |
| --- | --- |
| `Landing-page-frontend/` | React and Vite homepage, signup and login |
| `backend/web/` | Responsive Genie UI, tool traces, cart and checkout |
| `backend/app/` | FastAPI, SQLAlchemy commerce rules, MCP server and chat controller |
| `backend/tests/` and `backend/evals/` | Automated checks, adversarial cases and manual fixtures |

The app uses an authenticated Streamable HTTP MCP server at `/mcp`. FastAPI exposes [Swagger](http://127.0.0.1:8781/docs) and a health check at `/health`. The default Genie controller runs with no API key. To try a supported OpenAI-compatible model locally, supply `LLM_API_KEY`, `LLM_BASE_URL`, and `LLM_MODEL` through the process environment. The model has read-only tools. The application controller handles cart changes, previews and explicit approval.

## Run the tests

From the repository root:

```bash
npm --prefix Landing-page-frontend run lint
(cd Landing-page-frontend && npm exec -- tsx --test src/utils/cart.test.ts)
```

Run the backend tests against a disposable database:

```bash
cd backend
twiggy_tests=$(mktemp -d)
DATABASE_URL="sqlite:///$twiggy_tests/tests.db" LLM_API_KEY="" \
  AUTO_SEED_SYNTHETIC=false STRIPE_TEST_PAYMENTS=false \
  TWIGGY_RUN_STRIPE_TESTS=false TWIGGY_MANUAL_EVAL_CASE="" \
  ../.venv/bin/python -m pytest -q tests
```

From `backend/`, run `../.venv/bin/python -m evals.run_adversarial` to rerun the 125-case report. The runner manages its own temporary databases and rewrites the [summary](backend/evals/adversarial_summary.md) and [case results](backend/evals/adversarial_results.json). The default run skips real Stripe calls and live-model evaluation. See the [manual model fixture guide](backend/evals/manual_live_evaluation.md) for cases that need direct model observation.

## Organizer evaluation

Both the organizer JSON and CSV imports produced **38 pass, 1 fail, 1 blocked** across all 40 local cases. INTENT_05 has no matching Paneer Biryani in Pune and its ₹400 budget conflicts with an order over ₹2,000. INTENT_06 names a restaurant absent from the supplied catalogue. A separate synthetic fixture verified exact quantity 10, a second approval, and one simulated order. Hidden tasks and Gemini rate-limited cases remain unverified. The original dataset is preserved in `backend/evals/organizer_dataset/`; see the [full evaluation and safe deployment checklist](backend/evals/organizer_submission.md).

Submission URLs: [Twiggy Genie UI](https://twiggy-genie.vercel.app/) · [Render Genie](https://twiggy-ai-agent.onrender.com/genie) · [authenticated MCP endpoint](https://twiggy-ai-agent.onrender.com/mcp) · [GitHub main](https://github.com/sandeepsaha232-eng/Twiggy-ai-agent/tree/main). Live checks returned 200 from Render `/health` (`{"status":"ok"}`), Render `/genie`, and Vercel; unauthenticated `/mcp` returned 401. A fresh evaluator token worked, and all eight organizer-required MCP tools were listed. The authenticated API returned the organizer's exact 120 restaurant IDs and 3,000 dish IDs. Compared source fields available through the API matched after expected representations (`cuisine` as a one-item list, `egg` as `eggetarian`, and numeric spice levels as strings). Exact `open_hours`, descriptions, coordinates, and `price_band` are not exposed. The API's `is_open` is calculated from schedule and current time, so it was not compared to the dataset's static `is_open` value.

Final live checkout verification passed with a fresh synthetic evaluator account. The authenticated MCP preview for `R001`/`D0023` reported a ₹228 total, `stripe_test_payment=false`, and `requires_extra_approval=false`. One explicit `place_order` call using that preview confirmation returned `PLACED`, and `track_order` verified the same status. `pay_test_checkout` was not called and no payment-provider request was made.

## Vercel frontend

The React/Vite landing page is hosted on Vercel; the Cloudflare landing preview is no longer the deployment path. The Python application remains a separate backend service (see [Render backend](#render-backend) below).

When creating the Vercel project, set **Root Directory** to `Landing-page-frontend`, **Build Command** to `npm run build`, and **Output Directory** to `dist`. The [Vercel configuration](Landing-page-frontend/vercel.mjs) forwards `/api/:path*`, `/assets/:path*`, `/genie`, and `/genie/:path*` to the public Render backend. This keeps login, chat, API requests, and Genie assets working on the Vercel site while the backend continues to handle application behavior.

For local frontend development, keep the backend running and set `TWIGGY_BACKEND_URL` before starting Vite if it uses a different address. Vite uses that value to proxy requests to the backend.

To build the Python backend image locally, run this from the repository root:

```bash
docker build -t twiggy-genie-backend backend
```

The build context is `backend`. The image serves Genie, the API and MCP. Use the full local setup above to serve the separate React homepage alongside Genie.

## Render backend

Create a Docker Web Service from this repository. In Render, set the branch to `main`, **Root Directory** to `backend`, **Dockerfile Path** to `./Dockerfile`, **Docker Build Context Directory** to `.`, and **Health Check Path** to `/health`. Leave **Docker Command** blank so the image starts Uvicorn on Render's assigned port. [Render Docker settings](https://render.com/docs/docker) · [Root-relative paths](https://render.com/docs/monorepo-support)

For a public demo, set `DISABLE_ORDER_PLACEMENT=true`, `STRIPE_TEST_PAYMENTS=false`, and `ENABLE_EVAL_TOKEN=false`. Authentication uses the Render service's database. Set `DATABASE_URL` to a separate PostgreSQL database if accounts and carts must survive redeploys. Open `/genie` on the Render service URL.

See [ARCHITECTURE.md](ARCHITECTURE.md) for more detail.
