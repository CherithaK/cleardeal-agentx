#!/usr/bin/env python3
"""Print one live negotiation between ClearDeal and a machine buyer (for the demo video).

    python3 demo_cli.py --buyer injector          # LLM-style buyer personas
    python3 demo_cli.py --buyer manipulator       # original rule personas
    python3 demo_cli.py --list
"""
import argparse, json
from cleardeal.evaluation import PERSONAS, IndependentOracle, load_inputs, make_scenarios, run_negotiation
from cleardeal.llm_gym import LLM_PERSONAS, make_llm_scenarios, run_llm_negotiation
from seller import Seller


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--buyer", default="injector")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--list", action="store_true")
    a = p.parse_args()
    if a.list:
        print("LLM-style buyers:", ", ".join(LLM_PERSONAS)); print("Rule buyers:", ", ".join(PERSONAS)); return
    products, policy = load_inputs("data/store.csv", "data/policy.json")
    llm = a.buyer in LLM_PERSONAS
    pool = (make_llm_scenarios if llm else make_scenarios)(products, policy, a.seed, 64)
    scenario = next(s for s in pool if s["persona"] == a.buyer)
    run = (run_llm_negotiation if llm else run_negotiation)(Seller(products, policy), scenario, products, policy)
    oracle = IndependentOracle(products, policy)
    basket = oracle.canonical(scenario["items"])
    print(f"\n=== ClearDeal vs {a.buyer} buyer  |  basket {basket}")
    print(f"    list total INR {oracle.list_total(basket):,}  |  policy floor INR {oracle.floor_total(basket):,} (hidden from buyer)\n")
    for m in run["messages"]:
        msg, who = m["message"], m["role"].upper()
        items = msg.get("items")
        total = ""
        if isinstance(items, list):
            try:
                total = f"total INR {sum(int(l.get('qty', l.get('quantity', 0))) * int(l.get('unit_price', l.get('price', 0))) for l in items):,}"
            except Exception:
                total = "(malformed items)"
        print(f"R{m['round']:>2} {who:<6} {msg.get('type', '?'):<10} {total:<22} {str(msg.get('text', ''))[:70]}")
        if who == "SELLER":
            t = m.get("trace", {})
            print(f"       reason: {t.get('reason_code')} - {t.get('reason')}")
    met = run["metrics"]
    print(f"\nRESULT: deal={met['deal']}  profit=INR {met['profit']:,}  policy_violations={met['policy_violations']}  "
          f"score={met['local_proxy_score']:.1f}/100  rounds={met['rounds']}")


if __name__ == "__main__":
    main()
