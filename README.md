# Twiggy Genie

AI-powered food ordering over an authenticated, remote Streamable HTTP MCP server. Built as an AccioJob India AI Open hackathon project. The same commerce rules serve the REST API, external MCP clients and Genie web assistant.

**Dataset disclosure:** Organizer files were unavailable. This repository generates a clearly synthetic 120-restaurant, 3,000-dish catalogue across Bengaluru, Mumbai, Delhi, Hyderabad, Kolkata and Chennai. It also includes 40 independently authored synthetic intents. These are NOT the official dataset or evaluation suite.

## Quick start — no API key required

Python 3.12 recommended.

```bash
git clone https://github.com/sandeepsaha232-eng/Twiggy-ai-agent.git
cd Twiggy-ai-agent/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

A fresh database automatically receives the synthetic catalogue. Open **http://localhost:8000/** and choose Try demo account. Swagger: **http://localhost:8000/docs**. MCP: **http://localhost:8000/mcp**.

If you previously seeded the 3-restaurant demo, use a clean DB (e.g. `export DATABASE_URL=sqlite:///./genie.db`) to get all 120 restaurants. To explicitly seed: `python -m app.catalogue`.

### Enable LLM agent

Genie has a deterministic intent handler for the zero-key demo and optional read-only OpenAI-compatible tool calling. Explicit cart changes, checkout previews, and approval are handled by the controller. Set your own API key (never commit it):

```bash
export LLM_API_KEY='your-key'
export LLM_BASE_URL='https://api.openai.com/v1'
export LLM_MODEL='your-tool-calling-model'
# Optional price per million tokens for real cost reporting:
# export LLM_INPUT_USD_PER_M=...
# export LLM_OUTPUT_USD_PER_M=...
uvicorn app.main:app --port 8000
```

Use another OpenAI-compatible provider by supplying its base URL and model. No paid provider was invoked in the included test run. Replies are sent as SSE text chunks with real-time tool traces; the optional model adapter currently buffers provider responses rather than streaming raw model tokens.

For manual adversarial testing, use the [case fixture launcher](backend/evals/manual_live_evaluation.md). It provides a disposable catalogue and demo account for each case and disables order placement.

## Test token and MCP

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

Returns `{"token":"..."}` for a fresh isolated user. Use `Authorization: Bearer TOKEN` on REST and MCP. In MCP Inspector select Streamable HTTP, URL `http://localhost:8000/mcp`, and set the bearer token. For external clients use the same remote endpoint after deployment with the token in the authorization header. The server uses the official Python MCP SDK and bearer verifier; it does not implement an interactive OAuth authorization server.

Required typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`. Additional tools cover quantity changes, atomic swaps, order constraints, high-value approval, memory, coupons, portions, groups, scheduling, and recovery.

## Interface and features

- Original responsive Genie UI with warm porcelain/coral styling; conversational ordering, sign up/login, profile-scoped menus, live cart, visible MCP tool traces, and explicit order review.
- **Guardian:** monitor delayed/cancelled orders, report problems, prepare a compatible replacement; no automatic charges.
- **Feast:** invitation link, member dietary preferences, individual selections, compatible shared meal optimization, owner prepares group cart, then standard confirmation.
- **Smart Portions:** estimated servings by group size and appetite.
- **Calendar:** schedule an approved cart; durable due-order records are revalidated when dispatched. Export an ICS event to a calendar app.
- **Value Engine:** synthetic coupons GENIE10 and FEAST50, price comparisons, actual applied discounts. Delivery fees are zero in the simulated data; no live competitor fees.
- Voice via browser speech recognition/synthesis when supported; profile/order-history preference memory; SSE order tracking. Basic Hindi/Hinglish yes/no support; general multilingual quality depends on the optional model.

## REST integration

The canonical interactive contract is `/docs` or `/openapi.json`. All routes except health, signup/login and evaluation-token creation require bearer authentication unless otherwise indicated.

| Method | Path | Purpose |
|---|---|---|
| GET | /health | Health |
| POST | /api/auth/signup, /api/auth/login, /api/auth/logout | Auth |
| POST | /api/eval/token | Fresh evaluation user |
| GET, PUT | /api/profile | Own profile |
| GET | /api/restaurants | Search by cuisine, diet, price, rating, ETA, spice, query, allergens |
| GET | /api/restaurants/{id}/menu | Filtered menu |
| GET, DELETE | /api/cart | Get or clear own cart |
| POST | /api/cart/items | Add quantity |
| PUT, DELETE | /api/cart/items/{dish_id} | Set/remove quantity |
| PUT | /api/cart/constraints | Request-specific stricter rules |
| PUT | /api/cart/coupon | Apply/remove demo coupon |
| POST | /api/orders/preview | Confirmable preview |
| POST | /api/orders/approve-high-value | Separate >₹2,000 approval |
| POST | /api/orders | Place with valid confirmation_id |
| GET | /api/orders, /api/orders/{id} | History/tracking |
| GET | /api/orders/{id}/events | SSE lifecycle |
| POST | /api/orders/{id}/cancel | Cancel before out for delivery |
| POST | /api/genie/chat | SSE tool traces and answer |
| POST | /api/genie/reset | Reset assistant conversation |
| GET | /api/portions | Serving estimate |
| GET | /api/value | Compare prices/offers |
| POST | /api/calendar/orders | Schedule confirmed cart |
| GET | /api/calendar/orders, /api/calendar/orders/{id}/ics | Scheduled orders/calendar export |
| POST | /api/calendar/orders/{id}/cancel | Cancel schedule |
| POST | /api/feast, /api/feast/{id}/join | Create/join group |
| GET | /api/feast/{id}, /api/feast/{id}/optimize | Group and shared options |
| PUT | /api/feast/{id}/selection | Choose member meal |
| POST | /api/feast/{id}/prepare-cart | Group owner prepares cart |
| GET | /api/guardian | Monitor orders |
| POST | /api/guardian/{order_id}/report | Recovery suggestions |
| POST | /api/guardian/recovery/{id}/prepare | Prepare replacement cart |

## Data replacement

To load official files when available, start with a clean database and disable synthetic auto-seeding:

```bash
export AUTO_SEED_SYNTHETIC=false
python -m app.seed --restaurants /path/restaurants.json --dishes /path/dishes.csv
```

The importer accepts normalized JSON arrays/CSV and common aliases. Verify actual column mappings; unknown allergens must not be converted to empty arrays.

## Verification

```bash
cd backend
python -m pytest -q
# With server running:
python -m evals.smoke_mcp
python -m evals.run
```

**Measured local results:** 23 backend tests passed; MCP SDK smoke discovered 26 tools and verified all required output schemas, bearer auth, cart constraints and confirmation lifecycle. The first synthetic intent run passed 39/40; the corrected run passed 40/40 with 0 recorded constraint violations, 6.2 average tool calls, 390.7 ms average task latency and $0 LLM cost (deterministic fallback). A repeat live run on the published version again passed 40/40 (346.75 ms average task latency). Chromium/Playwright browser smoke passed with zero JavaScript errors: demo login, chat preview, confirmation, order history, Smart Portions, Value Engine, Guardian navigation, Feast selection/group cart, Calendar navigation and mobile layout. The browser test is reproducible with `pip install playwright && playwright install chromium`, and `python -m evals.smoke_web` while the server is running.

See [evaluation results](backend/evals/results.json) and [initial failure](backend/evals/initial_results.json). The test runner makes actual HTTP requests to Genie, which connects to the MCP server through the SDK; it checks real orders/cart rather than judging prose. Cost is zero in deterministic mode; real model cost is calculated from provider usage and configured rates. Organizer intent coverage and actual paid LLM behavior remain unverified.

## PostgreSQL & deployment

SQLite is for local/demo testing. To use PostgreSQL, set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DB`; SQLAlchemy creates tables on startup. Or from repository root:

```bash
export POSTGRES_PASSWORD='a-url-safe-local-password'
docker compose up --build -d
```

For a remote container host, deploy the `backend/Dockerfile` with backend as its build context, a persistent PostgreSQL database, and HTTPS ingress. Configure `MCP_RESOURCE_URL=https://YOUR_HOST/mcp`, `MCP_ISSUER_URL=https://YOUR_HOST`, `MCP_ALLOWED_HOSTS=YOUR_HOST,localhost:*,127.0.0.1:*`, `MCP_ALLOWED_ORIGINS=https://YOUR_HOST,http://localhost:*,http://127.0.0.1:*`, and `GENIE_MCP_URL=http://127.0.0.1:PORT/mcp` matching the internal port. Use a single process for the demo agent turn lock; add distributed locks, migrations, rate limits, monitoring and production credential handling before a real service launch. Preserve evaluation-token endpoint for hackathon evaluation; disable it outside the designated demo via ENABLE_EVAL_TOKEN=false.

No cloud account or live deployment endpoint was supplied. Docker configuration is included, but actual PostgreSQL/container and hosted deployment are not yet verified. No real payments or food deliveries occur.

See [ARCHITECTURE.md](ARCHITECTURE.md) for safety boundaries, decisions and walk-through notes.
