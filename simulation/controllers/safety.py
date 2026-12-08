"""Signal safety rules, independent of TraCI and of any control algorithm.

Conflicts come from the junction's ``foes``/``response`` matrices in the SUMO
network file, so the rules follow the real geometry instead of a hand-written
table.  Future controllers (classic or RL) never bypass these checks: they can
only *request* a green phase from :class:`SafeSignalController`, which applies
every state through :class:`SignalSafetyValidator`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from simulation.adapters.models import PhaseKind


GREEN_CHARS = frozenset("gG")
YELLOW_CHARS = frozenset("yY")
VALID_CHARS = frozenset("rRyYgGsuoO")
# Movements that may receive a permissive (lowercase "g") green while a
# conflicting stream has priority: left turns and turnarounds that yield.
PERMISSIVE_DIRECTIONS = frozenset({"l", "L", "t"})

# Lower bounds below which timings are rejected outright.
MIN_GREEN_FLOOR_S = 5.0
MIN_YELLOW_FLOOR_S = 3.0
MIN_ALL_RED_FLOOR_S = 1.0


class UnsafeSignalStateError(ValueError):
    """Raised when a signal state would give conflicting streams right of way."""


def classify_state(state: str) -> PhaseKind:
    if any(char in YELLOW_CHARS for char in state):
        return PhaseKind.YELLOW
    if any(char in GREEN_CHARS for char in state):
        return PhaseKind.GREEN
    return PhaseKind.ALL_RED


def yellow_state_for(state: str) -> str:
    """Every green link turns yellow; everything else stays red."""

    return "".join("y" if char in GREEN_CHARS else "r" for char in state)


def all_red_state(link_count: int) -> str:
    return "r" * link_count


@dataclass(frozen=True)
class SafetyTimings:
    min_green_s: float = 10.0
    yellow_s: float = 4.0
    all_red_s: float = 2.0

    def __post_init__(self) -> None:
        if self.min_green_s < MIN_GREEN_FLOOR_S:
            raise ValueError(f"min_green_s must be >= {MIN_GREEN_FLOOR_S}")
        if self.yellow_s < MIN_YELLOW_FLOOR_S:
            raise ValueError(f"yellow_s must be >= {MIN_YELLOW_FLOOR_S}")
        if self.all_red_s < MIN_ALL_RED_FLOOR_S:
            raise ValueError(f"all_red_s must be >= {MIN_ALL_RED_FLOOR_S}")


@dataclass(frozen=True)
class SignalPhase:
    index: int
    name: str
    state: str
    duration_s: float

    @property
    def kind(self) -> PhaseKind:
        return classify_state(self.state)


@dataclass(frozen=True)
class SignalLink:
    index: int
    from_edge: str
    to_edge: str
    from_lane: int
    direction: str


@dataclass(frozen=True)
class ConflictMatrix:
    """Pairwise conflicts between the signal links of one traffic light."""

    links: tuple[SignalLink, ...]
    foes: tuple[frozenset[int], ...]
    # yields_to[i] holds the links that link i must give way to.
    yields_to: tuple[frozenset[int], ...]

    @property
    def link_count(self) -> int:
        return len(self.links)

    @classmethod
    def from_net_file(cls, net_path: Path, tls_id: str, junction_id: str | None = None) -> ConflictMatrix:
        root = ElementTree.parse(net_path).getroot()
        links = sorted(
            (
                SignalLink(
                    index=int(conn.get("linkIndex", "-1")),
                    from_edge=conn.get("from", ""),
                    to_edge=conn.get("to", ""),
                    from_lane=int(conn.get("fromLane", "0")),
                    direction=conn.get("dir", ""),
                )
                for conn in root.findall("connection")
                if conn.get("tl") == tls_id
            ),
            key=lambda link: link.index,
        )
        if [link.index for link in links] != list(range(len(links))):
            raise ValueError(f"TLS {tls_id!r} has non-contiguous link indices")

        junction = root.find(f"junction[@id='{junction_id or tls_id}']")
        if junction is None:
            raise ValueError(f"junction {junction_id or tls_id!r} not found in {net_path}")
        requests = sorted(junction.findall("request"), key=lambda req: int(req.get("index", "0")))
        # For a TLS controlling a single junction netconvert assigns
        # linkIndex in junction request order; refuse anything else.
        if len(requests) != len(links):
            raise ValueError(
                f"TLS {tls_id!r} has {len(links)} links but junction has {len(requests)} requests"
            )

        def bits(mask: str) -> frozenset[int]:
            # SUMO writes the bit for link 0 as the rightmost character.
            return frozenset(i for i, char in enumerate(reversed(mask)) if char == "1")

        return cls(
            links=tuple(links),
            foes=tuple(bits(req.get("foes", "")) for req in requests),
            yields_to=tuple(bits(req.get("response", "")) for req in requests),
        )

    def is_permissive_pair(self, state: str, i: int, j: int) -> bool:
        """True when one link of a conflicting pair is a yielding permissive turn."""

        for k, other in ((i, j), (j, i)):
            if (
                state[k] == "g"
                and self.links[k].direction in PERMISSIVE_DIRECTIONS
                and other in self.yields_to[k]
            ):
                return True
        return False


class SignalSafetyValidator:
    """Rejects states that let conflicting streams move at the same time."""

    def __init__(self, conflicts: ConflictMatrix) -> None:
        self.conflicts = conflicts

    def violations(self, state: str) -> list[tuple[int, int]]:
        if len(state) != self.conflicts.link_count:
            raise UnsafeSignalStateError(
                f"state has {len(state)} links, expected {self.conflicts.link_count}"
            )
        if invalid := set(state) - VALID_CHARS:
            raise UnsafeSignalStateError(f"invalid signal characters: {sorted(invalid)}")

        active = {i for i, char in enumerate(state) if char in GREEN_CHARS | YELLOW_CHARS}
        found: list[tuple[int, int]] = []
        for i in sorted(active):
            for j in sorted(self.conflicts.foes[i] & active):
                # Two yellows are both clearing; only pairs with a green matter.
                if j <= i or (state[i] not in GREEN_CHARS and state[j] not in GREEN_CHARS):
                    continue
                if not self.conflicts.is_permissive_pair(state, i, j):
                    found.append((i, j))
        return found

    def validate(self, state: str) -> None:
        if found := self.violations(state):
            raise UnsafeSignalStateError(f"conflicting links active together in {state!r}: {found}")
