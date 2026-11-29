# Architecture

ClearDeal separates negotiation choices from transaction validation. The seller is a stateful object for one negotiation; the demo server manages separate objects for separate sessions.

```mermaid
flowchart TD
  B[Buyer JSON and text] --> P[Strict input parser]
  C[Trusted catalogue and policy] --> G[Policy guard]
  P --> S[Session state and fixed basket]
  S --> N[Concession and acceptance planner]
  N --> R[Bundle spreading and repair]
  R --> G
  G -->|valid| O[Offer or exact acceptance]
  G -->|invalid| W[Safe walk away]
  O --> A[Decision audit trail]
  W --> A
```

## Price authority

Catalogue and policy are loaded at construction. Buyer-supplied text, identity, and round claims cannot rewrite them. Currency values are integers; Decimal arithmetic is used for margin floors so binary floating-point rounding does not silently change the minimum price.

Every outgoing offer is validated. An acceptance validates the exact buyer basket that would be committed, including products, quantities, and unit prices. Validation never drops a suspicious line and then accepts the original message.

The guard is not treated as proof of universal safety. The independent evaluator recalculates constraints from the raw catalogue/policy instead of using the seller's guard as its own scoring oracle.

## Negotiation strategy

The initial basket is fixed from the requested, feasible products. Quantities may be capped to available stock during this initial proposal; the counterparty can inspect the offered quantities before accepting. Subsequent bids must match the basket exactly.

The planner interpolates from list total toward a configured endpoint above the policy floor. The concession curve includes that endpoint explicitly. Structured bid history supplies a bounded forecast; text does not supply a budget or competitor price. Seller offer totals do not increase during a session.

The seller accepts a valid bid when its profit matches or exceeds the profit of the next planned offer. On the last local seller decision, it accepts a valid positive-profit bid or ends the negotiation. This is a useful heuristic, not a claim of optimal expected profit.

A feasible bundle total can be redistributed across product headroom. Integer unit prices and quantities constrain the representable totals. A repaired bundle is a new offer and requires buyer agreement.

## Truthful text

Replies use a small set of fixed explanations. Templates avoid ungrounded competitor claims, scarcity, fees, or urgency. Avoiding numbers alone is insufficient for truthfulness: any added factual sentence needs a verified source and a corresponding check.

## Demo boundary

The HTTP server serves a fixed set of static assets and JSON endpoints. Requests have a bounded size, JSON parsing rejects non-finite numbers, and local sessions are separate and locked. Browser content uses text nodes for untrusted messages. The local bind and same-origin checks help keep this a local development tool; they are not a substitute for production authentication or inventory transactions.

## Deliberate omissions

No real purchases, payments, model API requests, shared inventory reservations, production authentication, or LLM buyer results are included in this version. The public AgentX harness has its own contract and needs explicit adapter verification.
