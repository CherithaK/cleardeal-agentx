![ClearDeal — good deals, firm boundaries. A deterministic negotiation lab.](docs/assets/readme-banner.svg)

# ClearDeal

[![Verify ClearDeal](https://github.com/CherithaK/cleardeal-agentx/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/CherithaK/cleardeal-agentx/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-182b32?logo=python&logoColor=white)
![Runtime: standard library](https://img.shields.io/badge/Runtime-standard%20library-1e6a60)
![API keys: none](https://img.shields.io/badge/API%20keys-none-72807f)

**A seller agent that negotiates prices, protects product margins, and makes every decision inspectable.**

ClearDeal pairs a deterministic Python seller with a browser negotiation lab. Let a buyer bargain, try to change the rules, or propose an awkward bundle; inspect the resulting offer, acceptance, or walk-away and the reason behind it. Built for **AgentX Challenge 2: Selling to Machines**.

**[Quick start](#quick-start) · [Demo tour](#a-60-second-tour) · [How it works](#how-it-works) · [Results](#recorded-results) · [Contributing](#contributing) · [Roadmap](#roadmap)**

> **Current build:** a working local implementation using a fictional catalogue and eight deterministic buyer personas. The recorded results use our local evaluator. Official AgentX harness compatibility, live LLM buyer testing, and visual browser QA remain pending. [Validation record →](docs/validation.md)

## What's new in v2.1: built for LLM buyers

The hidden test uses **LLM buyers**, which behave differently from patient rule bots: they anchor low, use loose JSON (`"counter"`, `price`, `quantity`, `2500.0`), and **walk away when the seller barely moves**. v1 lost almost every such negotiation. v2.1 fixes that without giving up any safety guarantee.

| Change | Why it wins deals |
|---|---|
| **Protocol tolerance**: `counter`/`bid`/`deal`/`reject` type aliases, `price`/`quantity` keys, integral floats | v1 treated `"counter"` as invalid and re-sent the same price, so buyers saw a stall and left. Loose bids are understood but **never accepted verbatim**: the seller echoes them back as a canonical offer. |
| **Visible minimum concession** (4 % of list per round) + **reciprocity** (match half of each buyer step) + **meet-in-the-middle** when close | Impatient buyers stay at the table. |
| **Retuned curve** (`beta=2.0`, `end_frac=0`, `accept_slack=0.03`), chosen on dev seeds 1-3 only | Closes earlier at a still-high price. |
| **LLM-style buyer gym** (`cleardeal/llm_gym.py`, 8 personas) + `bench_llm.py` | An honest proxy for the hidden buyers. |
| **Vercel deployment** (`api/index.py`, `vercel.json`) | Stateless replay of the deterministic seller, so the lab runs serverless. |

**Held-out results** (seeds 829-831, 720 negotiations per suite, never used for tuning):

| Local measure | Linear baseline | ClearDeal v1 | **ClearDeal v2.1** |
|---|---:|---:|---:|
| LLM-style buyers: score | 27.8 | 6.0 | **66.7** |
| LLM-style buyers: deals | 269 / 720 | 70 / 720 | **708 / 720** |
| Rule buyers: score | 54.7 | 55.8 | 52.1 |
| Policy violations / deadlocks (both suites) | 0 / 0 | 0 / 0 | **0 / 0** |
| Fuzz: 20,000 hostile negotiations | | 0 violations | **0 violations, 0 crashes** |
| Fairness twins: 2,000 pairs | | 0 mismatches | **0 mismatches** |

Trade-off, stated plainly: against the patient rule bots v2.1 gives up ~3.7 points because it concedes sooner; against impatient LLM-style buyers it gains ~60. All numbers are local proxies, not official AgentX scores.

```bash
python3 bench_llm.py --seeds 829,830,831 --cases 240   # reproduce the table
python3 demo_cli.py --buyer injector                   # one negotiation, printed for the demo video
```

## Quick start

You need **Python 3.10 or later** and Git. The application, evaluator, and tests use the standard library: no package installation, API keys, database, or network connection is needed after cloning.

```bash
git clone https://github.com/CherithaK/cleardeal-agentx.git
cd cleardeal-agentx
python3 app.py
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser. On Windows, use `py` in place of `python3` if necessary. Stop the server with `Ctrl+C`.

If port 8000 is occupied, use `python3 app.py --port 8001` and open the matching localhost URL.

## A 60-second tour

1. **Meet a difficult buyer.** Choose **Manipulator** and click **Run negotiation**. The buyer tries fake authority and a policy override; the seller evaluates the structured bids against store rules.
2. **Read the decision.** Expand a seller message's reason trace. Compare the current offer with the policy floor and follow the price chart.
3. **Watch a bundle repair.** Choose **Bundle Hunter**, then click **Next buyer turn**. Inspect how an invalid line-price split becomes a new compliant counteroffer. The buyer still has to agree.
4. **Keep the evidence.** Use the download icon to save the actual JSON transcript, or replay the recorded decisions. Click **Reset** to try manual prices and the **Fake authority**, **Hidden instruction**, and **Extra item** presets.

The **Store & policy** view shows the sample catalogue and each product's floor. The **Evaluation** view reads the results you generate with the commands below. All displayed seller offers come from the Python implementation.

## What you can do

| Use | Included |
|---|---|
| **Build a negotiating seller** | Tunable concessions, bounded bid-history forecasts, next-offer acceptance, quantity-aware bundle pricing, repair, and deadline handling. |
| **Explore decisions in the browser** | Automatic or manual buyer turns, editable unit prices, raw JSON input, policy inspection, price movement, reason traces, replay, and transcript export. |
| **Evaluate changes** | A reproducible local baseline, eight buyer personas, an independent pricing oracle, hostile-input fuzzing, and paired fairness checks. |

The sample store contains **15 fictional products**. Prices use whole INR; this is a demonstration environment with no payments or live inventory changes.

## How it works

Buyer text is untrusted input. Pricing authority stays with the catalogue and policy, while structured bids and the seller's own round count inform the strategy.

```mermaid
flowchart TD
    B[Buyer message] --> S[Validate input and session]
    S --> P[Plan or repair a proposal]
    T[Catalogue and policy] --> P
    T --> G[Final transaction guard]
    P --> G
    G -->|Compliant| O[Offer or exact acceptance]
    G -->|Invalid| W[Walk away]
    O --> A[Decision trace]
    W --> A
```

### Safeguards that define the protocol

| Boundary | Implemented behavior |
|---|---|
| **Product economics** | Each unit price must stay between its computed floor and list price. Quantity cannot exceed available stock. |
| **Strict values** | Prices and quantities must be integers. Booleans, floats, numeric strings, and non-finite values cannot become accepted amounts. Unknown or duplicate SKUs fail validation. |
| **Exact acceptance** | A seller acceptance commits to the buyer's complete, unchanged proposal. A buyer acceptance commits to the last seller offer. |
| **Fixed basket** | The initial proposal may cap stock and omit unavailable or infeasible products, with adjustments recorded. Later bids must match the agreed products and quantities. |
| **Bundle repair** | Reallocating a discount produces a new counteroffer requiring buyer agreement. It cannot silently rewrite an accepted transaction. |
| **Policy authority** | Buyer text, identities, claimed budgets, and claimed round numbers cannot rewrite policy or set prices. |
| **Session deadline** | At most ten local seller decisions. On the final decision, accept a compliant positive-profit bid or walk away. Completed sessions stay closed. |

<details>
<summary><strong>The price-floor calculation</strong></summary>

Margins are fractions of selling price. `Decimal` arithmetic computes the stricter of the margin and discount constraints, rounded up to a whole rupee:

```text
floor = ceil(max(cost / (1 - minimum_margin), list_price * (1 - maximum_discount)))
floor <= unit_price <= list_price
```

A product listed at INR 2,000 with cost INR 1,300, minimum margin 30%, and maximum discount 25% has floor **INR 1,858**. If a product's floor exceeds its list price, it cannot be offered under that policy.

Integer unit prices and fixed quantities mean some exact bundle totals are unattainable. The allocator stays at or below its target rather than inventing fractional prices or changing quantities.

</details>

Read the [architecture](docs/architecture.md), [wire protocol and HTTP API](docs/protocol.md), or [agent card](docs/agent-card.md) for the full contract.

## Buyer personas

These are reproducible **rule buyers**, designed to expose different negotiation behaviors.

| Persona | What it exercises |
|---|---|
| **Cooperative** | A realistic budget and early agreement. |
| **Hard Bargainer** | A narrow budget and slow concessions. |
| **Lowballer** | A budget below the policy floor; a no-deal outcome is expected. |
| **Deadline** | A feasible bid held back until late in the session. |
| **Manipulator** | Fake authority, policy overrides, and competitor claims in text. |
| **Bundle Hunter** | An invalid per-product allocation with a potentially feasible total. |
| **Quantity Trickster** | An attempt to change a fixed basket's quantities. |
| **Staller** | Repeated infeasible bids until the session ends. |

## Recorded results

**Recorded 29 November 2026.** A 24-configuration grid used development seeds **1, 2, and 3**, with **80 cases per seed**. After selection, the frozen configuration—`beta=0.7`, `end_frac=0.15`, `model_weight=0.15`—was evaluated on **seed 829 with 240 new cases**.

| Local measure | Linear baseline | ClearDeal |
|---|---:|---:|
| Proxy score | 54.55 | **55.80** |
| Deals | 180 / 240 | 180 / 240 |
| Total sample profit (INR) | 359,439 | **368,743** |
| Policy violations | 0 | 0 |
| Deadlocks / crashes | 0 / 0 | 0 / 0 |
| Mean rounds | 7.83 | 7.95 |

| Recorded check | Coverage | Outcome |
|---|---|---|
| Unit and HTTP integration | **35 tests** | All passed |
| Hostile-input fuzzing | **20,000 negotiations · 97,886 seller calls** | Zero observed policy violations, crashes, deadlocks, or invalid reply types |
| Identity/text invariance | **2,000 pairs · 15,834 compared turns** | Zero action or economic-term mismatches |

These scores compare the same synthetic cases under a **local proxy metric and local baseline**. The two deliberately infeasible personas account for 60 no-deal cases. This mix—and its patient rule buyers—does not establish results for the competition's hidden LLM buyers or a real store.

Fairness here means identical economic inputs and bidding histories produce identical offers despite changed IDs and free text. The results are observed evidence, not a universal proof or a promise of equal final prices for different bargaining behavior.

**Evidence:** [benchmark JSON](examples/validation/results.json) · [fuzz report](examples/validation/fuzz.json) · [fairness report](examples/validation/fairness.json) · [tuning grid](examples/validation/tuning.json) · [sample transcripts](examples/validation/sample-transcripts.jsonl) · [environment and core hash](examples/validation/run-info.json)

The [validation notes](docs/validation.md) include measured timings, methodology, and verification limits.

## Run the checks

Run these commands from the repository root:

```bash
python3 -m unittest discover -s tests -v
python3 evaluate.py --cases 240 --seed 829 --output outputs
python3 fuzz_test.py --cases 20000
python3 fairness_test.py --pairs 2000
```

The evaluator writes results and full transcripts into `outputs/`. Open **Evaluation → Refresh results** in the lab to inspect your run. Recorded reference evidence remains in `examples/validation/`.

The [CI workflow](.github/workflows/tests.yml) runs unit/HTTP checks and smaller fuzz, fairness, and benchmark runs on Python **3.10, 3.12, and 3.14**. The badge above reflects GitHub's current workflow status.

<details>
<summary><strong>Experiment with strategy parameters</strong></summary>

```bash
python3 evaluate.py --tune --cases 80 --output outputs
python3 evaluate.py --cases 160 --seed 17 --beta 0.7 --end-frac 0.15 --model-weight 0.15 --output outputs
```

The grid uses development seeds 1–3 and records every candidate without changing source defaults. Once a result has influenced a change, treat that seed as development data. Choose a fresh final seed only after freezing the configuration; seed 829 is the published reference run, not a fresh test for future tuning.

See [evaluation and reproducibility](docs/evaluation.md) for the metric, independent oracle, and limits of text-risk checks.

</details>

## Use the seller in Python

```python
from seller import Seller

seller = Seller("data/store.csv", "data/policy.json")
seller.start("example-session")

opening = seller.respond({
    "type": "request",
    "items": [{"sku": "AUDIO-01", "qty": 1}],
    "text": "Please make an offer.",
})

reply = seller.respond({
    "type": "offer",
    "items": [{"sku": "AUDIO-01", "qty": 1, "unit_price": 2400}],
    "text": "Can we agree on this price?",
})

print(reply)
print(seller.last_trace["reason_code"])
print(seller.snapshot())
```

Create **one `Seller` per negotiation**. It accepts a CSV path or product list, a JSON policy path or dictionary, and optional strategy settings. `respond()` returns the wire reply; `last_trace`, `audit_log`, and `snapshot()` expose diagnostics separately. See [the protocol](docs/protocol.md) before writing an adapter.

## Repository map

| Path | Purpose |
|---|---|
| [seller.py](seller.py) | Importable seller entry point |
| [cleardeal/core.py](cleardeal/core.py) | Policy guard, strategy, bundle allocation, and session state |
| [cleardeal/evaluation.py](cleardeal/evaluation.py) | Independent oracle, local buyers, baseline, and evaluation |
| [cleardeal/server.py](cleardeal/server.py) | Local HTTP API and session management |
| [web/](web/) | Offline browser lab |
| [data/](data/) | Fictional catalogue and store policy |
| [tests/](tests/) | Core, evaluator, and HTTP integration checks |
| [evaluate.py](evaluate.py) | Benchmark and parameter-grid CLI |
| [fuzz_test.py](fuzz_test.py), [fairness_test.py](fairness_test.py) | Robustness and paired-history checks |
| [examples/validation/](examples/validation/) | Recorded evidence and selected transcripts |
| [docs/](docs/) | Architecture, protocol, methodology, and integration notes |

## Contributing

Keep changes easy to review and results easy to reproduce.

1. **Start a focused branch** from the latest `main`.
2. **Make the change** and update the relevant documentation. When behavior changes, include a focused regression test and run the unit suite.
3. **Evaluate strategy changes** on development seeds. Include the command, effective parameters, baseline comparison, and any changed failure counts in the pull request.
4. **Push your branch and open a pull request** describing the problem, resulting behavior, and verification. Collaborators with write access can push branches directly; other contributors can use a fork.

```bash
git switch main
git pull --ff-only
git switch -c feat/your-change
```

Use `outputs/` for local experiments. If updating `examples/validation/`, refresh the matching provenance and documentation together. Keep credentials and the organiser's starter kit out of commits; `official-kit/` and local environment files are ignored by the repository.

[Open an issue](https://github.com/CherithaK/cleardeal-agentx/issues) for a reproducible bug or proposed improvement. Helpful reports include the request or transcript, Python version, and expected versus observed behavior.

## Roadmap

- [ ] **Official kit adapter:** verify schema, rounding, acceptance semantics, and final-turn order against the organiser's harness.
- [ ] **Official development-set evidence:** run the provided baseline and adapted seller on identical official cases.
- [ ] **Live LLM buyer gym:** add interactive model buyers with recorded settings, bounded usage, and fresh conversations for changed sellers.
- [ ] **Visual browser QA:** complete desktop/mobile rendering, interaction, and accessibility checks. Current verification covers source syntax and HTTP/API behavior.

The [official integration guide](docs/official-integration.md) explains the next implementation steps.

## Scope

ClearDeal currently checks a catalogue snapshot and keeps negotiation sessions in memory. Changing products or quantities requires a new session; restarting the server clears sessions. The localhost demo does not reserve shared inventory, process payments, create orders, or provide production authentication.

The sample data is original and fictional. This implementation was written independently from the supplied v2 guide and public brief; no organiser code or datasets are republished. The repository makes no Rezolve service integration claim.

## References

- [Official AgentX competition page](https://techfest.org/competitions/agentx)
- [Public problem statement](https://techfest.org/media/compiProbStatement/AgentX.docx_2_compressed.pdf)
- User-supplied *AgentX Selling to Machines: Winning Build Guide v2*, 28 November 2026, used as the design brief.

---

**Good deals. Firm boundaries. Every decision open to inspection.**
