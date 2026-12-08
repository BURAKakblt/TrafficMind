from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree

from simulation.scenarios import (
    AmbulanceEvent,
    ApproachDemand,
    ScenarioNotFoundError,
    ScenarioValidationError,
    TurnRatios,
    build_settings,
    generate_vehicles,
    get_scenario,
    materialize,
    scenario_ids,
)
from simulation.scenarios.generator import TURN_TARGETS, render_routes


ROOT = Path(__file__).resolve().parents[1]
NETWORKS = ROOT / "simulation" / "networks"
DIR_NAMES = {"r": "right", "s": "straight", "l": "left"}


class RegistryTests(unittest.TestCase):
    def test_five_scenarios_registered(self) -> None:
        self.assertEqual(
            set(scenario_ids()),
            {"balanced_traffic", "unbalanced_traffic", "public_transport_heavy", "rush_hour", "ambulance_emergency"},
        )
        with self.assertRaises(ScenarioNotFoundError):
            get_scenario("missing")

    def test_public_transport_separates_vehicles_and_people(self) -> None:
        scenario = get_scenario("public_transport_heavy")
        ns = scenario.demand["north"]
        ew = scenario.demand["east"]
        self.assertGreater(ns.vehicles_per_hour, ew.vehicles_per_hour)
        people = lambda d: d.vehicles_per_hour * (d.car_share * 1 + d.bus_share * 40)
        self.assertGreater(people(ew), people(ns))


class ReproducibilityTests(unittest.TestCase):
    def render(self, scenario):
        return render_routes(scenario, generate_vehicles(scenario))

    def test_same_seed_same_demand_different_seed_differs(self) -> None:
        scenario = get_scenario("balanced_traffic").with_overrides(duration_s=300)
        self.assertEqual(self.render(scenario), self.render(scenario.with_overrides(seed=42)))
        self.assertNotEqual(self.render(scenario), self.render(scenario.with_overrides(seed=7)))

    def test_approach_streams_are_independent(self) -> None:
        base = get_scenario("balanced_traffic").with_overrides(duration_s=300)
        changed = base.with_overrides(arrival_rates={"north": 900})
        east = lambda s: [v for v in generate_vehicles(s) if v.approach == "east"]
        self.assertEqual(east(base), east(changed))
        self.assertNotEqual(base.fingerprint(), changed.fingerprint())

    def test_ambulance_is_configurable(self) -> None:
        scenario = get_scenario("ambulance_emergency").with_overrides(
            ambulances=(AmbulanceEvent("north", 42.0, "left"),)
        )
        ambulances = [v for v in generate_vehicles(scenario) if v.vehicle_type == "ambulance"]
        self.assertEqual([(v.approach, v.turn, v.depart_s) for v in ambulances], [("north", "left", 42.0)])


class ValidationTests(unittest.TestCase):
    def test_invalid_parameters_are_rejected(self) -> None:
        base = get_scenario("balanced_traffic")
        cases = [
            lambda: TurnRatios(0.5, 0.5, 0.5),
            lambda: ApproachDemand(-10),
            lambda: ApproachDemand(100, bus_share=1.5),
            lambda: AmbulanceEvent("up", 10),
            lambda: base.with_overrides(density=0),
            lambda: base.with_overrides(seed=-1),
            lambda: base.with_overrides(duration_s=0),
            lambda: base.with_overrides(arrival_rates={"northeast": 100}),
            lambda: base.with_overrides(duration_s=100, ambulances=(AmbulanceEvent("west", 150),)),
        ]
        for index, case in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(ScenarioValidationError):
                case()


class NetworkConsistencyTests(unittest.TestCase):
    def test_net_matches_sources_and_turn_targets(self) -> None:
        net = ElementTree.parse(NETWORKS / "basic_intersection.net.xml").getroot()
        edg = ElementTree.parse(NETWORKS / "basic_intersection.edg.xml").getroot()
        lanes = {e.get("id"): len(e.findall("lane")) for e in net.findall("edge") if e.get("function") != "internal"}
        self.assertEqual(lanes, {e.get("id"): int(e.get("numLanes")) for e in edg.findall("edge")})

        for conn in net.findall("connection[@tl='center']"):
            approach = conn.get("from").removesuffix("_in")
            exit_ = conn.get("to").removesuffix("_out")
            with self.subTest(conn=(approach, exit_)):
                self.assertEqual(TURN_TARGETS[approach][DIR_NAMES[conn.get("dir")]], exit_)

    def test_base_routes_are_named_by_real_turns(self) -> None:
        routes = ElementTree.parse(ROOT / "simulation" / "routes" / "basic_intersection.rou.xml").getroot()
        for route in routes.findall("route"):
            approach, turn = route.get("id").split("-")
            self.assertEqual(route.get("edges").split()[1], f"{TURN_TARGETS[approach][turn]}_out")

    def test_net_is_reproducible_from_sources(self) -> None:
        from simulation.build_network import is_up_to_date

        self.assertTrue(is_up_to_date())


class ScenarioSimulationTests(unittest.TestCase):
    def test_ambulance_scenario_runs_through_sumo_simulation(self) -> None:
        from simulation.adapters import SumoSimulation

        scenario = get_scenario("ambulance_emergency").with_overrides(
            duration_s=60, ambulances=(AmbulanceEvent("south", 5.0),)
        )
        with tempfile.TemporaryDirectory() as tmp:
            files = materialize(scenario, Path(tmp))
            self.assertEqual(files.vehicles_by_type["ambulance"], 1)
            with SumoSimulation(build_settings(scenario, Path(tmp))) as sim:
                sim.start()
                snapshot = sim.step(8)
                self.assertTrue(snapshot.intersection.ambulance_present)
                self.assertEqual(snapshot.intersection.ambulance_approaches, ["south"])
                self.assertEqual(snapshot.seed, scenario.seed)


if __name__ == "__main__":
    unittest.main()
