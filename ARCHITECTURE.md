# Twiggy Genie — architecture

## Data flow

```mermaid
flowchart LR
  U[User] --> W[Genie web UI]
  W --> A[Agent controller / SSE]
  A --> M[Official MCP SDK client]
  X[External MCP client] --> S[Streamable HTTP /mcp]
  M --> S
  S --> C[Deterministic commerce services]
  R[REST /api] --> C
  C --> D[(SQLAlchemy / PostgreSQL or SQLite)]
  T[Durable schedule dispatcher] --> D
```

Agent chat calls MCP over HTTP, not a duplicate tool implementation. Current local web and MCP are served by one FastAPI process. Backend models include users, hashed tokens, restaurants/dishes, cart items and policy, confirmations, immutable order snapshots, chat state, scheduled orders, groups, and recovery cases.

## Safety boundaries

- User ownership determined exclusively from expiring bearer token. Password hashes use salted scrypt. User row locking serializes cart/checkouts on PostgreSQL; local SQLite uses BEGIN IMMEDIATE.
- Profile diet/allergens and budget are checked at add, edit, preview and placement. Conversation constraints are persisted per cart, not trusted to the LLM. Allergen aliases are normalized; unknown data blocks users with declared allergens.
- Restaurant description is deliberately omitted from agent-facing payloads. Other catalogue text is untrusted; the optional LLM is told to treat it as data and cannot access irreversible checkout tools.
- Confirmation is opaque, user-bound, short-lived, single-use, linked to exact cart version and snapshot. It is invalidated by changes, consumed atomically with order creation. Above ₹2,000 requires a second distinct approval which rotates confirmation ID.
- Genie controller stores a pending confirmation per user and accepts explicit yes. The optional LLM cannot place, schedule or cancel an order. The external MCP client must faithfully obtain human approval; a bearer token and confirmation ID alone cannot prove an independent human spoke.
- Scheduled orders consume an explicitly approved snapshot and are revalidated when due; unsafe changes produce NEEDS_REVIEW instead of a new charge. Scheduler polls durable records every five seconds. Calendar export is ICS, not a live Google Calendar OAuth integration.
- Recovery prepares a replacement cart; original order is not canceled or refunded automatically. A matching reviewed replacement is linked to the recovery case.
- Group selections validate each member, group budget and current catalogue prices; host checkout also enforces host safety restrictions, so incompatible combinations fail closed.
- ETA uses Haversine coordinates or supplied distance; fallback 3 km is labelled an estimate. Travel assumes 20 km/h. Simulator reads elapsed stages, default 15 s each. No real routes/food delivery or payment integration.
- Demo pricing has zero delivery fee and synthetic coupons. Serving estimate is not nutrition advice.

## Ask versus act

A clear ordering request searches, validates, adds and previews. A request to recommend shows options first. Ambiguous requests ask a single clarifying question. Quantity changes and swaps update the current cart, then create a new preview. The explicit approval controller is separate from both the deterministic parser and optional model. Real-time tool trace and order status use SSE.

## Evaluation / walkthrough

Initial synthetic run missed the eggetarian egg-rice request: static dish keyword priority selected generic rice. Changed extraction to prefer the earliest matching specific word, then reran. This is an observed failure rather than a claim about organizer tests. See JSON results and README. Backend and MCP smoke checks are independent of provider behavior.

The organizer dataset is preserved verbatim in `backend/evals/organizer_dataset/`. The deterministic evaluation completed 38/40 cases: INTENT_05 failed because the requested Pune Paneer Biryani is absent and the ₹400 budget conflicts with an order over ₹2,000; INTENT_06 is blocked because its named restaurant is absent. A separate synthetic case verified the second approval and exact quantity. Hidden tasks and Gemini rate-limited cases remain unverified.

## Remaining verification

Official data/intents, actual third-party LLM model quality and cost, production PostgreSQL concurrency/migrations, external hosted service, rate limiting and deployed client verification. Browser speech depends on device support. Optional external model tokens/cost require user-provided provider and rates.
