from dataclasses import dataclass


@dataclass(frozen=True)
class GantryAxisConfig:
    gantry_key: str
    display_name: str
    badge: str
    accent_hex: str
    axis_names: tuple[str, ...]


GANTRY_REGISTRY: dict[str, GantryAxisConfig] = {
    "LeftFront": GantryAxisConfig(
        gantry_key="LeftFront",
        display_name="Left Gantry Front Axis",
        badge="LF",
        accent_hex="#00BFFF",
        axis_names=("LF_X", "LF_Y", "LF_Z"),
    ),
    "LeftRear": GantryAxisConfig(
        gantry_key="LeftRear",
        display_name="Left Gantry Rear Axis",
        badge="LR",
        accent_hex="#66BB6A",
        axis_names=("LR_X", "LR_Y", "LR_Z"),
    ),
    "RightFront": GantryAxisConfig(
        gantry_key="RightFront",
        display_name="Right Gantry Front Axis",
        badge="RF",
        accent_hex="#FFA726",
        axis_names=("RF_X", "RF_Y", "RF_Z"),
    ),
    "RightRear": GantryAxisConfig(
        gantry_key="RightRear",
        display_name="Right Gantry Rear Axis",
        badge="RR",
        accent_hex="#EF5350",
        axis_names=("RR_X", "RR_Y", "RR_Z"),
    ),
}
