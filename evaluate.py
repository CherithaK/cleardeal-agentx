#!/usr/bin/env python3
"""Run local synthetic evaluation. This is NOT the official AgentX evaluate.py."""
import argparse
import json
import platform
from pathlib import Path
from cleardeal.evaluation import evaluate_suite, load_inputs, tune_parameters, write_outputs


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=root / "data/store.csv")
    parser.add_argument("--policy", type=Path, default=root / "data/policy.json")
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--cases", type=int, default=160)
    parser.add_argument("--output", type=Path, default=root / "outputs")
    parser.add_argument("--tune", action="store_true", help="Run a small grid on development seeds 1,2,3 only")
    parser.add_argument("--beta", type=float, default=None)
    parser.add_argument("--end-frac", type=float, default=None)
    parser.add_argument("--model-weight", type=float, default=None)
    args = parser.parse_args()
    if not 1 <= args.cases <= 100000:
        parser.error("--cases must be between 1 and 100000")
    products, policy = load_inputs(args.store, args.policy)
    if args.tune:
        report = tune_parameters(products, policy, cases=args.cases)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "tuning.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print("DEVELOPMENT-ONLY GRID - NOT OFFICIAL AGENTX SCORES")
        print(json.dumps({key: value for key, value in report.items() if key != "candidates"}, indent=2))
        print(json.dumps({"top_candidates": report["candidates"][:5]}, indent=2))
        return 0
    config = {key: value for key, value in {"beta": args.beta, "end_frac": args.end_frac,
                                           "model_weight": args.model_weight}.items() if value is not None}
    report, transcripts = evaluate_suite(products, policy, args.seed, args.cases, config=config or None)
    report["provenance"]["environment"] = {"python": platform.python_version(), "system": platform.system(), "machine": platform.machine()}
    write_outputs(report, transcripts, args.output)
    compact = {name: {key: value for key, value in row.items() if key != "by_persona"}
               for name, row in report["variants"].items()}
    print("LOCAL SYNTHETIC RESULTS - NOT OFFICIAL AGENTX SCORES")
    print(json.dumps(compact, indent=2))
    print(f"Saved results and full transcripts to {args.output}")
    return int(any(row["policy_violations"] or row["crashes"] or row["deadlocks"]
                   for row in report["variants"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
