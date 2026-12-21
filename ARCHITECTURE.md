# Twiggy Genie architecture — backend milestone

## Boundaries

Future Genie and external AI assistants → authenticated MCP adapter → commerce service → SQLAlchemy → PostgreSQL.
Current milestone exposes the commerce service through FastAPI REST. Shared commerce policies live in app/commerce.py; user authentication is in app/security.py. No LLM or MCP dependencies are needed for the backend tests.

## Storage and concurrency

User owns cart items, access tokens, confirmations and orders. All resource access uses the authenticated user, never a caller-supplied user ID. Passwords use salted scrypt; high-entropy opaque bearer tokens are stored only as hashes and expire. PostgreSQL locks the user row for authenticated transactions; SQLite uses BEGIN IMMEDIATE. Order creation consumes the confirmation and clears cart in one transaction. Order has a unique confirmation reference to prevent reuse. Currency uses integer paise. SQLAlchemy create_all bootstraps the initial schema; production migrations remain to be added.

## Policy decisions

- Diet compatibility: veg accepts veg/Jain; Jain requires a Jain-friendly vegetarian dish; eggetarian also accepts eggs; nonveg accepts all recognized types.
- Allergen matching normalizes common aliases; users with declared allergies cannot add unknown-allergen items. Catalogue data cannot guarantee actual kitchen cross-contamination safety.
- Cart validation on mutations and checkout rejects allergen/diet, unavailable dish, closed restaurant, different city and totals above profile budget. A conversation-specific tighter budget and additional exclusions must be enforced by the upcoming agent/MCP workflow; current REST filters support them in search.
- Restaurant descriptions are excluded from agent-facing results. Other catalogue text remains untrusted and must be treated as data by the future agent.
- Confirmations are short-lived, single-use, associated with user, cart version, exact item/price snapshot and profile. Cart/profile edits invalidate them; checkout revalidates availability and restrictions. Above ₹2,000 needs a separate approval call that rotates the confirmation ID. Explicit human intent is a future Genie control, not inferred from a token.
- ETA = dish preparation minutes + ceil(distance / 20 km/h × 60). Distance uses Haversine when coordinates exist, catalogue distance when supplied, otherwise a clearly labelled 3 km estimate. Cart ETA is max item ETA; this assumes parallel preparation and delivery. No geocoder or real routing yet.
- Multiple restaurants may share a cart for now; no delivery fees or real payments specified. Budget is subtotal. Order status is a deterministic elapsed-time simulator (15 seconds per stage, configurable), computed on read so restarts do not stop progression. Cancellation is allowed before OUT_FOR_DELIVERY.
- Profile address is optional for evaluation test users because their required token payload does not contain one. The frontend should collect address for standard delivery signup.
- The demo API permits public eval token issuance by contract; deploy behind rate limiting and restrict evaluation mode outside the simulated hackathon environment.

## Remaining milestones

Official dataset mapping and loading, PostgreSQL integration testing and migrations, deployment hardening/rate limits, typed MCP tools at /mcp using bearer authentication, client verification, Genie human approval controller and chat UI, 25+ official intents and metrics, final deployment and bonus features.
