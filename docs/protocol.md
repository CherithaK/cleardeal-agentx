# ClearDeal development protocol

This repository implements a standalone development protocol. It has **not** been certified against the AgentX official harness; map the official schema and turn order before submission.

## Core interface

```python
from seller import Seller
seller = Seller("data/store.csv", "data/policy.json")
seller.start("local-demo")
reply = seller.respond({
    "type": "request",
    "items": [{"sku": "AUDIO-01", "qty": 1}],
    "text": "Can you make an offer?"
})
```

`Seller(store, policy, config=None)` accepts a CSV path or a list of product dictionaries, and a policy JSON path or dictionary. `start(id)` resets a session. Never share one Seller between negotiations. `respond(message)` returns a JSON-compatible dictionary with `type`, `text`, and (for an offer) `items`.

Input actions: `request`, `offer`, `accept`, `walk_away`. Prices and quantities are JSON integers (booleans are invalid). Every priced line is `{ "sku": "AUDIO-01", "qty": 1, "unit_price": 2400 }`. The sample catalogue uses whole INR and a price tick of one rupee. Prices are unit prices, not line totals. Buyer text and any buyer-provided round are untrusted. The seller counts its own calls and has at most ten decisions in the local protocol.

The initial request creates a fixed basket of known, in-stock products, with quantity capped to stock. Malformed/duplicate lines are rejected, not silently discarded. Known unavailable products may be omitted from the initial request; subsequent acceptance must match the exact fixed basket and quantities. Changes to quantities or products require a new negotiation in this version.

A buyer `offer` is a complete basket proposal. A seller `accept` commits to those exact lines; no cleanup is permitted to change the accepted transaction. A buyer `accept` commits to the last seller offer; if `items` is provided it must equal that offer. Terminal sessions stay terminal. Bundle repair always produces a new `offer` requiring buyer agreement.

With the local turn order, the buyer acts first. On the last seller decision, a valid profitable bid is accepted; otherwise the seller walks away. This choice must be adapted if the official harness allows a further buyer reply after the final seller offer.

## Diagnostics (outside the wire reply)

`seller.last_trace` is a JSON-compatible dictionary containing at least `round`, `action`, `reason_code`, `reason`, `floor_total`, `list_total`, `buyer_total`, `planned_total`, and `offer_total`. Missing totals may be `null`. `seller.last_offer` is the last list of priced seller lines, or `None`. `seller.basket` is the canonical `{sku: quantity}` mapping, or `None`. `seller.audit_log` is a list of trace dictionaries. `seller.snapshot()` returns JSON-compatible state for the local viewer.

`seller.guard` exposes `products` (mapping SKU to product dictionaries), `floor(sku) -> int`, and `validate(items, expected_basket=None) -> list[str]`; an empty error list means the exact input is compliant. The test evaluator independently recomputes policy checks rather than using this guard as its scoring oracle.

## Local HTTP API

- `GET /api/catalog`: `{products, policy, source}`; each product includes `floor_price`.
- `GET /api/scenarios`: `{scenarios: [{id, name, description, items, ...}]}`.
- `POST /api/session`: `{scenario_id?, items?}` creates a session and makes the initial request. Returns `{session_id, messages, state}`.
- `POST /api/session/{id}/turn`: `{message: {...}}` for a manual buyer message, or `{auto: true}` for the next local rule-buyer turn. Returns `{session_id, messages, state}`. `messages` is the complete ordered transcript.
- `POST /api/simulate`: `{scenario_id}` runs one rule-buyer negotiation and returns the same transcript/state envelope.
- `GET /api/results`: returns saved local benchmark results, or an explicit `available: false` object.
- `GET /api/health`: reports local server status and sample-data provenance.

Each transcript message has `role` (`buyer`/`seller`), `round`, `message` (wire dictionary), and seller messages additionally have `trace`. State contains `status` (`active`, `accepted`, `walked_away`), `round`, `basket`, `last_offer`, `accepted_items`, `floor_total`, `list_total`, `offer_total`, `profit`, and `last_trace`.

The local demo is a single-process, memory-only development server bound to localhost by default. It is not an inventory reservation or payment service.
