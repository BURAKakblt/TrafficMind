"""Read vehicle and intersection state from a live TraCI connection."""

from __future__ import annotations

import math
from typing import Any, Iterable, Mapping

from simulation.adapters.layout import IntersectionLayout
from simulation.adapters.models import (
    AmbulanceStage,
    AmbulanceState,
    ApproachState,
    IntersectionState,
    SignalState,
    ThroughputState,
    VehicleState,
)
from simulation.config import PassengerAssumptions
# Shared halting threshold; re-exported here for existing imports.
from simulation.metrics.definitions import HALTING_SPEED_MPS


EMERGENCY_CLASS = "emergency"


class VehicleReader:
    """Converts TraCI vehicle data into :class:`VehicleState` objects."""

    def __init__(self, conn: Any, layout: IntersectionLayout, passengers: PassengerAssumptions) -> None:
        self.conn = conn
        self.layout = layout
        self.passengers = passengers
        self._type_passengers: dict[str, int] = {}
        self._subscribed: set[str] = set()
        self._states: list[VehicleState] = []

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

    def refresh(self) -> None:
        """Fetch all vehicle variables in one round trip; call once per step.

        Each vehicle is subscribed once when first seen, so a step costs two
        TraCI calls instead of roughly ten per vehicle.
        """

        from traci import constants as tc

        vehicle = self.conn.vehicle
        ids = vehicle.getIDList()
        variables = (
            tc.VAR_TYPE, tc.VAR_VEHICLECLASS, tc.VAR_POSITION, tc.VAR_ANGLE, tc.VAR_SPEED,
            tc.VAR_WAITING_TIME, tc.VAR_ROAD_ID, tc.VAR_LANE_ID, tc.VAR_LANEPOSITION,
            tc.VAR_DEPART_DELAY, tc.VAR_CO2EMISSION,
        )
        for vehicle_id in ids:
            if vehicle_id not in self._subscribed:
                vehicle.subscribe(vehicle_id, variables)
        self._subscribed = set(ids)
        results = vehicle.getAllSubscriptionResults()
        self._states = [self._state(vehicle_id, results[vehicle_id], tc) for vehicle_id in ids]

    def _state(self, vehicle_id: str, values: dict[int, Any], tc: Any) -> VehicleState:
        vehicle_type = values[tc.VAR_TYPE]
        x, y = values[tc.VAR_POSITION]
        road_id = values[tc.VAR_ROAD_ID]
        return VehicleState(
            vehicle_id=vehicle_id,
            vehicle_type=vehicle_type,
            vehicle_class=values[tc.VAR_VEHICLECLASS],
            passengers=self.passengers_for(vehicle_type),
            x=round(x, 2),
            y=round(y, 2),
            heading_deg=round(values[tc.VAR_ANGLE], 2),
            speed_mps=round(values[tc.VAR_SPEED], 3),
            waiting_time_s=round(values[tc.VAR_WAITING_TIME], 3),
            road_id=road_id,
            lane_id=values[tc.VAR_LANE_ID],
            approach=self.layout.approach_of(road_id),
            lane_position_m=round(values[tc.VAR_LANEPOSITION], 2),
            depart_delay_s=values.get(tc.VAR_DEPART_DELAY),
            co2_mg_s=values.get(tc.VAR_CO2EMISSION),
        )

    def read_all(self) -> list[VehicleState]:
        """Vehicle states as of the last :meth:`refresh`."""

        return list(self._states)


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
        self._junction_xy: tuple[float, float] | None = None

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
        layout = self.layout
        distance = None
        if vehicle.approach is not None:
            distance = round(self._distance_to_stop_line(vehicle, include_length=False), 2)
            stage = AmbulanceStage.APPROACHING
        elif layout.is_internal(vehicle.road_id):
            stage = AmbulanceStage.IN_JUNCTION
        elif layout.exit_of(vehicle.road_id) is not None:
            stage = AmbulanceStage.EXITING
        else:
            stage = AmbulanceStage.ELSEWHERE

        # Ambulances are rare, so the extra route lookup is cheap.
        exit_approach = next(
            (name for edge in self.conn.vehicle.getRoute(vehicle.vehicle_id)
             if (name := layout.exit_of(edge)) is not None),
            None,
        )
        if self._junction_xy is None:
            self._junction_xy = self.conn.junction.getPosition(layout.junction_id)
        jx, jy = self._junction_xy
        return AmbulanceState(
            vehicle_id=vehicle.vehicle_id,
            approach=vehicle.approach,
            road_id=vehicle.road_id,
            distance_to_stop_line_m=distance,
            speed_mps=vehicle.speed_mps,
            waiting_time_s=vehicle.waiting_time_s,
            stage=stage,
            exit_approach=exit_approach,
            distance_to_junction_m=round(math.hypot(vehicle.x - jx, vehicle.y - jy), 2),
            lane_position_m=vehicle.lane_position_m,
        )

    def _distance_to_stop_line(self, vehicle: VehicleState, include_length: bool) -> float:
        """Distance from the stop line to the vehicle front (or its rear)."""

        lane_id = vehicle.lane_id
        if lane_id not in self._lane_length:
            self._lane_length[lane_id] = self.conn.lane.getLength(lane_id)
        distance = self._lane_length[lane_id] - vehicle.lane_position_m
        if include_length:
            if vehicle.vehicle_type not in self._type_length:
                self._type_length[vehicle.vehicle_type] = self.conn.vehicletype.getLength(vehicle.vehicle_type)
            distance += self._type_length[vehicle.vehicle_type]
        return max(distance, 0.0)
