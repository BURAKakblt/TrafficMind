"""Intersection geometry from the SUMO network (see docs/backend.md)."""

from __future__ import annotations

from pydantic import BaseModel, Field

Point = tuple[float, float]


class LaneGeometry(BaseModel):
    id: str
    index: int
    width_m: float
    length_m: float
    speed_mps: float
    shape: list[Point]
    heading_deg: float = Field(description="direction of travel at the lane end, 0 = north, clockwise")


class EdgeGeometry(BaseModel):
    id: str
    from_node: str | None
    to_node: str | None
    role: str = Field(description="approach | exit | feeder_in | feeder_out | internal | other")
    direction: str | None = Field(description="approach/exit name, e.g. north")
    lanes: list[LaneGeometry]


class JunctionGeometry(BaseModel):
    id: str
    type: str
    x: float
    y: float
    shape: list[Point]


class SignalHead(BaseModel):
    link_index: int
    from_edge: str
    from_lane: str
    to_edge: str
    via_lane: str | None
    turn: str = Field(description="SUMO dir: r right, s straight, l left, t turnaround")
    approach: str | None
    x: float = Field(description="stop line position (end of the incoming lane)")
    y: float


class TrafficLightGeometry(BaseModel):
    id: str
    junction_id: str
    link_count: int
    signals: list[SignalHead]


class Bounds(BaseModel):
    min_x: float
    min_y: float
    max_x: float
    max_y: float


class NetworkGeometry(BaseModel):
    coordinate_system: str
    units: str
    angle_convention: str
    bounds: Bounds
    net_offset: Point
    approaches: dict[str, list[str]]
    exits: dict[str, list[str]]
    edges: list[EdgeGeometry]
    internal_lanes: list[LaneGeometry]
    junctions: list[JunctionGeometry]
    traffic_lights: list[TrafficLightGeometry]
