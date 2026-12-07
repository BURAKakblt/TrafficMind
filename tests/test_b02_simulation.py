from pathlib import Path
import unittest
from xml.etree import ElementTree

from simulation.config import PassengerAssumptions


ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / "simulation" / "scenarios"


class B02SimulationTests(unittest.TestCase):
    def test_b02_scenario_files_exist(self) -> None:
        expected = (
            ROOT / "simulation" / "networks" / "basic_intersection.nod.xml",
            ROOT / "simulation" / "networks" / "basic_intersection.edg.xml",
            ROOT / "simulation" / "networks" / "basic_intersection.con.xml",
            SCENARIO / "basic_intersection.tll.xml",
            SCENARIO / "basic_intersection.sumocfg",
            ROOT / "simulation" / "networks" / "basic_intersection.net.xml",
            ROOT / "simulation" / "routes" / "basic_intersection.rou.xml",
        )
        for path in expected:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())


    def test_signal_program_has_safe_phases(self) -> None:
        root = ElementTree.parse(SCENARIO / "basic_intersection.tll.xml").getroot()
        phases = root.find("tlLogic")
        self.assertIsNotNone(phases)
        phase_list = phases.findall("phase")
        self.assertEqual(
            [phase.get("name") for phase in phase_list],
            [
                "north-south-green",
                "north-south-yellow",
                "all-red-1",
                "east-west-green",
                "east-west-yellow",
                "all-red-2",
            ],
        )
        self.assertTrue(all(len(phase.get("state", "")) == 12 for phase in phase_list))
        self.assertTrue(all(phase.get("duration") for phase in phase_list))
        self.assertEqual(phase_list[2].get("state"), "r" * 12)
        self.assertEqual(phase_list[5].get("state"), "r" * 12)
        self.assertTrue(any(signal in phase_list[0].get("state", "") for signal in "gG"))

    def test_routes_reference_network_edges(self) -> None:
        network = ElementTree.parse(ROOT / "simulation" / "networks" / "basic_intersection.net.xml").getroot()
        network_edges = {
            edge.get("id")
            for edge in network.findall("edge")
            if edge.get("function") != "internal"
        }
        routes = ElementTree.parse(ROOT / "simulation" / "routes" / "basic_intersection.rou.xml").getroot()
        for route in routes.findall("route"):
            with self.subTest(route=route.get("id")):
                self.assertTrue(set(route.get("edges", "").split()) <= network_edges)

    def test_vehicle_types_and_flow_order(self) -> None:
        routes = ElementTree.parse(ROOT / "simulation" / "routes" / "basic_intersection.rou.xml").getroot()
        expected = {"car": "1", "bus": "40", "ambulance": "2"}
        for vehicle_type in routes.findall("vType"):
            key = vehicle_type.get("id")
            self.assertEqual(vehicle_type.find("param").get("value"), expected[key])
        begins = [float(flow.get("begin")) for flow in routes.findall("flow")]
        self.assertEqual(begins, sorted(begins))


    def test_default_passenger_assumptions_are_changeable(self) -> None:
        defaults = PassengerAssumptions()
        self.assertEqual(defaults.as_dict(), {"car": 1, "bus": 40, "ambulance": 2})
        custom = PassengerAssumptions(car=2, bus=20, ambulance=3)
        self.assertEqual(custom.for_vehicle_type("bus"), 20)
