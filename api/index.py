"""Vercel serverless entry point for the ClearDeal negotiation lab.

Vercel functions are stateless, so each turn carries the buyer's message
history and the deterministic seller replays it (see DemoApplication.rebuild).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cleardeal.server import DemoApplication, DemoHandler  # noqa: E402

_APP = DemoApplication(results=ROOT / "outputs/results.json")


class _Server:
    application = _APP
    server_address = ("0.0.0.0", 443)


class handler(DemoHandler):
    def setup(self):
        super().setup()
        self.server = _Server()

    def _trusted_request(self):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if origin and origin not in (f"https://{host}", f"http://{host}"):
            self._json(403, {"error": "Cross-origin requests are not supported."})
            return False
        return True
