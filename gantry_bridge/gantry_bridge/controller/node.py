"""Main ROS2 node composition for the TP gantry controller."""

from __future__ import annotations

import concurrent.futures

from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.node import Node

from gantry_bridge.controller.feedback import FeedbackPublisher
from gantry_bridge.controller.interfaces import RosInterfaceBuilder
from gantry_bridge.controller.io_safety import SafetyIoHandlers
from gantry_bridge.controller.motion_commands import MotionCommandHandlers
from gantry_bridge.controller.rmp_backend import RmpBackend
from gantry_bridge.controller.services import GantryServiceHandlers
from gantry_bridge.controller.settings import (
    AXES_PER_GANTRY,
    AXIS_LABELS,
    FEEDBACK_HZ,
    NUM_GANTRIES,
    TOTAL_AXES,
)


class GantryController4GNode(Node):
    """ROS2 node that manages four 3-axis gantry units over one RMP network."""

    def __init__(self):
        super().__init__("gantry_controller_4g")

        self.controller = None
        self._gantry_units = []
        self._sequencer = None
        self._rpc_executor = concurrent.futures.ThreadPoolExecutor(max_workers=TOTAL_AXES)

        self._service_cb_group = ReentrantCallbackGroup()
        self._timer_cb_group = MutuallyExclusiveCallbackGroup()

        for gantry_id in range(NUM_GANTRIES):
            for label in AXIS_LABELS:
                self.declare_parameter(f"jog_gantry{gantry_id}_{label}_vel", 0.0)

        self._jog_param_map = {
            f"jog_gantry{gantry_id}_{label}_vel": (gantry_id, axis_idx)
            for gantry_id in range(NUM_GANTRIES)
            for axis_idx, label in enumerate(AXIS_LABELS)
        }

        self._axis_done_latch = {}
        self._axis_prev_effort = {}

        self._backend = RmpBackend(self)
        self._svc_handlers = GantryServiceHandlers(self)
        self._motion = MotionCommandHandlers(self)
        self._io_safety = SafetyIoHandlers(self)
        self._feedback = FeedbackPublisher(self)
        self._interfaces = RosInterfaceBuilder(
            self,
            self._svc_handlers,
            self._motion,
            self._io_safety,
        )

        self.add_on_set_parameters_callback(self._motion.on_parameter_change)

        self._backend.connect_rmp()

        for unit in self._gantry_units:
            self._interfaces.create_gantry_interface(unit)

        self._interfaces.create_all_gantries_interface()

        self._feedback_timer = self.create_timer(
            1.0 / FEEDBACK_HZ,
            self._feedback.publish_all_feedback,
            callback_group=self._timer_cb_group,
        )

        self.get_logger().info(
            f"gantry_controller_4g READY - "
            f"{NUM_GANTRIES} gantries x {AXES_PER_GANTRY} axes = {TOTAL_AXES} total\n"
            + "\n".join(
                f"  Gantry{gantry_id}: RMP axes "
                f"{gantry_id * AXES_PER_GANTRY}(X) "
                f"{gantry_id * AXES_PER_GANTRY + 1}(Y) "
                f"{gantry_id * AXES_PER_GANTRY + 2}(Z)  ->  ns=/gantry{gantry_id}/"
                for gantry_id in range(NUM_GANTRIES)
            )
            + "\n  Cross-gantry ops : /all_gantries/enable|disable|stop|clear_fault|home"
        )

    def shutdown(self):
        """Disable all available axes and delete the controller."""

        self.get_logger().info("Shutting down gantry_controller_4g...")
        for unit in self._gantry_units:
            for axis, label in zip(unit.axes, AXIS_LABELS):
                if axis is None:
                    continue
                try:
                    axis.AmpEnableSet(False, 500)
                    self.get_logger().info(f"[SHUTDOWN] {unit.name}/{label} amp disabled")
                except Exception:
                    pass
        try:
            if self.controller is not None:
                self.controller.Delete()
        except Exception:
            pass
        self.get_logger().info("[SHUTDOWN] Complete.")

    def destroy_node(self):
        self._rpc_executor.shutdown(wait=False)
        super().destroy_node()
