# Twiggy Genie — Commerce backend

AccioJob India AI Open hackathon submission in progress. This milestone implements the commerce service only. The authenticated Streamable HTTP MCP server, Genie agent/UI and official-intent evals will follow.

## Run locally

Requires Python 3.12. From repository root:

```sh
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.seed --demo
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs · Health: http://localhost:8000/health

SQLite is the zero-setup development default. PostgreSQL is supported using SQLAlchemy and psycopg:

```sh
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/DB'
python -m app.seed --demo
uvicorn app.main:app
```

Alternatively set a URL-safe local PostgreSQL password (do not commit it) and run `docker compose up --build -d`, then `docker compose exec api python -m app.seed --demo`.

## Dataset

The official 120-restaurant/3,000-dish files were not supplied to this workspace. Included demo files contain three fictional restaurants and eight dishes, including deliberately unsafe/closed examples. They are not official data or evaluation results.

```sh
python -m app.seed --restaurants path/to/restaurants.json --dishes path/to/dishes.csv
```

The importer accepts normalized JSON arrays or CSV and a small set of common aliases. Official source column mappings must be verified once the files arrive. Use a clean database when switching from demo to official data. Fields are defined in `app/seed.py`. IDs are strings; prices are in rupees in input and integer paise internally. Empty/missing allergen data is unknown; explicit JSON `[]` means no listed allergens. Do not convert unknown values to empty lists.

## Evaluation token

```sh
curl -X POST http://localhost:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

Each call creates a fresh isolated user and returns `{"token":"..."}`. For all authenticated REST calls send `Authorization: Bearer TOKEN`. The same token store will serve future MCP authentication. This endpoint is intentionally enabled for the hackathon's simulated service; set `ENABLE_EVAL_TOKEN=false` for non-evaluation environments. It is not an unrestricted real-world signup bypass for existing users.

## REST API

| Method | Route | Purpose |
|---|---|---|
| GET | /health | Health |
| POST | /api/auth/signup | Signup + token |
| POST | /api/auth/login | Login |
| POST | /api/auth/logout | Revoke current token |
| POST | /api/eval/token | Fresh evaluation user |
| GET | /api/profile | Own profile |
| PUT | /api/profile | Replace own profile |
| GET | /api/restaurants | Filtered restaurants and matching dishes |
| GET | /api/restaurants/{id} | Restaurant details |
| GET | /api/restaurants/{id}/menu | Profile-compatible menu |
| GET | /api/cart | Own cart and totals |
| POST | /api/cart/items | Add quantity (`dish_id`, `quantity`) |
| PUT | /api/cart/items/{dish_id} | Set quantity |
| DELETE | /api/cart/items/{dish_id} | Remove dish |
| DELETE | /api/cart | Clear cart |
| POST | /api/orders/preview | Validate cart, issue confirmation |
| POST | /api/orders/approve-high-value | Separate approval above ₹2,000 |
| POST | /api/orders | Place with `confirmation_id` |
| GET | /api/orders | Order history |
| GET | /api/orders/{id} | Track own order |
| POST | /api/orders/{id}/cancel | Cancel eligible own order |

Search query parameters: `cuisine`, `diet`, `max_price`, `min_rating`, `max_eta`, `spice`, `query`, repeated `allergens`, `include_closed`, `limit`, `offset`.

Example: `GET /api/restaurants?max_price=300&max_eta=30&spice=high`.

Checkout: add item(s), POST preview, present result to user, wait for explicit approval, then POST /api/orders with the returned confirmation ID. If preview reports `requires_extra_approval=true`, the agent must request separate approval and call /api/orders/approve-high-value with `{"confirmation_id":"...","approved":true}`; this rotates the ID. A REST client that can call these endpoints is responsible for obtaining genuine user input; the future Genie UI must enforce the human approval step independently of the LLM.

## Test

```sh
cd backend
python -m pytest -q
```

Initial local result: **17 passed**, using isolated SQLite databases and synthetic data. Tests cover auth, isolation, filtering, allergen and diet traps, closed restaurant, city, budget rollback, confirmation ownership/expiry/replay/cart edits, high-value approval, order lifecycle, cancellation, and profile changes. This is backend verification, not the required 25+ intent agent evaluation. PostgreSQL container/runtime and official dataset have not yet been tested.

See [ARCHITECTURE.md](ARCHITECTURE.md) for design assumptions and remaining work.
