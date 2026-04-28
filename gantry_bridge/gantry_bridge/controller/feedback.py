"""Feedback publishing for the TP gantry controller."""

from __future__ import annotations

from sensor_msgs.msg import JointState
from std_msgs.msg import Bool, String

from gantry_bridge.controller.rapidcode import RapidCode, helpers
from gantry_bridge.controller.settings import AXIS_LABELS, COUNTS_PER_MM, Z_AXIS_INDEX


class FeedbackPublisher:
    """Builds JointState and error-text feedback from RapidCode axis state."""

    def __init__(self, node):
        self._node = node

    def compute_axis_effort(self, axis, gantry_id: int, axis_idx: int) -> float:
        """Compute the FB-style state code for a single axis."""

        if axis is None:
            return float("nan")

        key = (gantry_id, axis_idx)
        try:
            rsi_state = axis.StateGet()
            is_idle = rsi_state == RapidCode.RSIState_RSIStateIDLE
            is_moving = rsi_state == RapidCode.RSIState_RSIStateMOVING
            prev = self._node._axis_prev_effort.get(key, float("nan"))

            if not is_idle and not is_moving:
                self._node._axis_done_latch.pop(key, None)
                result = -1.0
            elif is_moving:
                result = 1.0
            else:
                if prev == 1.0:
                    self._node._axis_done_latch[key] = True
                if self._node._axis_done_latch.get(key, False):
                    result = 2.0
                else:
                    try:
                        amp_on = axis.AmpEnableGet()
                    except Exception:
                        amp_on = True
                    result = 0.0 if amp_on else -2.0

            self._node._axis_prev_effort[key] = result
            return result
        except Exception:
            return float("nan")

    def publish_all_feedback(self):
        """Publish JointState and per-axis error text for every gantry."""

        now = self._node.get_clock().now().to_msg()
        for unit in self._node._gantry_units:
            if not unit.axes or unit._state_pub is None:
                continue
            try:
                joint_state = JointState()
                joint_state.header.stamp = now
                joint_state.name = [f"{unit.name}_{label}" for label in AXIS_LABELS]
                joint_state.position = [
                    axis.ActualPositionGet() / COUNTS_PER_MM if axis is not None else float("nan")
                    for axis in unit.axes
                ]
                joint_state.velocity = [
                    axis.ActualVelocityGet() / COUNTS_PER_MM if axis is not None else float("nan")
                    for axis in unit.axes
                ]
                joint_state.effort = [
                    self.compute_axis_effort(axis, unit.gantry_id, axis_idx)
                    for axis_idx, axis in enumerate(unit.axes)
                ]
                unit._state_pub.publish(joint_state)

                if unit._error_pub:
                    for axis, publisher, code in zip(unit.axes, unit._error_pub, joint_state.effort):
                        if axis is None:
                            continue
                        try:
                            error_text = ""
                            if code == -1.0:
                                try:
                                    rsi_state = axis.StateGet()
                                    state_name = helpers.enum_to_name(rsi_state, "RSIState")
                                except Exception:
                                    state_name = "UNKNOWN"
                                try:
                                    fault_mask = axis.FaultMaskGet()
                                    error_text = (
                                        f"FAULT  state={state_name}  "
                                        f"mask=0x{fault_mask:08X}"
                                    )
                                except Exception:
                                    error_text = f"FAULT  state={state_name}"
                            elif code == -2.0:
                                error_text = "DISABLED (amp off)"

                            msg = String()
                            msg.data = error_text
                            publisher.publish(msg)
                        except Exception:
                            pass

                # Publish Z-axis brake_applied status (True = engaged, False = released)
                z_axis = unit.axes[Z_AXIS_INDEX] if len(unit.axes) > Z_AXIS_INDEX else None
                brake_pub = getattr(unit, "_brake_applied_pub", None)
                if z_axis is not None and brake_pub is not None:
                    try:
                        brake_in = RapidCode.RSIMotorDedicatedIn_RSIMotorDedicatedInBRAKE_APPLIED
                        if z_axis.DedicatedInExists(brake_in):
                            applied = bool(z_axis.DedicatedInGet(brake_in))
                        else:
                            applied = not bool(z_axis.AmpEnableGet())
                        brake_msg = Bool()
                        brake_msg.data = applied
                        brake_pub.publish(brake_msg)
                    except Exception:
                        pass
            except Exception as exc:
                self._node.get_logger().warn(
                    f"[FEEDBACK] {unit.name} failed: {exc}",
                    throttle_duration_sec=5.0,
                )
