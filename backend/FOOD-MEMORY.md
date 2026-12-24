# Food memory and retrieval

Genie remembers explicit likes and dislikes for catalogue dishes and cuisines. Customers can say “I like Spicy Paneer Bowl”, select Like or Dislike in a dish menu, or manage entries in Food memory. Ambiguous names require a more specific catalogue name. Genie retrieves preferences locally and uses exact dish and cuisine matches to personalize suggestions. Diet, allergy and budget rules still apply.

## Setup

Install the backend requirements, then run the following from the repository root once while online.

```bash
.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
../.venv/bin/python -m app.food_memory --download-model
```

The multilingual embedding model is downloaded to the user's Twiggy cache by default. Set `TWIGGY_EMBEDDING_CACHE` to use another persistent directory before downloading and starting the service. Runtime embedding uses the local cache only. The Docker build downloads the model into its image. The model download requires network access and additional disk space.

The application creates the new tables on startup using its existing schema initialization. Existing users start with an empty food memory. No chat history is backfilled.

## Storage and retrieval

The `food_preferences` table stores each user's explicit preference. The separate `food_preference_chunks` table stores one short text chunk and its local embedding per preference. Updates to the preference and chunk commit together. Removing a preference also removes its chunk. The memory index excludes raw chat, addresses, credentials, payment data and inferred medical information.

The module `app/food_memory.py` provides cosine-similarity retrieval using multilingual MiniLM embeddings. The current implementation scans the authenticated user's chunks, which suits the demo's small data volume. Similarity scores indicate relevance and do not establish a new preference. The index uses a fixed model name. If the model changes, rebuild existing chunks with the new model before using the new index.

## Customer API

Use the signed-in customer's bearer token for these endpoints.

- `POST /api/food-memory` accepts `{"kind":"dish","value":"Spicy Paneer Bowl","sentiment":"like"}`. Kind can be `dish` or `cuisine`. Sentiment can be `like` or `dislike`. The value must identify a catalogue entry.
- `GET /api/food-memory` returns the current preferences.
- `GET /api/food-memory/search?q=...&limit=5` returns ranked semantic matches.
- `DELETE /api/food-memory/{id}` removes an owned preference and its chunk.
- `GET /api/food-memory/export` downloads a per-customer JSONL file containing the current chunks and their metadata. Treat exported files as private customer data.

The MCP server also exposes `list_food_preferences`, `search_food_preferences` and `save_food_preference` for authenticated agents. Save only explicit customer feedback.

## Read-only team integration

A signed-in customer can explicitly grant a named team access with `POST /api/food-memory/access` and a body such as `{"team":"Recommendations","days":7}`. The response contains a token shown once. Transfer it securely to the approved team. Tokens expire after at most 30 days and are stored hashed.

The team calls `GET /api/integrations/food-memory` with its token in the Authorization bearer header. Add `q` and `limit` for semantic search. The response contains the scoped subject ID and current preferences or matches. The token cannot access the customer's account, cart or write endpoints. A successful save or deletion is visible to subsequent reads from the same database immediately. Integrations pull the current state on each request. Consumers should replace their cached snapshot when reconciling deletions.

The customer can list grants with `GET /api/food-memory/access` and revoke a grant with `DELETE /api/food-memory/access/{id}`. Revocation prevents subsequent reads. Use HTTPS and keep bearer tokens out of logs and source control. The app does not send preferences to third parties automatically.

## Optional language-model context

Local ranking works without an external language model. If an external model is configured, `LLM_SHARE_FOOD_MEMORY=true` additionally includes the top retrieved preference matches in its context. Enable this only after obtaining the appropriate customer consent for that provider. The default is false.

## Cloudflare Workers AI provider

Set `TWIGGY_EMBEDDING_PROVIDER=cloudflare` and supply
`CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` as server-side secrets.
For local Uvicorn startup, use `--env-file .env` from `backend/`.
For Docker, use the build argument `TWIGGY_EMBEDDING_PROVIDER=cloudflare`
to omit the local model download. Inject credentials only at runtime.

Cloud mode sends canonical preference text and retrieval queries to Workers AI.
It uses BGE-M3 vectors with the version `cloudflare:@cf/baai/bge-m3:v1`.
Search only scores vectors from the active version. Existing preferences
remain visible. Re-save a preference to replace its stored vector with the
active provider's vector without changing its preference ID. This is an
explicit operation and switching providers does not trigger a bulk migration.
The default provider is local. A provider failure returns HTTP 503 and leaves
the saved preference unchanged.
