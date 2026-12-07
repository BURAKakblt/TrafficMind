"""Simulation assumptions shared by the SUMO runner and future metrics code."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PassengerAssumptions:
    """Default number of people represented by each vehicle type."""

    car: int = 1
    bus: int = 40
    ambulance: int = 2

    def __post_init__(self) -> None:
        values = {"car": self.car, "bus": self.bus, "ambulance": self.ambulance}
        invalid = {name: value for name, value in values.items() if value < 1}
        if invalid:
            raise ValueError(f"Passenger counts must be positive: {invalid}")

    def for_vehicle_type(self, vehicle_type: str) -> int:
        """Return the configured passenger count for a SUMO vType id."""

        try:
            return {
                "car": self.car,
                "bus": self.bus,
                "ambulance": self.ambulance,
            }[vehicle_type]
        except KeyError as exc:
            raise KeyError(f"Unsupported vehicle type: {vehicle_type}") from exc

    def as_dict(self) -> dict[str, int]:
        return {"car": self.car, "bus": self.bus, "ambulance": self.ambulance}
