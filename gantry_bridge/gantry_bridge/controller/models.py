"""Data containers used by the TP gantry controller."""

from dataclasses import dataclass, field


@dataclass
class GantryUnit:
    """Holds the axes and ROS2 handles for one gantry unit."""

    gantry_id: int
    name: str
    axes: list = field(default_factory=list)

    _state_pub: object = field(default=None, repr=False)
    _error_pub: object = field(default=None, repr=False)
    _subs_target: list = field(default_factory=list, repr=False)
    _subs_relative: list = field(default_factory=list, repr=False)
    _sub_unlock: object = field(default=None, repr=False)
    _sub_dout: object = field(default=None, repr=False)
