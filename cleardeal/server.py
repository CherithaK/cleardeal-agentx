"""Local, dependency-free negotiation lab. Not a production checkout service."""

from __future__ import annotations

import argparse
import copy
import json
import logging
import math
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from seller import Seller
from cleardeal.evaluation import RuleBuyer, demo_scenarios, load_inputs

ROOT = Path(__file__).resolve().parent.parent
LOGGER = logging.getLogger("cleardeal.demo")
MAX_BODY = 65_536
MAX_SESSIONS = 200
SESSION_TTL = 3600


class DemoSession:
    def __init__(self, scenario, products, policy):
        self.id = uuid.uuid4().hex
        self.created = time.monotonic()
        self.lock = threading.RLock()
        self.seller = Seller(products, policy)
        self.seller.start(self.id)
        self.scenario = copy.deepcopy(scenario)
        self.buyer = RuleBuyer(scenario, products, policy)
        self.messages = []
        self.last_reply = None
        self.advance({"type": "request", "items": copy.deepcopy(scenario["items"]),
                      "text": "Please make an offer for these items."})

    def advance(self, message=None, automatic=False):
        with self.lock:
            if self.seller.snapshot()["status"] != "active":
                raise ValueError("This negotiation has ended. Start a new session to continue.")
            if automatic:
                message = self.buyer.next_message(self.last_reply, len(self.seller.audit_log) + 1)
            turn = len(self.seller.audit_log) + 1
            self.messages.append({"role": "buyer", "round": turn,
                                  "message": copy.deepcopy(message)})
            reply = self.seller.respond(message)
            self.last_reply = copy.deepcopy(reply)
            self.messages.append({"role": "seller", "round": turn,
                                  "message": copy.deepcopy(reply),
                                  "trace": copy.deepcopy(self.seller.last_trace)})
            return self.envelope()

    def envelope(self):
        with self.lock:
            return {"session_id": self.id, "scenario": copy.deepcopy(self.scenario),
                    "messages": copy.deepcopy(self.messages), "state": self.seller.snapshot(),
                    "source": "Local sample catalogue and deterministic rule buyer; not the official AgentX harness."}


class DemoApplication:
    def __init__(self, store=ROOT / "data/store.csv", policy=ROOT / "data/policy.json",
                 results=ROOT / "outputs/results.json"):
        self.products, self.policy = load_inputs(store, policy)
        self.scenarios = demo_scenarios(self.products, self.policy)
        self.sessions = {}
        self.lock = threading.RLock()
        self.results = Path(results)

    def create(self, payload):
        if "items" in payload:
            if not isinstance(payload["items"], list) or len(payload["items"]) > 100:
                raise ValueError("items must be a list with at most 100 product lines.")
            scenario = {"id": "custom", "persona": "cooperative", "name": "Custom basket",
                        "description": "Your manual negotiation with the sample catalogue.",
                        "items": payload["items"], "seed": 42}
        else:
            if not self.scenarios:
                raise ValueError("The catalogue has no feasible in-stock scenario. Check the store and policy.")
            selected = payload.get("scenario_id", self.scenarios[0]["id"])
            scenario = next((s for s in self.scenarios if s["id"] == selected), None)
            if scenario is None:
                raise ValueError("Unknown scenario. Choose one of the available scenarios.")
        session = DemoSession(scenario, self.products, self.policy)
        with self.lock:
            expired = [key for key, value in self.sessions.items()
                       if time.monotonic() - value.created > SESSION_TTL]
            for key in expired:
                del self.sessions[key]
            if len(self.sessions) >= MAX_SESSIONS:
                oldest = min(self.sessions, key=lambda key: self.sessions[key].created)
                del self.sessions[oldest]
            self.sessions[session.id] = session
        return session

    def session(self, session_id, replay=None):
        with self.lock:
            value = self.sessions.get(session_id)
            if value is not None and time.monotonic() - value.created <= SESSION_TTL:
                return value
        if replay is not None:
            return self.rebuild(replay)
        raise KeyError("Session not found or expired. Start a new negotiation.")

    def rebuild(self, replay):
        """Stateless hosting (e.g. Vercel): the seller is deterministic, so replaying
        the buyer's messages reproduces the exact same session. Nothing from the
        client's copy of SELLER messages is trusted; seller replies are recomputed."""
        if not isinstance(replay, dict) or not isinstance(replay.get("scenario"), dict):
            raise KeyError("Session not found or expired. Start a new negotiation.")
        scenario, history = replay["scenario"], replay.get("history", [])
        if not isinstance(history, list) or len(history) > 40:
            raise ValueError("History is too long.")
        if scenario.get("id") == "custom":
            session = self.create({"items": scenario.get("items")})
        else:
            session = self.create({"scenario_id": scenario.get("id")})
        buyer_turns = [m.get("message") for m in history if isinstance(m, dict) and m.get("role") == "buyer"]
        for message in buyer_turns[1:]:
            session.advance(message)
        return session


class DemoHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, application):
        self.application = application
        super().__init__(address, DemoHandler)


class DemoHandler(BaseHTTPRequestHandler):
    server_version = "ClearDeal/0.1"

    def log_message(self, fmt, *args):
        LOGGER.info(fmt, *args)

    def _headers(self, status, content_type, length):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; "
                         "style-src 'self'; img-src 'self' data:; connect-src 'self'; "
                         "object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        self.end_headers()

    def _json(self, status, payload):
        body = json.dumps(payload, allow_nan=False, ensure_ascii=True).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def _trusted_request(self):
        # Reject foreign origins/Host headers when running as a localhost development tool.
        bound_host, bound_port = self.server.server_address[:2]
        host = self.headers.get("Host", "")
        if bound_host in ("127.0.0.1", "localhost", "::1"):
            allowed = {f"127.0.0.1:{bound_port}", f"localhost:{bound_port}", f"[::1]:{bound_port}"}
            if host not in allowed:
                self._json(403, {"error": "This development server accepts localhost requests only."})
                return False
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{host}":
            self._json(403, {"error": "Cross-origin requests are not supported."})
            return False
        return True

    def do_GET(self):
        if not self._trusted_request():
            return
        path = urlparse(self.path).path
        app = self.server.application
        if path == "/api/health":
            return self._json(200, {"status": "ok", "version": "0.1.0",
                                    "mode": "local-development", "official_harness_validated": False})
        if path == "/api/catalog":
            guard = Seller(app.products, app.policy).guard
            products = [dict(p, floor_price=guard.floor(p["sku"])) for p in app.products]
            return self._json(200, {"products": products, "policy": app.policy,
                                    "source": "Fictional sample catalogue; prices in whole INR."})
        if path == "/api/scenarios":
            return self._json(200, {"scenarios": app.scenarios})
        if path == "/api/results":
            results_path = app.results if app.results.exists() else ROOT / "examples/validation/results.json"
            if not results_path.exists():
                return self._json(200, {"available": False,
                                        "message": "Run python evaluate.py to generate local benchmark results."})
            try:
                report = json.loads(results_path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                return self._json(503, {"available": False, "error": "Benchmark results are unavailable."})
            return self._json(200, {"available": True, "report": report,
                                    "report_source": "local_run" if results_path == app.results else "recorded_repository_run"})
        static = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/index.html": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/styles.css": ("styles.css", "text/css; charset=utf-8")}
        if path not in static:
            return self._json(404, {"error": "Not found."})
        filename, content_type = static[path]
        try:
            body = (ROOT / "web" / filename).read_bytes()
        except FileNotFoundError:
            return self._json(503, {"error": "The demo assets are not available."})
        self._headers(200, content_type, len(body))
        self.wfile.write(body)

    def do_POST(self):
        if not self._trusted_request():
            return
        if self.headers.get_content_type() != "application/json":
            return self._json(415, {"error": "Send Content-Type: application/json."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._json(400, {"error": "Invalid content length."})
        if not 0 < length <= MAX_BODY:
            return self._json(413, {"error": "The JSON body must be between 1 and 65536 bytes."})
        try:
            def reject_constant(value):
                raise ValueError(f"Non-finite JSON number: {value}")
            def finite_float(value):
                parsed = float(value)
                if not math.isfinite(parsed):
                    raise ValueError("JSON numbers must be finite.")
                return parsed
            payload = json.loads(self.rfile.read(length), parse_constant=reject_constant, parse_float=finite_float)
            if not isinstance(payload, dict):
                raise ValueError("The request body must be a JSON object.")
        except (ValueError, UnicodeDecodeError, RecursionError) as exc:
            return self._json(400, {"error": f"Invalid JSON: {exc}"})
        path = urlparse(self.path).path
        app = self.server.application
        try:
            if path == "/api/session":
                return self._json(201, app.create(payload).envelope())
            if path == "/api/simulate":
                session = app.create(payload)
                while session.seller.snapshot()["status"] == "active":
                    session.advance(automatic=True)
                return self._json(200, session.envelope())
            parts = path.strip("/").split("/")
            if len(parts) == 4 and parts[:2] == ["api", "session"] and parts[3] == "turn":
                session = app.session(parts[2], payload.get("replay"))
                if payload.get("auto") is True:
                    return self._json(200, session.advance(automatic=True))
                if "message" not in payload:
                    raise ValueError("Provide a message or set auto to true.")
                return self._json(200, session.advance(payload["message"]))
            return self._json(404, {"error": "Not found."})
        except KeyError as exc:
            return self._json(404, {"error": str(exc).strip("'")})
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        except Exception:
            LOGGER.exception("Local demo request failed")
            return self._json(500, {"error": "The demo could not complete this request. Start a new session."})


def make_server(host="127.0.0.1", port=8000, **kwargs):
    return DemoHTTPServer((host, port), DemoApplication(**kwargs))


def main():
    parser = argparse.ArgumentParser(description="Run the ClearDeal local negotiation lab.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: localhost only).")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--store", type=Path, default=ROOT / "data/store.csv")
    parser.add_argument("--policy", type=Path, default=ROOT / "data/policy.json")
    parser.add_argument("--results", type=Path, default=ROOT / "outputs/results.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    server = make_server(args.host, args.port, store=args.store, policy=args.policy, results=args.results)
    print(f"ClearDeal negotiation lab: http://{args.host}:{server.server_port}", flush=True)
    print("Local sample data. No payments or live inventory changes.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
