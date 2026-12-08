"""Static description of the controlled intersection."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class IntersectionLayout:
    """Maps SUMO edge ids to human-readable approach names.

    ``approaches`` names the direction vehicles come *from*: a vehicle on
    ``north_in`` approaches from the north.  ``exits`` lists the outgoing
    edges; reaching one of them means the vehicle has cleared the junction.
    """

    tls_id: str
    junction_id: str
    approaches: Mapping[str, tuple[str, ...]]
    exits: Mapping[str, tuple[str, ...]]

    def __post_init__(self) -> None:
        object.__setattr__(self, "approaches", MappingProxyType(dict(self.approaches)))
        object.__setattr__(self, "exits", MappingProxyType(dict(self.exits)))
        incoming = [edge for edges in self.approaches.values() for edge in edges]
        outgoing = [edge for edges in self.exits.values() for edge in edges]
        if len(set(incoming)) != len(incoming) or set(incoming) & set(outgoing):
            raise ValueError("each edge must belong to exactly one approach or exit")

    @property
    def approach_names(self) -> tuple[str, ...]:
        return tuple(self.approaches)

    def approach_of(self, edge_id: str) -> str | None:
        for name, edges in self.approaches.items():
            if edge_id in edges:
                return name
        return None

    def exit_of(self, edge_id: str) -> str | None:
        for name, edges in self.exits.items():
            if edge_id in edges:
                return name
        return None

    def is_internal(self, edge_id: str) -> bool:
        """SUMO names junction-internal edges ``:<junction>_<n>``."""

        return edge_id.startswith(f":{self.junction_id}_")


BASIC_INTERSECTION = IntersectionLayout(
    tls_id="center",
    junction_id="center",
    approaches={
        "north": ("north_in",),
        "south": ("south_in",),
        "east": ("east_in",),
        "west": ("west_in",),
    },
    exits={
        "north": ("north_out",),
        "south": ("south_out",),
        "east": ("east_out",),
        "west": ("west_out",),
    },
)
