"""Exercise a real loopback HTTP server without external network access."""

from http.server import ThreadingHTTPServer
import json
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from app import GymIQHandler
from gymiq.service import default_payload


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), GymIQHandler)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.opener = build_opener(ProxyHandler({}))

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=2)

    def request(self, path, payload=None, raw=None, headers=None):
        body = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
        request = Request(self.base + path, data=body, headers=headers or {})
        try:
            response = self.opener.open(request, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read())

    def test_health_config_and_unknown_routes(self):
        self.assertEqual(self.request("/_health"), (200, {"status": "ok"}))
        status, config = self.request("/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(len(config["catalog"]), 13)
        self.assertEqual(self.request("/unknown")[0], 404)

    def test_valid_optimization_and_bad_inputs_return_json(self):
        status, result = self.request("/api/optimize", default_payload())
        self.assertEqual(status, 200)
        self.assertEqual(result["recommended"]["status"], "optimal")
        for body in [b"not JSON", b"[]", b"{}"]:
            with self.subTest(body=body):
                status, error = self.request("/api/optimize", raw=body)
                self.assertEqual(status, 400)
                self.assertIn("error", error)
                self.assertNotIn("Traceback", error["error"])

    def test_external_origin_is_rejected_and_internal_errors_are_redacted(self):
        status, _ = self.request("/api/optimize", {}, headers={"Origin": "https://example.com"})
        self.assertEqual(status, 403)
        with patch("app.run_scenario", side_effect=RuntimeError("private secret")), patch.object(GymIQHandler, "log_message"):
            status, error = self.request("/api/optimize", {})
        self.assertEqual(status, 500)
        self.assertNotIn("private secret", error["error"])

    def test_invalid_region_fails_without_network_and_csv_upload_works(self):
        self.assertEqual(self.request("/api/region?zcta=bad")[0], 400)
        import pandas as pd
        frame = pd.DataFrame(default_payload()["demand"])
        frame["region"] = "02108"
        status, parsed = self.request("/api/parse-demand", {"csv": frame.to_csv(index=False)})
        self.assertEqual(status, 200)
        self.assertIn("02108", parsed["profiles"])


if __name__ == "__main__":
    unittest.main()
