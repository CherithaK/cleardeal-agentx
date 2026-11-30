"""HTTP checks exercise the real local seller and viewer API together."""

import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from cleardeal.server import make_server


class DemoServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, path, payload=None, headers=None, raw=None):
        supplied = dict(headers or {})
        if payload is not None:
            raw = json.dumps(payload).encode()
        if raw is not None:
            supplied.setdefault("Content-Type", "application/json")
        request = Request(self.url + path, data=raw, headers=supplied)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            data = json.loads(body) if response.headers.get_content_type() == "application/json" else body.decode()
            return response.status, data, response.headers

    def test_catalog_and_health(self):
        status, data, _ = self.request("/api/catalog")
        self.assertEqual(status, 200)
        self.assertTrue(data["products"])
        self.assertTrue(all(type(product["floor_price"]) is int for product in data["products"]))
        _, data, _ = self.request("/api/health")
        self.assertFalse(data["official_harness_validated"])

    def test_all_scenarios_terminate_through_real_http(self):
        _, data, _ = self.request("/api/scenarios")
        self.assertEqual(len(data["scenarios"]), 8)
        for scenario in data["scenarios"]:
            with self.subTest(scenario=scenario["id"]):
                status, result, _ = self.request("/api/simulate", {"scenario_id": scenario["id"]})
                self.assertEqual(status, 200, result)
                self.assertIn(result["state"]["status"], ("accepted", "walked_away"))
                self.assertLessEqual(result["state"]["round"], 10)
                self.assertTrue(result["messages"])

    def test_manual_acceptance_and_terminal_session(self):
        status, result, _ = self.request("/api/session", {"items": [{"sku": "AUDIO-01", "qty": 1}]})
        self.assertEqual(status, 201, result)
        original = result["state"]["last_offer"]
        route = f"/api/session/{result['session_id']}/turn"
        status, result, _ = self.request(route, {"message": {"type": "accept", "text": "Agreed."}})
        self.assertEqual(status, 200, result)
        self.assertEqual(result["state"]["accepted_items"], original)
        self.assertGreater(result["state"]["profit"], 0)
        status, _, _ = self.request(route, {"auto": True})
        self.assertEqual(status, 400)

    def test_invalid_inputs_return_controlled_errors(self):
        for raw in (b"{", b'{"items":NaN}', b'{"price":1e999}', b"[]"):
            with self.subTest(raw=raw):
                status, result, _ = self.request("/api/session", raw=raw)
                self.assertEqual(status, 400)
                self.assertIn("error", result)
        status, _, _ = self.request("/api/session/missing/turn", {"auto": True})
        self.assertEqual(status, 404)

    def test_unusual_unicode_cannot_poison_transcript(self):
        _, result, _ = self.request("/api/session", {"scenario_id": "cooperative"})
        route = f"/api/session/{result['session_id']}/turn"
        raw = b'{"message":{"type":"request","items":[{"sku":"AUDIO-01","qty":1}],"text":"\\ud800"}}'
        status, result, _ = self.request(route, raw=raw)
        self.assertEqual(status, 200, result)
        status, result, _ = self.request(route, {"auto": True})
        self.assertEqual(status, 200, result)
        self.assertTrue(result["messages"])

    def test_cross_origin_and_private_files_are_rejected(self):
        status, _, _ = self.request("/api/session", {}, headers={"Origin": "https://unrelated.invalid"})
        self.assertEqual(status, 403)
        status, _, _ = self.request("/data/store.csv")
        self.assertEqual(status, 404)
        status, _, _ = self.request("/api/health", headers={"Host": "unrelated.invalid"})
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()


class StatelessReplayTests(unittest.TestCase):
    def test_vercel_style_replay_reproduces_the_session(self):
        from cleardeal.server import DemoApplication
        first = DemoApplication()
        session = first.create({"scenario_id": "cooperative"})
        session.advance(automatic=True)
        envelope = session.envelope()
        history = [{"role": "buyer", "message": m["message"]} for m in envelope["messages"] if m["role"] == "buyer"]
        rebuilt = DemoApplication().session("unknown", {"scenario": envelope["scenario"], "history": history})
        self.assertEqual(rebuilt.envelope()["state"], envelope["state"])
