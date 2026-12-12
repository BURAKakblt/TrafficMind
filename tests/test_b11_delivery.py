"""B11 delivery checks: paths the earlier stage tests did not cover.

- The real Uvicorn server speaks WebSocket (needs the ``websockets``
  package; TestClient does not, which once hid a missing dependency).
- Controller parameters from the web form are validated by the backend.
- A learned controller registered like Sude's (tests/b11_stub_controller.py,
  a scripted policy, not a model) becomes available in the API, runs, and is
  picked up by the experiment runner's child processes.
- Missing model files give a uniform 409 error body instead of a bare 500.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import uvicorn
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app
from simulation.controllers import registry
from simulation.controllers.learned import LearnedControllerConfig, ModelNotFoundError
from simulation.controllers.registry import ControllerSpec, register_controller

ROOT = Path(__file__).resolve().parents[1]
FAST = {"scenario_id": "balanced_traffic", "duration_s": 30, "speed": 100}


def wait_for(client, states, timeout=30.0):
    deadline = time.monotonic() + timeout
    status = None
    while time.monotonic() < deadline:
        status = client.get("/api/simulation/status").json()
        if status["state"] in states:
            return status
        time.sleep(0.05)
    raise AssertionError(f"state not in {states}: {status}")


class ApiCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.client = TestClient(create_app(Settings(results_root=Path(self.tmp.name))))
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.tmp.cleanup()


class RealServerWebSocketTests(unittest.TestCase):
    def test_websocket_over_uvicorn(self) -> None:
        from websockets.sync.client import connect

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config = uvicorn.Config(create_app(Settings(results_root=Path(tmp.name))),
                                host="127.0.0.1", port=0, log_level="warning")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 15
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(server.started, "uvicorn did not start")
        port = server.servers[0].sockets[0].getsockname()[1]
        try:
            with connect(f"ws://127.0.0.1:{port}/ws/simulation", open_timeout=10) as ws:
                hello = json.loads(ws.recv(timeout=10))
                self.assertEqual((hello["type"], hello["schema_version"]), ("hello", "1"))
                self.assertEqual(hello["payload"]["status"]["state"], "idle")
                ws.send(json.dumps({"type": "ping"}))
                self.assertEqual(json.loads(ws.recv(timeout=10))["type"], "pong")
        finally:
            server.should_exit = True
            thread.join(timeout=15)


class SumoBinaryLookupTests(unittest.TestCase):
    def test_windows_layout_and_exe_names_are_found(self) -> None:
        from unittest import mock

        from simulation import run_simulation as rs

        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "sumo"
            (package / "bin").mkdir(parents=True)
            (package / "bin" / "sumo.exe").write_bytes(b"")
            env = {k: v for k, v in __import__("os").environ.items() if k != "SUMO_HOME"}
            with mock.patch.object(rs.platform, "system", return_value="Windows"), \
                    mock.patch.object(rs, "_eclipse_sumo_dir", return_value=package), \
                    mock.patch.dict("os.environ", env, clear=True):
                self.assertEqual(rs.sumo_executable_name("netconvert"), "netconvert.exe")
                self.assertEqual(Path(rs._sumo_binary(False)), package / "bin" / "sumo.exe")

    def test_current_platform_finds_the_installed_binary(self) -> None:
        from simulation.run_simulation import _sumo_binary

        self.assertTrue(Path(_sumo_binary(False)).is_file())


class ControllerParameterTests(ApiCase):
    def test_invalid_parameters_are_rejected_before_start(self) -> None:
        cases = [
            ("density_based", {"max_green_s": -5}, "non-negative"),
            ("density_based", {"min_green_s": 70}, "greater than min_green_s"),
            ("density_based", {"max_green_s": "nan"}, "finite"),
            ("density_based", {"decision_interval_s": 0}, "decision_interval_s"),
            ("density_based", {"unknown": 1}, "unknown parameters"),
            ("fixed_time", {"green_s": "30,abc"}, "could not convert"),
            ("fixed_time", {"green_s": "30,25,20"}, "1 or 2 values"),
            ("fixed_time", {"green_s": "0"}, ">= 5"),
        ]
        for controller, params, fragment in cases:
            with self.subTest(controller=controller, params=params):
                response = self.client.post("/api/simulation/start",
                                            json={**FAST, "controller_id": controller, "controller_params": params})
                self.assertEqual(response.status_code, 422)
                error = response.json()["error"]
                self.assertEqual(error["code"], "invalid_request")
                self.assertIn("invalid controller parameters", error["message"])
                self.assertIn(fragment, error["message"])
        self.assertEqual(self.client.get("/api/simulation/status").json()["state"], "idle")

    def test_valid_parameters_reach_the_running_controller(self) -> None:
        # The web form sends list parameters as "a,b" text and numbers as numbers.
        response = self.client.post("/api/simulation/start", json={
            **FAST, "controller_id": "fixed_time", "controller_params": {"green_s": "30,25"},
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["config"]["controller_params"]["green_s"], [30.0, 25.0])
        self.client.post("/api/simulation/reset")

        response = self.client.post("/api/simulation/start", json={
            **FAST, "controller_id": "density_based", "controller_params": {"max_green_s": 50},
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["config"]["controller_params"]["max_green_s"], 50.0)
        self.client.post("/api/simulation/reset")


class LearnedControllerIntegrationTests(ApiCase):
    def setUp(self) -> None:
        self.original = registry.CONTROLLERS["standard_dqn"]
        from tests import b11_stub_controller

        register_controller(b11_stub_controller.SPEC, replace=True)
        super().setUp()

    def tearDown(self) -> None:
        super().tearDown()
        register_controller(self.original, replace=True)

    def test_registered_controller_becomes_available_and_runs(self) -> None:
        # The explicit plugin remains usable on an installation without the release bundles.
        from unittest.mock import patch
        with patch("reinforcement_learning.agents.inference.MODELS_ROOT", Path(self.tmp.name) / "missing"):
            controllers = {c["controller_id"]: c for c in self.client.get("/api/controllers").json()["controllers"]}
        dqn = controllers["standard_dqn"]
        self.assertTrue(dqn["available"])
        self.assertIsNone(dqn["unavailable_reason"])
        # The default model_dir is what the web form prefills.
        self.assertEqual(dqn["parameters"]["model_dir"], "models/standard_dqn/stub")
        self.assertFalse(controllers["human_centric_dqn"]["available"])

        response = self.client.post("/api/simulation/start", json={**FAST, "controller_id": "standard_dqn"})
        self.assertEqual(response.status_code, 200, response.text)
        status = wait_for(self.client, {"completed"})
        self.assertEqual(status["config"]["controller_id"], "standard_dqn")
        report = self.client.get("/api/simulation/metrics").json()
        self.assertTrue(report["final"])
        self.assertGreater(report["report"]["demand"]["departed_vehicles"], 0)

    def test_missing_model_gives_uniform_409(self) -> None:
        def factory(config):
            raise ModelNotFoundError(f"model card not found: {config.model_dir}/model_card.json")

        register_controller(ControllerSpec("standard_dqn", "Standard DQN", "-", LearnedControllerConfig, factory),
                            replace=True)
        response = self.client.post("/api/simulation/start", json={
            **FAST, "controller_id": "standard_dqn", "controller_params": {"model_dir": "models/none"},
        })
        self.assertEqual(response.status_code, 409)
        error = response.json()["error"]
        self.assertEqual(error["code"], "controller_unavailable")
        self.assertIn("cannot load its model", error["message"])

    def test_experiment_runner_loads_the_plugin_in_child_processes(self) -> None:
        output = Path(self.tmp.name) / "results"
        command = [
            sys.executable, "-m", "experiments.run_experiments",
            "--controller-module", "tests.b11_stub_controller",
            "--scenarios", "balanced_traffic", "--controllers", "fixed_time", "standard_dqn",
            "--seeds", "42", "--duration", "30", "--output-root", str(output), "--group", "b11",
        ]
        run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        records = [json.loads(line) for line in (output / "b11" / "runs.jsonl").read_text().splitlines()]
        self.assertEqual({r["controller_id"]: r["status"] for r in records},
                         {"fixed_time": "success", "standard_dqn": "success"})
        summary = json.loads((output / "b11" / "summary.json").read_text())
        paired = [p for p in summary["paired"] if p["controller_id"] == "standard_dqn"]
        self.assertTrue(paired, "no paired comparison against fixed_time")
        self.assertTrue(all(p["n_pairs"] == 1 for p in paired))


if __name__ == "__main__":
    unittest.main()
