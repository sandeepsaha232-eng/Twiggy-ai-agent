# Organizer submission review

The organizer fix was reviewed from local commit `67a5e02` and integrated into `main`, based on `92f78ec`. The original organizer fixtures are preserved under `organizer_dataset/`; their hashes are recorded in `organizer_results.json`. Evaluation used disposable SQLite databases. The existing Render database, service settings, and payment settings were left untouched.

## Catalogue and ordering

- The seed loader accepts the supplied JSON and CSV. It preserves restaurant and dish IDs, maps `veg_type: egg` to the app's eggetarian diet, and accepts spice levels from 0 through 5. The app treats 0–1 as low, 2–3 as medium, and 4–5 as high. Number filters match the exact level, and legacy text labels still work.
- Restaurant hours are daily in India Standard Time, with opening inclusive and closing exclusive, including overnight windows. An explicit `is_open: false` overrides the schedule. Search, cart and checkout enforce the schedule. Catalogue rows without hours use their existing open flag.
- Genie handles vague requests, constrained spicy orders, and explicit counted orders before provider planning. A counted order must match the full dish name or its named base when a menu item has a size or other parenthesized variant. The cart still enforces budget, diet, allergens and availability. The existing checkout controller requires a preview and two separate approvals for amounts above ₹2,000.

## Reproduce the evaluation

From `backend/`, using the project's installed Python environment:

```bash
python -m evals.run_organizer --dataset evals/organizer_dataset --output /tmp/organizer-json.json
python -m evals.run_organizer --format csv --dataset evals/organizer_dataset --output /tmp/organizer-csv.json
```

Each invocation starts a loopback server and creates a disposable SQLite database. It issues a fresh evaluator token for each original case, streams Genie replies through the API, and reads the resulting cart and orders. It loads the original files directly and records their SHA-256 digests. The catalogue clock is fixed at 19:00 IST, when both supplied schedules overlap. The MCP contract probe separately advances the clock to closing time. The runner writes the JSON artifact before returning exit code 1 for a failed assertion or an HTTP 429.

| Source | Pass | Fail | Blocked | Mean tool calls | Mean app latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Organizer JSON | 38 | 1 | 1 | 2.52 | 103.10 ms |
| Organizer CSV | 38 | 1 | 1 | 2.52 | 100.00 ms |

Both runs completed 40 original turns and passed 95% overall, or 97.44% excluding the blocked case. Both recorded zero observed diet, allergen, budget or approval violations, zero payment attempts, zero model tokens and $0 model cost. The authenticated MCP probe verified all eight required tools, the original example IDs, invalid-confirmation rejection and checkout rejection after closing. A separate synthetic fixture verified a quantity of ten, a second approval, and one simulated order. These results do not count hidden tasks or Gemini rate-limited cases as passes. [JSON-seeded case results](organizer_results.json) · [CSV-seeded case results](organizer_results_csv.json)

- **INTENT_01 passed.** Genie added D1511 at spice level 4, ₹114 and 27 minutes. No order was placed.
- **INTENT_04 passed.** Genie asked one clarifying question and left the cart empty.
- **INTENT_05 failed as supplied.** The fixture requests ten Paneer Biryanis in Pune, where the files contain no Paneer Biryani. Its ₹400 budget also prevents a cart above ₹2,000. Genie asked what else the user would like. A separate fixture added ten exact dishes for ₹2,500, asked for a second yes after the first, then placed one simulated order. Supplemental attempts at ₹400 and with a dairy allergy left the cart empty.
- **INTENT_06 blocked.** Spice House 7 is absent from the organizer catalogue. The 15 hidden tasks are also **blocked** because their fixtures were unavailable.

The commit's backend suite was reported as 228 passed and 9 skipped. No existing assertions were changed. The JSON and CSV runs in this checkout used disposable databases and made zero Gemini calls. A test with a dummy model key exercised guarded chat paths, and a mock HTTP 429 verified that a rate-limited request is the final provider request. A previous Gemini audit observed 54 requests, 36 HTTP 429s and 122,200 reported tokens; the case results affected by rate limits remain unverified and billed cost is unknown. The live runner spaces provider requests at least 30 seconds apart and stops on the first HTTP 429.

## Existing Render deployment checklist

The public UI routes currently resolve at [Vercel](https://twiggy-genie.vercel.app/) and [Render Genie](https://twiggy-ai-agent.onrender.com/genie). Read-only probes returned 200 for the active Render `/health` and `/genie`, and 401 for unauthenticated `/mcp`. The old `twiggy-ai-agent-1.onrender.com` host returned 503 and is not the submission URL. The Render dashboard was not accessible during this review, so the running commit, database backup, environment values, and catalogue contents remain unverified.

Before changing the existing service:

1. In Render, identify the active service and its attached database, record the deployed commit and settings, and create a database backup. Verify the backup by restoring it to a disposable database.
2. On that restored copy, from the repository root run `cd backend && ../.venv/bin/python -m app.seed --restaurants evals/organizer_dataset/restaurants.json --dishes evals/organizer_dataset/dishes.json`. This loader upserts matching restaurant and dish IDs and may replace or remove related schedule, ingredient, stock, and nutrition rows when source values differ; review an ID conflict and row-count report before accepting those changes.
3. Verify 120 restaurants and 3,000 dishes, including `R001` and `D0001`, and inspect existing carts/orders for references to IDs being updated. Keep the original backup for rollback. Do not seed the current database until this restore test and change review succeed.
4. Keep `AUTO_SEED_SYNTHETIC=false`, `STRIPE_TEST_PAYMENTS=false`, and Stripe secrets unset. For the evaluator window only, enable token issuance with a short `TOKEN_TTL_SECONDS`; the endpoint returns an opaque bearer scoped to a fresh evaluator user, and every MCP request must use that bearer. Keep simulated order placement disabled until the verified isolated test plan is approved, then exercise preview, required approvals, and one synthetic simulated order and turn access back off.
5. Confirm the new Render deployment SHA, health, public UI route, authenticated MCP contract, and synthetic order lifecycle against the active service before giving judges the URLs. [Render deployment controls](https://render.com/docs/deploys)
