"""Central registry of the built-in traffic scenarios.

Every number below is a simulation assumption chosen to create a distinct
traffic pattern; none of them is a measured city value.
"""

from __future__ import annotations

from typing import Iterable

from simulation.scenarios.definitions import (
    APPROACHES,
    AmbulanceEvent,
    ApproachDemand,
    ScenarioDefinition,
    TurnRatios,
)


class ScenarioNotFoundError(KeyError):
    pass


class ScenarioRegistry:
    def __init__(self, scenarios: Iterable[ScenarioDefinition] = ()) -> None:
        self._scenarios: dict[str, ScenarioDefinition] = {}
        for scenario in scenarios:
            self.register(scenario)

    def register(self, scenario: ScenarioDefinition) -> None:
        if scenario.scenario_id in self._scenarios:
            raise ValueError(f"scenario {scenario.scenario_id!r} is already registered")
        self._scenarios[scenario.scenario_id] = scenario

    def get(self, scenario_id: str) -> ScenarioDefinition:
        try:
            return self._scenarios[scenario_id]
        except KeyError:
            raise ScenarioNotFoundError(
                f"unknown scenario {scenario_id!r}; available: {', '.join(self.ids())}"
            ) from None

    def ids(self) -> tuple[str, ...]:
        return tuple(self._scenarios)

    def all(self) -> tuple[ScenarioDefinition, ...]:
        return tuple(self._scenarios.values())


def _uniform(vehicles_per_hour: float, bus_share: float, turns: TurnRatios | None = None) -> dict[str, ApproachDemand]:
    return {
        name: ApproachDemand(vehicles_per_hour, bus_share, turns or TurnRatios())
        for name in APPROACHES
    }


BALANCED_TRAFFIC = ScenarioDefinition(
    scenario_id="balanced_traffic",
    title="Dengeli trafik",
    description="Dört yönde eşit, orta yoğunlukta talep; %5 otobüs.",
    demand=_uniform(450, 0.05),
)

UNBALANCED_TRAFFIC = ScenarioDefinition(
    scenario_id="unbalanced_traffic",
    title="Dengesiz trafik",
    description="Kuzey yönünde yüksek talep, güneyde orta, doğu ve batıda düşük talep.",
    demand={
        "north": ApproachDemand(950, 0.05),
        "south": ApproachDemand(400, 0.05),
        "east": ApproachDemand(200, 0.05),
        "west": ApproachDemand(200, 0.05),
    },
)

PUBLIC_TRANSPORT_HEAVY = ScenarioDefinition(
    scenario_id="public_transport_heavy",
    title="Toplu taşıma yoğun",
    description=(
        "Doğu-batı aksı az araçlı ama otobüs ağırlıklı (%40), kuzey-güney aksı daha çok araçlı "
        "ama otomobil ağırlıklı; araç sayısı ile insan sayısı ayrışır."
    ),
    demand={
        "north": ApproachDemand(500, 0.04),
        "south": ApproachDemand(500, 0.04),
        "east": ApproachDemand(240, 0.40, TurnRatios(0.15, 0.75, 0.10)),
        "west": ApproachDemand(240, 0.40, TurnRatios(0.15, 0.75, 0.10)),
    },
)

RUSH_HOUR = ScenarioDefinition(
    scenario_id="rush_hour",
    title="Yoğun saat",
    description="Dört yönde yüksek talep; sabit zamanlı sinyalde uzun kuyruklar ve beklemeler oluşur.",
    demand=_uniform(850, 0.08),
    duration_s=900.0,
)

AMBULANCE_EMERGENCY = ScenarioDefinition(
    scenario_id="ambulance_emergency",
    title="Ambulans acil durumu",
    description=(
        "Orta-yoğun trafik içinde belirli bir anda tek ambulans girişi. Giriş yönü, zamanı ve "
        "dönüşü yapılandırılabilir; öncelik algoritması B06'da eklenecektir."
    ),
    demand=_uniform(600, 0.05),
    ambulances=(AmbulanceEvent(approach="west", time_s=180.0, turn="straight"),),
)

DEFAULT_REGISTRY = ScenarioRegistry(
    [BALANCED_TRAFFIC, UNBALANCED_TRAFFIC, PUBLIC_TRANSPORT_HEAVY, RUSH_HOUR, AMBULANCE_EMERGENCY]
)


def get_scenario(scenario_id: str) -> ScenarioDefinition:
    return DEFAULT_REGISTRY.get(scenario_id)


def scenario_ids() -> tuple[str, ...]:
    return DEFAULT_REGISTRY.ids()
