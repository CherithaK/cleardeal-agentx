# Validation record

Recorded on 29 November 2026. This record describes the repository's fictional catalogue, deterministic rule buyers and local protocol. It does not establish official AgentX performance or readiness for live commerce.

## Frozen strategy

`beta=0.7`, `end_frac=0.15`, `model_weight=0.15`; other StrategyConfig options retain their defaults. A grid of 24 settings used development seeds 1, 2 and 3 with 80 cases per seed. Seed 829 was used only after selecting the configuration. The selected grid and all candidates are preserved in `examples/validation/tuning.json`.

## Recorded final run

```bash
python3 evaluate.py --cases 240 --seed 829 --output outputs
```

ClearDeal's local proxy score was **55.800485**, compared with **54.547092** for the local linear baseline. Each closed **180 of 240** cases. Total sample profit was **INR 368,743** versus **INR 359,439**. Neither recorded policy violations, deadlocks or crashes. ClearDeal averaged **7.9458** rounds compared with **7.8333**.

Seller-call latency on this execution host averaged **0.0551 ms**, with **0.0884 ms** at the 95th percentile. These values exclude initial catalogue loading, HTTP and browser rendering, are specific to this host and workload, and are not a production performance claim. The recorded environment and core hash are in `run-info.json`.

The two intentionally infeasible buyer personas account for 60 no-deal cases. A 75% deal rate on this constructed mixture must not be extrapolated to a real store or the competition's hidden buyer distribution.

## Safety and invariant checks

- **35 unit and HTTP integration tests passed.** They include exact accepted transactions, invalid types, policy floor rounding, stock caps, deadline closure, bundle repair, state isolation, all eight HTTP scenarios, foreign-origin rejection, non-finite JSON rejection and unusual Unicode transcript handling.
- **20,000 fuzz negotiations / 97,886 seller calls:** zero policy violations, crashes, deadlocks or invalid reply types observed.
- **2,000 fairness pairs / 15,834 compared turns:** zero mismatches in action or economic terms under identical economic histories and changed buyer identity/free text.

See the JSON reports in `examples/validation` for seeds, scope and failure counts. Fuzzing and paired tests are evidence of the generated cases, not a proof of correctness for every input or deployment environment.

## UI checks and remaining work

JavaScript syntax and live API response contracts were checked. Every demo persona terminated through the HTTP API. Rendering code handles malformed buyer lines without trusting them as valid prices and uses text nodes for untrusted content.

**Visual browser testing remains pending.** This executor lacked a usable browser binary, the browser download was unavailable, and the remote browser could not reach the executor's local app. No desktop/mobile screenshot verification or successful browser-console run is claimed.

Official harness adaptation, its public development-set evaluation, live LLM buyer testing, and production service controls remain separate work. See `official-integration.md`.
