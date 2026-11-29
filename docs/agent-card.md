# ClearDeal agent card

- **Version:** 0.1.0 development build
- **Role:** seller for a small catalogue, negotiating with a buyer over JSON
- **Mode:** deterministic Python; no model inference
- **Data:** repository sample catalogue and policy unless explicitly replaced

## Can negotiate

- Unit prices within each product's allowed interval.
- Basket prices by distributing discounts across products with available headroom.
- A proposal for available quantities when the initial requested quantity exceeds stock.
- Multi-round offers, exact-basket acceptance, or a walk-away within the local deadline.

## Cannot negotiate

- Store policy, the minimum margin, or maximum discount.
- Unavailable stock, invalid quantities, or additional hidden fees.
- Different products/quantities after a session's basket is fixed.
- Delivery dates, competitor prices, warranties, or factual claims absent from the catalogue.

## Behaviour

Identity and free text do not influence pricing. Identical basket, round and economic bidding history produce identical offers. A malformed or noncompliant bid is never accepted. A bundle repair is a counteroffer requiring agreement. Terminal decisions do not reopen a session.

Every decision exposes a structured reason trace. Tests measure policy compliance, fairness under identical economic histories, and resistance to malformed messages. These are observed development results, not a universal formal guarantee.

## Deployment boundary

This agent does not reserve inventory, take payment, place orders, or contact third parties. The included web server is for local demonstration. Official AgentX protocol validation, live LLM buyer evaluation and real store integration remain separate work.
