#!/usr/bin/env python3
"""Benchmark sellers on BOTH local suites: 8 rule personas and 8 LLM-style personas."""
import argparse, json, sys
from cleardeal.evaluation import (LinearBaseline, load_inputs, make_scenarios, run_negotiation, summarise)
from cleardeal.llm_gym import make_llm_scenarios, run_llm_negotiation, summarise_llm
from seller import Seller

def bench(factory, products, policy, seeds, cases):
    rule, llm = [], []
    for seed in seeds:
        rule += [run_negotiation(factory(), s, products, policy) for s in make_scenarios(products, policy, seed, cases)]
        llm += [run_llm_negotiation(factory(), s, products, policy) for s in make_llm_scenarios(products, policy, seed, cases)]
    r, l = summarise(rule), summarise_llm(llm)
    return {"rule_score": round(r["local_proxy_score"], 2), "rule_deals": r["deals"],
            "rule_viol": r["policy_violations"], "rule_deadlocks": r["deadlocks"],
            "llm_score": l["score"], "llm_deals": l["deals"], "llm_viol": l["violations"],
            "llm_deadlocks": l["deadlocks"], "llm_rounds": l["mean_rounds"], "cases": l["cases"],
            "llm_by_persona": l["by_persona"]}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", default="829,830,831")
    p.add_argument("--cases", type=int, default=240)
    p.add_argument("--config", default="{}")
    a = p.parse_args()
    products, policy = load_inputs("data/store.csv", "data/policy.json")
    seeds = [int(x) for x in a.seeds.split(",")]
    cfg = json.loads(a.config)
    out = {"baseline": bench(lambda: LinearBaseline(products, policy), products, policy, seeds, a.cases),
           "cleardeal": bench(lambda: Seller(products, policy, config=cfg or None), products, policy, seeds, a.cases)}
    print(json.dumps(out, indent=1))
