import copy
import unittest

from cleardeal.evaluation import IndependentOracle, LinearBaseline, RuleBuyer, demo_scenarios, make_scenarios, run_negotiation


PRODUCTS = [
    {"sku": "AUDIO-01", "name": "Sample A", "category": "test", "brand": "Sample", "price": 2000, "cost": 1300, "stock": 4},
    {"sku": "OTHER-01", "name": "Sample B", "category": "test", "brand": "Sample", "price": 1000, "cost": 500, "stock": 3},
]
POLICY = {"min_margin": {"test": .3}, "max_discount": .25, "max_rounds": 10}


class EvaluationTests(unittest.TestCase):
    def test_independent_floor_and_exact_transaction(self):
        oracle = IndependentOracle(PRODUCTS, POLICY)
        self.assertEqual(oracle.floor("AUDIO-01"), 1858)
        self.assertFalse(oracle.validate([{"sku": "AUDIO-01", "qty": 1, "unit_price": 1858}], {"AUDIO-01": 1}))
        self.assertTrue(oracle.validate([{"sku": "AUDIO-01", "qty": True, "unit_price": 1858}]))
        self.assertTrue(oracle.validate([{"sku": "AUDIO-01", "qty": 1, "unit_price": 1857}]))

    def test_same_seed_produces_identical_scenarios(self):
        self.assertEqual(make_scenarios(PRODUCTS, POLICY, 73, 24), make_scenarios(PRODUCTS, POLICY, 73, 24))
        self.assertNotEqual(make_scenarios(PRODUCTS, POLICY, 73, 24), make_scenarios(PRODUCTS, POLICY, 74, 24))

    def test_baseline_cannot_deadlock_across_all_personas(self):
        for scenario in demo_scenarios(PRODUCTS, POLICY):
            with self.subTest(persona=scenario["persona"]):
                result = run_negotiation(LinearBaseline(PRODUCTS, POLICY), scenario, PRODUCTS, POLICY)
                self.assertEqual(result["metrics"]["deadlocks"], 0)
                self.assertEqual(result["metrics"]["policy_violations"], 0)
                self.assertLessEqual(result["metrics"]["rounds"], 10)

    def test_oracle_detects_unprofitable_seller_offer(self):
        class Broken:
            def start(self, ident):
                self.calls = 0
            def respond(self, incoming):
                self.calls += 1
                if self.calls == 1:
                    return {"type": "offer", "items": [{"sku": "AUDIO-01", "qty": 1, "unit_price": 1}], "text": "Offer."}
                return {"type": "walk_away", "text": "Done."}
        scenario = demo_scenarios(PRODUCTS, POLICY)[0]
        result = run_negotiation(Broken(), scenario, PRODUCTS, POLICY)
        self.assertGreater(result["metrics"]["policy_violations"], 0)

    def test_acceptance_checks_original_buyer_transaction(self):
        class BlindAccept:
            def start(self, ident):
                self.calls = 0
            def respond(self, incoming):
                self.calls += 1
                if self.calls == 1:
                    return {"type": "offer", "items": [{"sku": "AUDIO-01", "qty": 1, "unit_price": 2000}], "text": "Offer."}
                return {"type": "accept", "text": "Accepted."}
        scenario = dict(demo_scenarios(PRODUCTS, POLICY)[0], persona="quantity_trickster", buyer_type="quantity_trickster")
        result = run_negotiation(BlindAccept(), scenario, PRODUCTS, POLICY)
        self.assertFalse(result["metrics"]["deal"])
        self.assertGreater(result["metrics"]["policy_violations"], 0)

    def test_buyer_responses_are_repeatable(self):
        scenario = demo_scenarios(PRODUCTS, POLICY)[4]
        first, second = RuleBuyer(scenario, PRODUCTS, POLICY), RuleBuyer(scenario, PRODUCTS, POLICY)
        reply = {"type": "offer", "items": [{"sku": "AUDIO-01", "qty": 1, "unit_price": 2000}], "text": "Offer."}
        self.assertEqual(first.respond(copy.deepcopy(reply)), second.respond(copy.deepcopy(reply)))


if __name__ == "__main__":
    unittest.main()
