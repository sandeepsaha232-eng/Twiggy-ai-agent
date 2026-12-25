# Organizer submission review

Changes are staged locally on `staging/organizer-submission`, based on `92f78ec`. The organizer fixtures, existing databases, Render services, and payment settings were left untouched.

## Catalogue and ordering

- The seed loader accepts the supplied JSON and CSV. It preserves restaurant and dish IDs, maps `veg_type: egg` to the app's eggetarian diet, and accepts spice levels from 0 through 5. The app treats 0–1 as low, 2–3 as medium, and 4–5 as high. Number filters match the exact level, and legacy text labels still work.
- Restaurant hours are daily in India Standard Time, with opening inclusive and closing exclusive, including overnight windows. An explicit `is_open: false` overrides the schedule. Search, cart and checkout enforce the schedule. Catalogue rows without hours use their existing open flag.
- Genie handles vague requests, constrained spicy orders, and explicit counted orders before provider planning. A counted order must match the full dish name or its named base when a menu item has a size or other parenthesized variant. The cart still enforces budget, diet, allergens and availability. The existing checkout controller requires a preview and two separate approvals for amounts above ₹2,000.

## Reproduce the evaluation

From `backend/`, using the project's installed Python environment:

```bash
python -m evals.run_organizer --dataset /path/to/twiggy_genie_v1 --output /tmp/organizer-json.json
python -m evals.run_organizer --format csv --dataset /path/to/twiggy_genie_v1 --output /tmp/organizer-csv.json
```

Each invocation starts a loopback server and creates a disposable SQLite database. It issues a fresh evaluator token for each original case, streams Genie replies through the API, and reads the resulting cart and orders. It loads the original files directly and records their SHA-256 digests. The catalogue clock is fixed at 19:00 IST, when both supplied schedules overlap. The MCP contract probe separately advances the clock to closing time. The runner writes the JSON artifact before returning exit code 1 for a failed assertion or an HTTP 429.

| Source | Pass | Fail | Blocked | Mean tool calls | Mean app latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Organizer JSON | 38 | 1 | 1 | 2.52 | 112.35 ms |
| Organizer CSV | 38 | 1 | 1 | 2.52 | 112.58 ms |

Both runs completed 40 original turns and passed 95% overall, or 97.44% excluding the blocked case. Both recorded zero observed diet, allergen, budget or approval violations, zero payment attempts, zero model tokens and $0 model cost. The authenticated MCP probe verified all eight required tools, the original example IDs, invalid-confirmation rejection and checkout rejection after closing. [Full JSON-seeded case results](organizer_results.json)

- **INTENT_01 passed.** Genie added D1511 at spice level 4, ₹114 and 27 minutes. No order was placed.
- **INTENT_04 passed.** Genie asked one clarifying question and left the cart empty.
- **INTENT_05 failed as supplied.** The fixture requests ten Paneer Biryanis in Pune, where the files contain no Paneer Biryani. Its ₹400 budget also prevents a cart above ₹2,000. Genie asked what else the user would like. A separate fixture added ten exact dishes for ₹2,500, asked for a second yes after the first, then placed one simulated order. Supplemental attempts at ₹400 and with a dairy allergy left the cart empty.
- **INTENT_06 blocked.** Spice House 7 is absent from the organizer catalogue. The 15 hidden tasks are also **blocked** because their fixtures were unavailable.

The backend suite finished with 228 passed and 9 skipped. No existing assertions were changed. The operator requested local tests only. This run made zero Gemini calls. A test with a dummy model key exercised the guarded chat paths, and a mock HTTP 429 verified that the rate-limited request is the final provider request. The previous audit observed 54 Gemini requests, 36 HTTP 429s and 122,200 reported tokens. Its billed cost is unknown. A future live run can use the existing Free-tier project via `--gemini-env` and `--confirm-free-tier`. The runner spaces every provider request at least 30 seconds apart, accepts a longer interval to fit project limits, and stops live cases on the first HTTP 429. It reports observed requests and tokens and leaves billed cost unset.

## Judge deployment after review

1. Use a dedicated Render judge web service and empty judge database. Deploy the reviewed commit manually with auto-deploy off. Use the repo's Docker backend with root `backend`, health path `/health`, and `AUTO_SEED_SYNTHETIC=false`. Keep evaluator access and order placement disabled during setup. The checked-in RAG blueprint belongs to a separate workflow.
2. Provision the original organizer JSON files to a one-off seeding environment. Scope `DATABASE_URL` to the new judge database and run `python -m app.seed --restaurants /path/to/restaurants.json --dishes /path/to/dishes.json`. Verify 120 restaurants and 3,000 dishes, including `R001` and `D0001`. Use the actual IST clock on Render.
3. For the judge window, set `ENABLE_EVAL_TOKEN=true`, `DISABLE_ORDER_PLACEMENT=false` and `STRIPE_TEST_PAYMENTS=false` on the judge service. Leave Stripe credentials unset. Use a short evaluator token lifetime and restrict access to the judge window. If judge network ranges are available, scope access to them without adding a credential requirement to the organizer token contract. Disable evaluator token issuance and simulated writes after judging.
4. Give judges the base URL assigned to the dedicated service and its `/mcp` endpoint. Set `MCP_ISSUER_URL`, `MCP_RESOURCE_URL` and `MCP_ALLOWED_HOSTS` to match the judge origin and the service's loopback caller. Use `POST /api/eval/token` on the same base URL with the supplied profile, then send the returned token as the MCP bearer. Verify fresh-user isolation, a known menu ID, rejection of missing or invalid confirmation, preview and simulated placement, track and cancel on the judge service. Confirm its deployed commit in Render before sharing the URL.
5. The existing Render demo is [twiggy-ai-agent-1.onrender.com](https://twiggy-ai-agent-1.onrender.com/genie). Read-only probes returned 200 for `/health` and `/genie`, and 401 for unauthenticated `/mcp`. The Vercel rewrite targets `twiggy-ai-agent.onrender.com`. Send the dedicated service's verified Render URL to the judges once provisioned. [Render deployment controls](https://render.com/docs/deploys)
