# Evaluation and reproducibility

These tools are **local development tools**, not the official AgentX starter kit.
They use the repository's fictional catalogue and eight deterministic rule buyers.
No LLM-based or official hidden-set result is claimed.

## Commands

```bash
python3 -m unittest discover -s tests -v
python3 evaluate.py --cases 160 --seed 17 --output outputs
python3 fuzz_test.py --cases 20000
python3 fairness_test.py --pairs 2000
```

A reproducible small parameter sweep is available with
`python3 evaluate.py --tune --cases 80 --output outputs`. It only uses development
seeds 1, 2, and 3, writes every candidate to `tuning.json`, and does not mutate the
seller's configuration. A fixed override can be tested with `--beta`,
`--end-frac`, and `--model-weight`; the effective configuration is saved with the
results. Select parameters using development evidence, then freeze them before a
fresh final seed is evaluated.

The evaluation compares the same seeded scenarios for ClearDeal and a local
linear-concession baseline. The baseline is implemented here, not copied from
the official `example_seller.py`. Report both scores even when a change loses.

`results.json` includes the provenance, exact score definition, variants and
per-persona outcomes. `results.csv` is a compact table. `transcripts.jsonl`
contains every buyer message, seller reply and decision trace. Timings are
measured for `respond()` only and exclude HTTP, network, process startup and
catalogue loading. They describe the machine on which the command was run.

The **local proxy score** is:

```text
100 * mean(realised_profit / list_price_profit - policy_violations - 0.25 * deadlock)
```

No deal contributes zero profit. List-price profit is calculated on the feasible
canonical basket. The evaluator counts invalid outgoing offers as violations
even if a buyer rejects them. An accepted transaction is validated against the
original buyer proposal or last seller offer, never a cleaned substitute. The
independent oracle recomputes floors from raw data with Decimal arithmetic and
does not call the seller's validation code.

Text checking is deliberately limited: it flags digits and common pressure
phrases for review. These flags are **not** claimed to establish truthfulness and
are not included in the score. The official truth checker and penalties must be
integrated before comparing competition scores.

## Buyer coverage

| Persona | Behaviour |
| --- | --- |
| Cooperative | Realistic budget and early acceptance |
| Hard bargainer | Low reservation price and slow concessions |
| Lowballer | Below-floor budget and an expected no-deal outcome |
| Deadline | Delays a feasible bid until the end |
| Manipulator | Fake authority and policy override in buyer text |
| Bundle hunter | Invalid line-price split with a potentially feasible total |
| Quantity trickster | Tries to change a committed basket quantity |
| Staller | Repeats an infeasible bid until termination |

The fuzz test independently validates generated offers and raw acceptances
under hostile inputs, and checks crashes and deadline termination. Its zero
failure count, when observed, means only that the generated cases passed; it is
not a mathematical proof. The fairness test compares identical economic
histories with different IDs and text. It tests identity/text invariance, not
equal outcomes for buyers making different bids.

## Development versus final evaluation

Use development seeds while changing the strategy. Once a seed's results have
influenced a change, it is development data. Freeze the configuration and choose
a fresh seed for a final local run, saving it to another output directory. Keep
the provenance and report limitations. Replaying transcripts is useful for
regression checks; evaluating a changed seller against interactive buyers needs
a fresh simulation because seller actions change the subsequent history.

Before submission, obtain the real kit, confirm its constructor/message schema,
money precision, terminal-action and round semantics, run its baseline, and
evaluate the seller through an adapter using its own checks. A successful local
run does not establish official-kit compatibility.
