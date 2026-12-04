"""Run the local GymIQ dashboard: python app.py (http://127.0.0.1:8501)."""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from gymiq.data import InputError
from gymiq.optimizer import InfeasiblePlan, SolverError
from gymiq.region import RegionLookupError, fetch_zcta_context
from gymiq.service import get_config, parse_uploaded_demand, run_scenario, run_sensitivity

ROOT = Path(__file__).resolve().parent


class GymIQHandler(BaseHTTPRequestHandler):
    server_version = "GymIQ/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        # Keep console output focused on errors; do not log uploaded inputs.
        if args and str(args[1] if len(args) > 1 else "").startswith("5"):
            super().log_message(fmt, *args)

    def _send(self, data: bytes, kind: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, data: dict, status: int = 200) -> None:
        encoded = json.dumps(data, allow_nan=False).encode("utf-8")
        self._send(encoded, "application/json; charset=utf-8", status)

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/":
            self._send((ROOT / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/api/config":
            self._json(get_config())
        elif url.path == "/api/region":
            try:
                zcta = parse_qs(url.query).get("zcta", [""])[0]
                self._json(fetch_zcta_context(zcta))
            except RegionLookupError as error:
                self._json({"error": str(error)}, 400)
        elif url.path == "/demand-template.csv":
            self._send((ROOT / "data" / "regional_demand_template.csv").read_bytes(), "text/csv; charset=utf-8")
        elif url.path == "/_health":
            self._json({"status": "ok"})
        else:
            self._json({"error": "Page not found."}, 404)

    def do_POST(self) -> None:
        route = urlsplit(self.path).path
        routes = {"/api/optimize": run_scenario, "/api/sensitivity": run_sensitivity}
        if route not in {*routes, "/api/parse-demand"}:
            self._json({"error": "Page not found."}, 404)
            return
        # Same-origin API for a local app. No uploaded files are written to disk.
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            self._json({"error": "Use this app from its local dashboard."}, 403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1_000_000:
                raise InputError("Supply a JSON request smaller than 1 MB.")
            payload = json.loads(self.rfile.read(size), parse_constant=lambda _: None)
            if not isinstance(payload, dict):
                raise InputError("Supply a JSON object.")
            result = parse_uploaded_demand(payload.get("csv")) if route == "/api/parse-demand" else routes[route](payload)
            self._json(result)
        except (InputError, InfeasiblePlan, ValueError, TypeError, UnicodeError) as error:
            self._json({"error": str(error)}, 400)
        except SolverError as error:
            self._json({"error": str(error)}, 503)
        except Exception:
            self._json({"error": "Unexpected application error. Check the input and try again."}, 500)


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the GymIQ local equipment planner.")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), GymIQHandler)
    except OSError as error:
        print(f"Could not start GymIQ: {error}. Try python app.py --port 8502", file=sys.stderr)
        raise SystemExit(1) from error
    print(f"GymIQ is ready at http://127.0.0.1:{args.port}", flush=True)
    print("Press Control+C to stop. Demo inputs are synthetic.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGymIQ stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
