"""ROS interface wiring for the TP gantry controller."""

from __future__ import annotations

from sensor_msgs.msg import JointState
from std_msgs.msg import Bool, Empty, Float64, Int32MultiArray, String
from std_srvs.srv import Trigger

from gantry_bridge.controller.settings import AXIS_LABELS


class RosInterfaceBuilder:
    """Creates the ROS services, subscriptions, and publishers for the node."""

    def __init__(self, node, services, motion, io_safety):
        self._node = node
        self._services = services
        self._motion = motion
        self._io_safety = io_safety

    def create_gantry_interface(self, unit):
        """Create all services, subscribers, and publishers for one gantry."""

        ns = f"/{unit.name}"
        cbg = self._node._service_cb_group
        gantry_id = unit.gantry_id

        for svc_name, handler in [
            ("enable", lambda req, res, u=unit: self._services.svc_enable_unit(req, res, u)),
            ("disable", lambda req, res, u=unit: self._services.svc_disable_unit(req, res, u)),
            ("stop", lambda req, res, u=unit: self._services.svc_stop_unit(req, res, u)),
            (
                "clear_fault",
                lambda req, res, u=unit: self._services.svc_clear_fault_unit(req, res, u),
            ),
            ("home", lambda req, res, g=gantry_id: self._node._sequencer.svc_home(req, res, g)),
            (
                "run_sequence",
                lambda req, res, g=gantry_id: self._node._sequencer.svc_run_sequence(req, res, g),
            ),
            (
                "run_full_sequence",
                lambda req, res, g=gantry_id: self._node._sequencer.svc_run_full_sequence(req, res, g),
            ),
            # Z-axis holding brake (SM3L-105YXBUK) explicit control
            (
                "axisZ/brake_release",
                lambda req, res, u=unit: self._services.svc_brake_release_axis(req, res, u),
            ),
            (
                "axisZ/brake_apply",
                lambda req, res, u=unit: self._services.svc_brake_apply_axis(req, res, u),
            ),
            (
                "axisZ/brake_status",
                lambda req, res, u=unit: self._services.svc_brake_status_axis(req, res, u),
            ),
        ]:
            self._node.create_service(Trigger, f"{ns}/{svc_name}", handler, callback_group=cbg)

        for axis_idx, label in enumerate(AXIS_LABELS):
            for svc_name, handler in [
                (
                    "enable",
                    lambda req, res, u=unit, idx=axis_idx: self._services.svc_enable_axis(
                        req, res, u, idx
                    ),
                ),
                (
                    "disable",
                    lambda req, res, u=unit, idx=axis_idx: self._services.svc_disable_axis(
                        req, res, u, idx
                    ),
                ),
                (
                    "stop",
                    lambda req, res, u=unit, idx=axis_idx: self._services.svc_stop_axis(
                        req, res, u, idx
                    ),
                ),
                (
                    "clear_fault",
                    lambda req, res, u=unit, idx=axis_idx: self._services.svc_clear_fault_axis(
                        req, res, u, idx
                    ),
                ),
                (
                    "home",
                    lambda req, res, g=gantry_id, idx=axis_idx: self._node._sequencer.svc_home_axis(
                        req, res, g, idx
                    ),
                ),
            ]:
                self._node.create_service(
                    Trigger,
                    f"{ns}/axis{label}/{svc_name}",
                    handler,
                    callback_group=cbg,
                )

        unit._subs_target = []
        for axis_idx, label in enumerate(AXIS_LABELS):
            sub = self._node.create_subscription(
                Float64,
                f"{ns}/axis{label}/target_position",
                lambda msg, u=unit, idx=axis_idx: self._motion.on_target_position(msg, u, idx),
                10,
            )
            unit._subs_target.append(sub)

        unit._subs_relative = []
        for axis_idx, label in enumerate(AXIS_LABELS):
            sub = self._node.create_subscription(
                Float64,
                f"{ns}/axis{label}/relative_move",
                lambda msg, u=unit, idx=axis_idx: self._motion.on_relative_move(msg, u, idx),
                10,
            )
            unit._subs_relative.append(sub)

        unit._sub_unlock = self._node.create_subscription(
            Empty,
            f"{ns}/unlock_protective_stop",
            lambda msg, u=unit: self._io_safety.on_unlock_protective_stop(msg, u),
            10,
        )
        unit._sub_dout = self._node.create_subscription(
            Int32MultiArray,
            f"{ns}/digital_output",
            lambda msg, u=unit: self._io_safety.on_digital_output(msg, u),
            10,
        )

        unit._state_pub = self._node.create_publisher(JointState, f"{ns}/state", 10)
        unit._error_pub = [
            self._node.create_publisher(String, f"{ns}/axis{label}/error_text", 10)
            for label in AXIS_LABELS
        ]
        # Z-axis brake applied status (True = brake engaged, False = brake released)
        unit._brake_applied_pub = self._node.create_publisher(
            Bool, f"{ns}/axisZ/brake_applied", 10
        )

    def create_all_gantries_interface(self):
        """Create services that operate on all gantries."""

        cbg = self._node._service_cb_group
        ns = "/all_gantries"
        self._node.create_service(
            Trigger,
            f"{ns}/enable",
            self._services.svc_enable_all,
            callback_group=cbg,
        )
        self._node.create_service(
            Trigger,
            f"{ns}/disable",
            self._services.svc_disable_all,
            callback_group=cbg,
        )
        self._node.create_service(
            Trigger,
            f"{ns}/stop",
            self._services.svc_stop_all,
            callback_group=cbg,
        )
        self._node.create_service(
            Trigger,
            f"{ns}/clear_fault",
            self._services.svc_clear_fault_all,
            callback_group=cbg,
        )
        self._node.create_service(
            Trigger,
            f"{ns}/home",
            lambda req, res: self._node._sequencer.svc_home_all(req, res),
            callback_group=cbg,
        )
