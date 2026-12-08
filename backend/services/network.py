"""Intersection geometry read from the SUMO network file.

Coordinates are SUMO network coordinates in metres, exactly as vehicles
report them over TraCI: x grows to the east, y grows to the north (a screen
renderer must flip y).  Angles follow SUMO: 0 deg = north, clockwise.
The file is parsed with ElementTree (no sumolib import, which could pull in
NumPy) and cached.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from backend.schemas.network import (
    Bounds,
    EdgeGeometry,
    JunctionGeometry,
    LaneGeometry,
    NetworkGeometry,
    SignalHead,
    TrafficLightGeometry,
)
from simulation.adapters.layout import BASIC_INTERSECTION, IntersectionLayout
from simulation.scenarios.generator import NETWORK_FILE

SUMO_DEFAULT_LANE_WIDTH_M = 3.2


def _points(shape: str | None) -> list[tuple[float, float]]:
    if not shape:
        return []
    return [tuple(float(c) for c in point.split(",")[:2]) for point in shape.split()]  # type: ignore[misc]


def _heading(points: list[tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    (x0, y0), (x1, y1) = points[-2], points[-1]
    return round(math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360.0, 2)


def _lane(element: ElementTree.Element) -> LaneGeometry:
    shape = _points(element.get("shape"))
    return LaneGeometry(
        id=element.get("id", ""),
        index=int(element.get("index", "0")),
        width_m=float(element.get("width", SUMO_DEFAULT_LANE_WIDTH_M)),
        length_m=float(element.get("length", "0")),
        speed_mps=float(element.get("speed", "0")),
        shape=shape,
        heading_deg=_heading(shape),
    )


def _role(edge_id: str, layout: IntersectionLayout) -> tuple[str, str | None]:
    if (name := layout.approach_of(edge_id)) is not None:
        return "approach", name
    if (name := layout.exit_of(edge_id)) is not None:
        return "exit", name
    for suffix, role in (("_feeder_in", "feeder_in"), ("_feeder_out", "feeder_out")):
        if edge_id.endswith(suffix):
            return role, edge_id.removesuffix(suffix)
    return "other", None


def load_geometry(net_file: Path = NETWORK_FILE, layout: IntersectionLayout = BASIC_INTERSECTION) -> NetworkGeometry:
    root = ElementTree.parse(net_file).getroot()
    location = root.find("location")
    boundary = [float(v) for v in (location.get("convBoundary") if location is not None else "0,0,0,0").split(",")]
    offset = [float(v) for v in (location.get("netOffset") if location is not None else "0,0").split(",")]

    edges: list[EdgeGeometry] = []
    internal: list[LaneGeometry] = []
    lane_shapes: dict[str, list[tuple[float, float]]] = {}
    for edge in root.findall("edge"):
        lanes = [_lane(lane) for lane in edge.findall("lane")]
        lane_shapes.update({lane.id: lane.shape for lane in lanes})
        if edge.get("function") == "internal":
            internal.extend(lanes)
            continue
        role, direction = _role(edge.get("id", ""), layout)
        edges.append(EdgeGeometry(id=edge.get("id", ""), from_node=edge.get("from"), to_node=edge.get("to"),
                                  role=role, direction=direction, lanes=lanes))

    junctions = [
        JunctionGeometry(id=j.get("id", ""), type=j.get("type", ""), x=float(j.get("x", "0")),
                         y=float(j.get("y", "0")), shape=_points(j.get("shape")))
        for j in root.findall("junction") if j.get("type") != "internal"
    ]

    lights = []
    for logic in root.findall("tlLogic"):
        tls_id = logic.get("id", "")
        heads = []
        for conn in root.findall("connection"):
            if conn.get("tl") != tls_id:
                continue
            from_lane = f"{conn.get('from')}_{conn.get('fromLane')}"
            stop_line = (lane_shapes.get(from_lane) or [(0.0, 0.0)])[-1]
            heads.append(SignalHead(
                link_index=int(conn.get("linkIndex", "-1")), from_edge=conn.get("from", ""), from_lane=from_lane,
                to_edge=conn.get("to", ""), via_lane=conn.get("via"), turn=conn.get("dir", ""),
                approach=layout.approach_of(conn.get("from", "")), x=stop_line[0], y=stop_line[1],
            ))
        heads.sort(key=lambda h: h.link_index)
        if not any(light.id == tls_id for light in lights):
            lights.append(TrafficLightGeometry(id=tls_id, junction_id=layout.junction_id if tls_id == layout.tls_id
                                               else tls_id, link_count=len(heads), signals=heads))

    return NetworkGeometry(
        coordinate_system="SUMO network coordinates: x east, y north (flip y for screen drawing)",
        units="metres; speeds m/s; angles degrees",
        angle_convention="0 deg = north (+y), clockwise (SUMO convention, same as vehicle heading_deg)",
        bounds=Bounds(min_x=boundary[0], min_y=boundary[1], max_x=boundary[2], max_y=boundary[3]),
        net_offset=(offset[0], offset[1]),
        approaches={name: list(edges_) for name, edges_ in layout.approaches.items()},
        exits={name: list(edges_) for name, edges_ in layout.exits.items()},
        edges=edges,
        internal_lanes=internal,
        junctions=junctions,
        traffic_lights=lights,
    )


@lru_cache(maxsize=1)
def network_geometry() -> NetworkGeometry:
    return load_geometry()
