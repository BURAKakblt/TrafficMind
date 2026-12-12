import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.core.config import Settings
from backend.main import create_app
from experiments.store import ResultStore

FAST = {"scenario_id": "balanced_traffic", "controller_id": "fixed_time", "duration_s": 30, "speed": 100}


def wait_for(client, states, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get("/api/simulation/status").json()
        if status["state"] in states:
            return status
        time.sleep(0.05)
    raise AssertionError(f"state not in {states}: {status}")


class BackendTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(Settings(results_root=Path(self.tmp.name)))
        self.client = TestClient(self.app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.tmp.cleanup()


class CatalogTests(BackendTestCase):
    def test_health_scenarios_and_controllers(self) -> None:
        health = self.client.get("/api/health").json()
        self.assertEqual((health["status"], health["simulation_state"]), ("ok", "idle"))

        scenarios = self.client.get("/api/scenarios").json()["scenarios"]
        self.assertEqual(len(scenarios), 5)
        detail = self.client.get("/api/scenarios/rush_hour").json()
        self.assertEqual(detail["demand"]["north"]["vehicles_per_hour"], 850)
        self.assertEqual(self.client.get("/api/scenarios/nope").status_code, 404)

        with patch("reinforcement_learning.agents.inference.MODELS_ROOT", Path(self.tmp.name) / "missing"):
            controllers = {c["controller_id"]: c for c in self.client.get("/api/controllers").json()["controllers"]}
        self.assertEqual({cid: c["available"] for cid, c in controllers.items()}, {
            "fixed_time": True, "density_based": True, "standard_dqn": False, "human_centric_dqn": False,
        })
        self.assertTrue(controllers["standard_dqn"]["unavailable_reason"])
        self.assertIn("max_green_s", controllers["density_based"]["parameters"])
        self.assertIn("/api/simulation/start", self.client.get("/openapi.json").json()["paths"])

    def test_network_geometry(self) -> None:
        network = self.client.get("/api/network").json()
        light = network["traffic_lights"][0]
        self.assertEqual((light["id"], light["link_count"]), ("center", 12))
        self.assertEqual(set(network["approaches"]), {"north", "south", "east", "west"})
        approach = next(e for e in network["edges"] if e["id"] == "north_in")
        self.assertEqual((approach["role"], approach["direction"], len(approach["lanes"])), ("approach", "north", 2))
        self.assertGreater(network["bounds"]["max_y"], network["bounds"]["min_y"])
        # Vehicles on north_in drive south: heading close to 180 deg.
        self.assertAlmostEqual(approach["lanes"][0]["heading_deg"], 180.0, delta=5.0)


class SimulationControlTests(BackendTestCase):
    def test_lifecycle(self) -> None:
        started = self.client.post("/api/simulation/start", json={**FAST, "speed": 5}).json()
        self.assertEqual((started["state"], started["config"]["seed"]), ("running", 42))
        self.assertEqual(self.client.post("/api/simulation/start", json=FAST).status_code, 409)

        paused = self.client.post("/api/simulation/pause").json()
        time.sleep(0.6)
        still = self.client.get("/api/simulation/status").json()
        self.assertEqual((still["state"], still["time_s"]), ("paused", paused["time_s"]))
        self.assertEqual(self.client.post("/api/simulation/resume").json()["state"], "running")
        self.assertEqual(self.client.get("/api/simulation/state").status_code, 200)

        self.assertEqual(self.client.post("/api/simulation/stop").json()["state"], "stopped")
        metrics = self.client.get("/api/simulation/metrics").json()
        self.assertTrue(metrics["final"])
        self.assertIn("waiting", metrics["report"])
        self.assertEqual(self.client.post("/api/simulation/reset", json={}).json()["state"], "idle")
        self.assertEqual(self.client.get("/api/simulation/state").status_code, 404)
        restarted = self.client.post("/api/simulation/reset", json={"restart": True}).json()
        self.assertEqual(restarted["state"], "running")
        self.assertEqual(wait_for(self.client, {"completed"})["time_s"], 30.0)

    def test_speed_does_not_change_physics(self) -> None:
        reports = []
        for change_speed in (False, True):
            self.client.post("/api/simulation/reset", json={})
            self.client.post("/api/simulation/start", json={**FAST, "speed": 100 if not change_speed else 20})
            if change_speed:
                time.sleep(0.2)
                self.assertEqual(self.client.patch("/api/simulation/speed", json={"speed": 100}).json()["speed"], 100)
            wait_for(self.client, {"completed"})
            report = self.client.get("/api/simulation/metrics").json()["report"]
            report["run"].pop("wall_clock_s")
            reports.append(report)
        self.assertEqual(reports[0], reports[1])

    def test_invalid_requests(self) -> None:
        cases = [
            {**FAST, "scenario_id": "nope"},
            {**FAST, "seed": -1},
            {**FAST, "speed": 0},
            {**FAST, "unknown": 1},
            {**FAST, "controller_params": {"no_such_param": 1}},
            {**FAST, "density": 9},
            {**FAST, "passengers": {"car": 0, "bus": 40, "ambulance": 2}},
        ]
        for body in cases:
            with self.subTest(body=body):
                response = self.client.post("/api/simulation/start", json=body)
                self.assertEqual(response.status_code, 422)
                self.assertIn("error", response.json())
        self.assertEqual(self.client.post("/api/simulation/pause").status_code, 409)
        self.assertEqual(self.client.patch("/api/simulation/speed", json={"speed": 1000}).status_code, 422)

    def test_unavailable_dqn_is_rejected(self) -> None:
        for cid in ("standard_dqn", "human_centric_dqn"):
            with patch("reinforcement_learning.agents.inference.MODELS_ROOT", Path(self.tmp.name) / "missing"):
                response = self.client.post("/api/simulation/start", json={**FAST, "controller_id": cid})
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()["error"]["code"], "controller_unavailable")
        self.assertEqual(self.client.get("/api/simulation/status").json()["state"], "idle")


class WebSocketTests(BackendTestCase):
    def test_browser_origin_restricts_control_and_live_stream(self) -> None:
        unknown = {"Origin": "https://example.invalid"}
        response = self.client.post("/api/simulation/reset", headers=unknown)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "origin_not_allowed")
        with self.assertRaises(WebSocketDisconnect) as rejected:
            with self.client.websocket_connect("/ws/simulation", headers=unknown):
                self.fail("The unknown browser origin was accepted")
        self.assertEqual(rejected.exception.code, 1008)

        trusted = {"Origin": "http://127.0.0.1:5173"}
        self.assertEqual(self.client.post("/api/simulation/reset", headers=trusted).status_code, 200)
        with self.client.websocket_connect("/ws/simulation", headers=trusted) as websocket:
            self.assertEqual(websocket.receive_json()["type"], "hello")

    def test_live_frames_from_the_simulation(self) -> None:
        with self.client.websocket_connect("/ws/simulation") as ws:
            hello = ws.receive_json()
            self.assertEqual((hello["type"], hello["schema_version"]), ("hello", "1"))
            self.client.post("/api/simulation/start", json={**FAST, "speed": 50, "duration_s": 20})
            seen, frame = set(), None
            while "completed" not in seen:
                message = ws.receive_json()
                seen.add(message["type"])
                if message["type"] == "frame" and message["payload"]["vehicles"]:
                    frame = message["payload"]
        self.assertIn("status", seen)
        vehicle = frame["vehicles"][0]
        for key in ("id", "type", "x", "y", "heading_deg", "speed_mps", "passengers", "accumulated_waiting_s"):
            self.assertIn(key, vehicle)
        self.assertEqual(set(frame["approaches"]), {"north", "south", "east", "west"})
        self.assertEqual(len(frame["signal"]["state"]), 12)

        with self.client.websocket_connect("/ws/simulation") as late:
            hello = late.receive_json()  # newcomer gets the current state
            self.assertEqual(hello["payload"]["status"]["state"], "completed")
            self.assertIsNotNone(hello["payload"]["frame"])


class ExperimentApiTests(BackendTestCase):
    def test_reads_results_and_validates_paths(self) -> None:
        self.assertEqual(self.client.get("/api/experiments").json(), {"groups": []})
        store = ResultStore(Path(self.tmp.name) / "g1")
        base = {"scenario_id": "balanced_traffic", "ambulance_priority": False, "seed": 42, "duration_s": 300.0,
                "started_at": None, "finished_at": None, "demand_fingerprint": "f", "route_file_sha256": "h"}
        metrics = lambda v: {"waiting": {"mean_vehicle_waiting_s": v}, "emissions": {"co2_g": None}}
        store.append({**base, "experiment_id": "a", "controller_id": "fixed_time", "status": "success",
                      "error": None, "metrics": metrics(10.0)})
        store.append({**base, "experiment_id": "b", "controller_id": "density_based", "status": "success",
                      "error": None, "metrics": metrics(5.0)})
        store.append({**base, "experiment_id": "c", "controller_id": "standard_dqn", "status": "failed",
                      "error": {"type": "ControllerUnavailableError", "message": "x"}, "metrics": None})

        groups = self.client.get("/api/experiments").json()["groups"]
        self.assertEqual((groups[0]["group_id"], groups[0]["successful"], groups[0]["failed"]), ("g1", 2, 1))
        detail = self.client.get("/api/experiments/g1", params={"controller_id": "fixed_time"}).json()
        self.assertEqual([r["experiment_id"] for r in detail["successful"]], ["a"])
        self.assertIsNone(detail["successful"][0]["metrics"]["emissions"]["co2_g"])  # null stays null
        self.assertEqual(len(self.client.get("/api/experiments/g1").json()["failed"]), 1)

        summary = self.client.get("/api/experiments/g1/summary").json()["summary"]
        pair = next(p for p in summary["paired"] if p["metric"] == "waiting.mean_vehicle_waiting_s")
        self.assertEqual(pair["mean_improvement_pct"], 50.0)
        self.assertEqual(len(summary["failed"]), 1)

        self.assertEqual(self.client.get("/api/experiments/missing").status_code, 404)
        for bad in ("..", "..%2F..%2Fetc", "a b", ".hidden"):
            with self.subTest(bad=bad):
                self.assertIn(self.client.get(f"/api/experiments/{bad}").status_code, (404, 422))


class ShutdownTests(unittest.TestCase):
    def test_shutdown_closes_sumo_and_worker(self) -> None:
        app = create_app()
        with TestClient(app) as client:
            client.post("/api/simulation/start", json={**FAST, "speed": 1, "duration_s": 300})
            manager = app.state.manager
            self.assertTrue(manager.session_open)
        self.assertFalse(manager.worker_alive)
        self.assertFalse(manager.session_open)


if __name__ == "__main__":
    unittest.main()
