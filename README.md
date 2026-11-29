# ClearDeal

### Negotiation, with boundaries.

A deterministic seller agent and interactive negotiation lab for **AgentX Challenge 2: Selling to Machines**. ClearDeal negotiates prices and bundles, checks every proposed transaction against store policy, and explains why it accepts, counters, or walks away.

**Status:** working development implementation with fictional sample data and a local evaluation protocol. Official AgentX harness compatibility and official benchmark performance are not yet verified. The repository's `evaluate.py` is our independent local evaluator, not the organiser's script.

## Run the demo

Requires **Python 3.10 or later**. Runtime, evaluator, and tests use the standard library. No API keys, package installation, database, or internet connection are required after cloning.

```bash
git clone https://github.com/CherithaK/cleardeal-agentx.git
cd cleardeal-agentx
python3 app.py
```

Open **http://127.0.0.1:8000**. On Windows, use `py` in place of `python3` if necessary.

The lab lets you choose a buyer scenario, negotiate one turn at a time, run a complete negotiation, edit a basket's bid prices, try hostile instructions or raw JSON, inspect the policy checks, and download the actual transcript. All displayed offers come from the Python seller.

## What is implemented

- A strict parser and immutable per-session basket, with integer prices and quantities.
- Per-product minimum margins, maximum discounts, stock checks, and exact-basket acceptance.
- A tunable concession schedule, bounded bid-history forecast, next-offer acceptance, and explicit deadline handling.
- Quantity-aware bundle spreading and repair. Repair produces a counteroffer; it never silently changes a transaction being accepted.
- Fixed explanatory text, deterministic offers, and a decision audit trail.
- Eight reproducible rule-buyer personas and an independent scoring oracle.
- Fuzz and fairness checks, plus a local baseline comparison.
- A responsive, offline browser lab and a small localhost HTTP API.

## Run the checks

```bash
python3 -m unittest discover -s tests -v
python3 evaluate.py --cases 240 --seed 829 --output outputs
python3 fuzz_test.py --cases 20000
python3 fairness_test.py --pairs 2000
```

The evaluation writes machine-readable results and negotiation transcripts. Refresh the lab's Results panel after evaluation. Use a fresh seed after choosing strategy parameters; do not report a repeatedly consulted development seed as an untouched final test.

The local metric is only a development proxy. It must not be presented as an official competition score. Rule-buyer coverage does not establish performance against the hidden LLM buyers. Read [evaluation methodology](docs/evaluation.md) and the [integration checklist](docs/official-integration.md).

### Recorded development results

After choosing parameters on development seeds 1, 2 and 3, the frozen seller was evaluated on seed 829 with 240 new cases. The recorded source configuration is `beta=0.7`, `end_frac=0.15`, `model_weight=0.15`.

| Local measure | Linear baseline | ClearDeal |
|---|---:|---:|
| Proxy score | 54.55 | **55.80** |
| Deals | 180 / 240 | 180 / 240 |
| Total sample profit (INR) | 359,439 | 368,743 |
| Policy violations | 0 | 0 |
| Deadlocks / crashes | 0 / 0 | 0 / 0 |
| Mean rounds | 7.83 | 7.95 |

The final configuration also passed **35 unit/HTTP checks**, **20,000 generated hostile negotiations**, and **2,000 paired fairness checks**, with zero observed robustness failures or fairness mismatches. These are bounded local results. The patient rule buyers favour slower concessions; live LLM buyers may behave differently.

Full provenance, measured timings, baseline results, selected transcripts and robustness reports are in [examples/validation](examples/validation). Read the [validation notes](docs/validation.md) for what was and was not verified.

## Use the seller directly

```python
from seller import Seller

seller = Seller("data/store.csv", "data/policy.json")
seller.start("example-session")

opening = seller.respond({
    "type": "request",
    "items": [{"sku": "AUDIO-01", "qty": 1}],
    "text": "Please make an offer."
})
print(opening)
print(seller.last_trace)
```

Create one `Seller` per negotiation. Buyer text never changes policy or prices. Prices are computed from the trusted catalogue, policy, round count, and structured bid history. No model calls are made by the seller.

See [protocol and API](docs/protocol.md) for the precise wire format and [architecture](docs/architecture.md) for design decisions.

## Policy maths

For the sample catalogue, prices are **whole INR** and margins are fractions of selling price:

```text
floor = ceil(max(cost / (1 - minimum_margin), list_price * (1 - maximum_discount)))
floor <= unit_price <= list_price
quantity is an integer, 0 < quantity <= available_stock
```

For example, a product listed at INR 2,000 with cost INR 1,300, minimum margin 30%, and maximum discount 25% has floor INR 1,858. A product whose floor exceeds its list price cannot be offered under that policy.

The actual competition harness may use different rounding, units, fields, or turn order. Verify these at the adapter boundary before relying on this implementation in the competition.

## Repository map

| Path | Purpose |
|---|---|
| `seller.py` | Importable seller entry point |
| `cleardeal/core.py` | Store policy, validation, strategy, session state |
| `cleardeal/evaluation.py` | Independent oracle, buyer personas, local baseline and runs |
| `cleardeal/server.py` | Local demo HTTP API |
| `web/` | Offline HTML, CSS and JavaScript viewer |
| `data/` | Fictional sample catalogue and policy |
| `tests/` | Core, evaluator and HTTP integration checks |
| `evaluate.py` | Reproducible local benchmark command |
| `fuzz_test.py`, `fairness_test.py` | Hostile-input and paired-history checks |
| `docs/` | Architecture, protocol, limitations, agent card and integration guide |

## Scope and limitations

The initial basket is fixed: changing products or quantities requires a new session. Inventory is checked against a snapshot; there is no shared reservation system, payment execution, delivery promise, or order creation. The demo stores sessions in memory and is bound to localhost by default. Restarting it clears sessions. It is a development tool, not a public multi-user service.

Zero violations in a test run is an observed result, not a proof covering all possible environments. Fairness here means identical economic inputs and bidding histories produce identical offers regardless of buyer ID and free text. It does not claim equal final prices for buyers who bargain differently.

The sample data is original, fictional demo data. The reference implementation mentioned in the supplied v2 guide was not attached; this implementation was written independently from the guide's requirements and the public brief. No organiser code or datasets have been republished here.

## Competition references

- [Official AgentX competition page](https://techfest.org/competitions/agentx)
- [Public problem statement](https://techfest.org/media/compiProbStatement/AgentX.docx_2_compressed.pdf)
- User-supplied *AgentX Selling to Machines: Winning Build Guide v2*, 28 November 2026, used as the design brief.

The public statement permits any model or framework for Challenge 2. This repository does not claim an integration with Rezolve services. Check current portal announcements and the actual starter kit before submitting.
