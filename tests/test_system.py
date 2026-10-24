"""Smoke coverage for risk rules, API boundaries, and operator workflows."""
from __future__ import annotations

import http.cookiejar
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

_db_dir = tempfile.TemporaryDirectory(prefix="aegis-tests-")
os.environ["AEGIS_MODE"] = "demo"
os.environ["AEGIS_DB"] = os.path.join(_db_dir.name, "test.sqlite3")
os.environ["AEGIS_ADMIN_USER"] = "testadmin"
os.environ["AEGIS_ADMIN_PASSWORD"] = "test-password-only"

from app.risk import assess_zone
from app import server


class RiskRuleTests(unittest.TestCase):
    def setUp(self):
        self.zone = {"capacity": 100, "density_caution": 1.0,
                     "density_high": 2.0, "density_critical": 3.0}

    def test_low_signals_are_normal(self):
        risk = assess_zone(self.zone,
                           {"occupancy": 30, "density": .5, "inflow": 10, "outflow": 10, "stagnation": .1},
                           [{"occupancy": 30}] * 4)
        self.assertEqual(risk["level"], "normal")

    def test_two_signals_raise_caution(self):
        risk = assess_zone(self.zone,
                           {"occupancy": 88, "density": 1.4, "inflow": 10, "outflow": 10, "stagnation": 0},
                           [{"occupancy": 80}, {"occupancy": 83}, {"occupancy": 88}])
        self.assertEqual(risk["level"], "caution")
        self.assertGreaterEqual(len(risk["signals"]), 2)

    def test_severe_level_needs_multiple_indicators(self):
        only_density = assess_zone(self.zone,
            {"occupancy": 40, "density": 3.3, "inflow": 5, "outflow": 8, "stagnation": .1}, [])
        self.assertNotIn(only_density["level"], ("high", "critical"))
        combined = assess_zone(self.zone,
            {"occupancy": 105, "density": 3.3, "inflow": 30, "outflow": 5, "stagnation": .8},
            [{"occupancy": 70}, {"occupancy": 87}, {"occupancy": 105}])
        self.assertEqual(combined["level"], "critical")
        self.assertIn("verify", combined["actions"][0].lower())


class ApiWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)
        _db_dir.cleanup()

    def setUp(self):
        self.jar = http.cookiejar.CookieJar()
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        request = urllib.request.Request(self.base + "/api/login",
            data=json.dumps({"username":"testadmin", "password":"test-password-only"}).encode(),
            headers={"Content-Type":"application/json"}, method="POST")
        with self.client.open(request) as response:
            self.assertEqual(response.status, 200)
        self.csrf = next(c.value for c in self.jar if c.name == "aegis_csrf")

    def request(self, path, method="GET", body=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type":"application/json"}
        if method != "GET":
            headers["X-Aegis-CSRF"] = self.csrf
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        with self.client.open(request) as response:
            return response.status, response.headers, response.read()

    def test_session_and_simulation_are_explicit(self):
        _, _, raw = self.request("/api/overview")
        payload = json.loads(raw)
        self.assertEqual(payload["mode"], "demo")
        self.assertIn("SIMULATION", payload["source_label"])
        self.assertEqual(sum(c["source"] == "demo" for c in payload["cameras"]), 6)
        self.assertEqual(sum(c["status"] == "simulation" for c in payload["cameras"] if c["source"] == "demo"), 4)
        self.assertTrue(all(z["source"] == "simulation" for z in payload["zones"]))

    def test_camera_registration_stays_unverified_until_tested(self):
        _, _, raw = self.request("/api/cameras", "POST", {
            "name":"Entry test","rtsp_url":"rtsps://10.0.0.18/live",
            "location":"Entry","group_name":"Entrance","zone_id":"z-plaza"})
        created = json.loads(raw)
        _, _, raw = self.request("/api/cameras")
        camera = next(c for c in json.loads(raw) if c["id"] == created["id"])
        self.assertEqual(camera["status"], "unverified")
        self.assertNotIn("uri", camera)
        self.assertNotIn("password", camera)

    def test_incident_acknowledge_and_resolve(self):
        _, _, raw = self.request("/api/incidents", "POST", {
            "category":"flow","severity":"high","title":"Test queue review","location":"North",
            "zone_id":"z-plaza"})
        incident_id = json.loads(raw)["id"]
        self.request(f"/api/incidents/{incident_id}/ack", "POST", {})
        _, _, raw = self.request("/api/incidents")
        row = next(i for i in json.loads(raw) if i["id"] == incident_id)
        self.assertEqual(row["status"], "acknowledged")
        self.request(f"/api/incidents/{incident_id}/resolve", "POST", {"note":"Validation complete"})
        _, _, raw = self.request("/api/incidents?status=resolved")
        row = next(i for i in json.loads(raw) if i["id"] == incident_id)
        self.assertEqual(row["status"], "resolved")
        self.assertEqual(row["notes"][-1]["text"], "Validation complete")

    def test_bad_zone_thresholds_are_rejected(self):
        req = urllib.request.Request(self.base + "/api/zones",
            data=json.dumps({"name":"Invalid","capacity":50,"area_m2":20,
                "boundary":[[.1,.1],[.3,.1],[.3,.3]],"density_caution":2,
                "density_high":1,"density_critical":3,"safe":True}).encode(),
            headers={"Content-Type":"application/json","X-Aegis-CSRF":self.csrf},method="POST")
        with self.assertRaises(urllib.error.HTTPError) as err:
            self.client.open(req)
        self.assertEqual(err.exception.code, 400)
        response = err.exception.read().decode()
        err.exception.close()
        self.assertIn("thresholds must increase", response)

    def test_mutations_require_a_session(self):
        request = urllib.request.Request(self.base + "/api/incidents", data=b"{}",
            headers={"Content-Type":"application/json"}, method="POST")
        opener = urllib.request.build_opener()
        with self.assertRaises(urllib.error.HTTPError) as err:
            opener.open(request)
        self.assertEqual(err.exception.code, 401)
        err.exception.close()

    def test_liveness_and_static_shell_are_available(self):
        with urllib.request.urlopen(self.base + "/healthz") as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read())["status"], "ok")
        _, headers, raw = self.request("/")
        self.assertIn(b"DEMONSTRATION MODE", raw)
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))


if __name__ == "__main__":
    unittest.main()
