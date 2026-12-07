"""B01 ortam ve paket yapısı doğrulamaları.

Bu testler yalnızca standart kütüphane ``unittest`` ile çalışır. Böylece test
çalıştırıcısının kendisi de SUMO ortamından bağımsız biçimde doğrulanabilir.
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from importlib.metadata import version
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_DEPENDENCIES = {
    "eclipse-sumo": "1.29.0",
    "traci": "1.29.0",
    "sumolib": "1.29.0",
    "fastapi": "0.165.2",
    "uvicorn": "0.56.0",
    "numpy": "2.5.5",
    "pandas": "3.1.2",
    "pytest": "9.2.0",
}


def sumo_binary(name: str) -> Path:
    """Resolve binaries without importing the cloud-backed SUMO Python shim."""
    from simulation.run_simulation import _sumo_binary

    if name == "sumo":
        return Path(_sumo_binary(gui=False))
    if name == "sumo-gui":
        return Path(_sumo_binary(gui=True))
    return Path(_sumo_binary(gui=False)).with_name(name)


class EnvironmentTests(unittest.TestCase):
    def test_expected_python_version(self) -> None:
        self.assertEqual(sys.version_info[:2], (3, 12))

    def test_pinned_dependencies_are_installed(self) -> None:
        for distribution, expected in EXPECTED_DEPENDENCIES.items():
            with self.subTest(distribution=distribution):
                self.assertEqual(version(distribution), expected)

    def test_sumo_cli_reports_installed_version(self) -> None:
        result = subprocess.run(
            [sumo_binary("sumo"), "--version"],
            capture_output=True,
            check=True,
            text=True,
            timeout=10,
        )
        self.assertIn("Eclipse SUMO sumo 1.29.0", result.stdout)

    def test_graphical_sumo_tools_when_xquartz_is_available(self) -> None:
        xquartz = Path("/Applications/Utilities/XQuartz.app")
        if sys.platform == "darwin" and not xquartz.exists():
            self.skipTest("macOS GUI doğrulaması için XQuartz kurulumu gerekli")

        for tool in ("sumo-gui", "netedit"):
            with self.subTest(tool=tool):
                binary = sumo_binary(tool)
                self.assertTrue(binary.is_file())
                self.assertTrue(os.access(binary, os.X_OK))
                result = subprocess.run(
                    [binary, "--version"],
                    capture_output=True,
                    check=True,
                    text=True,
                    timeout=10,
                )
                self.assertIn("Eclipse SUMO", result.stdout)

    def test_b01_package_boundaries_are_importable(self) -> None:
        import backend.main
        import reinforcement_learning
        import simulation

        self.assertEqual(backend.main.app.title, "TrafficMind API")
        self.assertTrue(simulation.__doc__)
        self.assertTrue(reinforcement_learning.__doc__)

    def test_required_empty_directories_have_git_placeholders(self) -> None:
        paths = (
            "simulation/networks/.gitkeep",
            "simulation/routes/.gitkeep",
            "simulation/scenarios/.gitkeep",
            "frontend/.gitkeep",
            "models/.gitkeep",
            "experiments/.gitkeep",
        )
        for relative_path in paths:
            with self.subTest(relative_path=relative_path):
                self.assertTrue((PROJECT_ROOT / relative_path).is_file())
