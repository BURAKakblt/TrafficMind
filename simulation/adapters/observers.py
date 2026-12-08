"""Read vehicle and intersection state from a live TraCI connection."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from simulation.adapters.layout import IntersectionLayout
from simulation.adapters.models import (
    AmbulanceState,
    ApproachState,
    IntersectionState,
    SignalState,
    ThroughputState,
    VehicleState,
)
from simulation.config import PassengerAssumptions


# SUMO's own halting threshold (m/s), also used by the B02 runner.
HALTING_SPEED_MPS = 0.1
EMERGENCY_CLASS = "emergency"


class VehicleReader:
    """Converts TraCI vehicle data into :class:`VehicleState` objects."""

    def __init__(self, conn: Any, layout: IntersectionLayout, passengers: PassengerAssumptions) -> None:
        self.conn = conn
        self.layout = layout
        self.passengers = passengers
        self._type_passengers: dict[str, int] = {}

    def passengers_for(self, vehicle_type: str) -> int:
        if vehicle_type not in self._type_passengers:
            try:
                count = self.passengers.for_vehicle_type(vehicle_type)
            except KeyError:
                # Unknown vType: fall back to its route-file parameter.
                raw = self.conn.vehicletype.getParameter(vehicle_type, "defaultPassengers")
                count = int(raw) if raw else 1
            self._type_passengers[vehicle_type] = count
        return self._type_passengers[vehicle_type]

    def read(self, vehicle_id: str) -> VehicleState:
        vehicle = self.conn.vehicle
        vehicle_type = vehicle.getTypeID(vehicle_id)
        x, y = vehicle.getPosition(vehicle_id)
        road_id = vehicle.getRoadID(vehicle_id)
        return VehicleState(
            vehicle_id=vehicle_id,
            vehicle_type=vehicle_type,
            vehicle_class=vehicle.getVehicleClass(vehicle_id),
            passengers=self.passengers_for(vehicle_type),
            x=round(x, 2),
            y=round(y, 2),
            heading_deg=round(vehicle.getAngle(vehicle_id), 2),
            speed_mps=round(vehicle.getSpeed(vehicle_id), 3),
            waiting_time_s=round(vehicle.getWaitingTime(vehicle_id), 3),
            road_id=road_id,
            lane_id=vehicle.getLaneID(vehicle_id),
            approach=self.layout.approach_of(road_id),
        )

    def read_all(self) -> list[VehicleState]:
        return [self.read(vehicle_id) for vehicle_id in self.conn.vehicle.getIDList()]


class ThroughputTracker:
    """Counts vehicles and people that crossed the junction.

    A vehicle is counted once, when it is first seen on an exit edge after
    having been seen on one of the approaches.  Pure Python, no TraCI.
    """

    def __init__(self, layout: IntersectionLayout) -> None:
        self.layout = layout
        self.reset()

    def reset(self) -> None:
        self._origin: dict[str, str] = {}
        self._vehicles = dict.fromkeys(self.layout.approach_names, 0)
        self._people = dict.fromkeys(self.layout.approach_names, 0)
        self._last_vehicles = 0
        self._last_people = 0

    def update(self, roads: Mapping[str, str], passengers: Mapping[str, int]) -> None:
        """``roads`` maps every active vehicle id to its current road id."""

        self._last_vehicles = self._last_people = 0
        for vehicle_id, road_id in roads.items():
            approach = self.layout.approach_of(road_id)
            if approach is not None:
                self._origin[vehicle_id] = approach
            elif self.layout.exit_of(road_id) is not None and vehicle_id in self._origin:
                origin = self._origin.pop(vehicle_id)
                people = passengers[vehicle_id]
                self._vehicles[origin] += 1
                self._people[origin] += people
                self._last_vehicles += 1
                self._last_people += people
        # Drop vehicles that left the simulation without being counted.
        for vehicle_id in self._origin.keys() - roads.keys():
            del self._origin[vehicle_id]

    def state(self) -> ThroughputState:
        return ThroughputState(
            vehicles_total=sum(self._vehicles.values()),
            passengers_total=sum(self._people.values()),
            vehicles_last_step=self._last_vehicles,
            passengers_last_step=self._last_people,
            vehicles_by_approach=dict(self._vehicles),
            passengers_by_approach=dict(self._people),
        )


class IntersectionObserver:
    """Aggregates per-approach demand, queues and emergency vehicles."""

    def __init__(self, conn: Any, layout: IntersectionLayout) -> None:
        self.conn = conn
        self.layout = layout
        self._lane_length: dict[str, float] = {}
        self._type_length: dict[str, float] = {}

    def observe(
        self,
        vehicles: Iterable[VehicleState],
        signal: SignalState,
        throughput: ThroughputState,
    ) -> IntersectionState:
        by_approach: dict[str, list[VehicleState]] = {name: [] for name in self.layout.approach_names}
        ambulances: list[AmbulanceState] = []
        for vehicle in vehicles:
            if vehicle.approach is not None:
                by_approach[vehicle.approach].append(vehicle)
            if vehicle.vehicle_class == EMERGENCY_CLASS:
                ambulances.append(self._ambulance(vehicle))

        approaches = {name: self._approach(name, group) for name, group in by_approach.items()}
        approaching = sorted({a.approach for a in ambulances if a.approach is not None})
        return IntersectionState(
            tls_id=self.layout.tls_id,
            approaches=approaches,
            max_waiting_time_s=max((a.max_waiting_time_s for a in approaches.values()), default=0.0),
            signal=signal,
            ambulance_present=bool(ambulances),
            ambulance_approaches=approaching,
            ambulances=ambulances,
            throughput=throughput,
        )

    def _approach(self, name: str, vehicles: list[VehicleState]) -> ApproachState:
        halting = [v for v in vehicles if v.speed_mps < HALTING_SPEED_MPS]
        queue_length = max((self._distance_to_stop_line(v, include_length=True) for v in halting), default=0.0)
        return ApproachState(
            approach=name,
            vehicle_count=len(vehicles),
            passenger_count=sum(v.passengers for v in vehicles),
            queue_vehicles=len(halting),
            queue_length_m=round(queue_length, 2),
            max_waiting_time_s=max((v.waiting_time_s for v in vehicles), default=0.0),
            waiting_person_seconds=round(sum(v.waiting_time_s * v.passengers for v in vehicles), 3),
        )

    def _ambulance(self, vehicle: VehicleState) -> AmbulanceState:
        distance = None
        if vehicle.approach is not None:
            distance = round(self._distance_to_stop_line(vehicle, include_length=False), 2)
        return AmbulanceState(
            vehicle_id=vehicle.vehicle_id,
            approach=vehicle.approach,
            road_id=vehicle.road_id,
            distance_to_stop_line_m=distance,
            speed_mps=vehicle.speed_mps,
            waiting_time_s=vehicle.waiting_time_s,
        )

    def _distance_to_stop_line(self, vehicle: VehicleState, include_length: bool) -> float:
        """Distance from the stop line to the vehicle front (or its rear)."""

        lane_id = vehicle.lane_id
        if lane_id not in self._lane_length:
            self._lane_length[lane_id] = self.conn.lane.getLength(lane_id)
        distance = self._lane_length[lane_id] - self.conn.vehicle.getLanePosition(vehicle.vehicle_id)
        if include_length:
            if vehicle.vehicle_type not in self._type_length:
                self._type_length[vehicle.vehicle_type] = self.conn.vehicletype.getLength(vehicle.vehicle_type)
            distance += self._type_length[vehicle.vehicle_type]
        return max(distance, 0.0)
