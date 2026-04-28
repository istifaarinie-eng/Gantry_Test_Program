"""Motion command subscribers and jog parameter handling."""

from __future__ import annotations

from rcl_interfaces.msg import SetParametersResult

from gantry_bridge.controller.rapidcode import RapidCode, helpers
from gantry_bridge.controller.settings import (
    AXIS_LABELS,
    COUNTS_PER_MM,
    DEFAULT_ACCELERATION,
    DEFAULT_DECELERATION,
    DEFAULT_JERK_PERCENT,
    DEFAULT_VELOCITY,
    SOFT_LIMIT_NEG,
    SOFT_LIMIT_NEG_MM,
    SOFT_LIMIT_POS,
    SOFT_LIMIT_POS_MM,
)


class MotionCommandHandlers:
    """Owns motion-topic and jog-parameter callbacks."""

    def __init__(self, node):
        self._node = node

    def on_target_position(self, msg, unit, axis_idx: int):
        """Handle /gantryN/axis{X|Y|Z}/target_position in mm."""

        axis = unit.axes[axis_idx]
        label = f"{unit.name}/{AXIS_LABELS[axis_idx]}"
        if axis is None:
            self._node.get_logger().warn(f"[TARGET/{label}] Axis not available - ignored")
            return

        self._node._axis_done_latch.pop((unit.gantry_id, axis_idx), None)
        target_mm = float(msg.data)
        target_counts = target_mm * COUNTS_PER_MM

        if target_counts > SOFT_LIMIT_POS[axis_idx]:
            self._node.get_logger().error(
                f"[TARGET/{label}] Rejected: {target_mm:.3f} mm "
                f"({target_counts:.0f} counts) exceeds +limit "
                f"{SOFT_LIMIT_POS[axis_idx] / COUNTS_PER_MM:.3f} mm"
            )
            return
        if target_counts < SOFT_LIMIT_NEG[axis_idx]:
            self._node.get_logger().error(
                f"[TARGET/{label}] Rejected: {target_mm:.3f} mm "
                f"({target_counts:.0f} counts) below -limit "
                f"{SOFT_LIMIT_NEG[axis_idx] / COUNTS_PER_MM:.3f} mm"
            )
            return

        try:
            state_raw = axis.StateGet()
            idle = RapidCode.RSIState_RSIStateIDLE
            moving = RapidCode.RSIState_RSIStateMOVING
            if state_raw not in (idle, moving):
                state_name = helpers.enum_to_name(state_raw, "RSIState")
                self._node.get_logger().warn(
                    f"[TARGET/{label}] Axis not ready (state={state_name}) - "
                    f"call /{unit.name}/enable or /{unit.name}/axisX/clear_fault first!"
                )
                return
        except Exception:
            pass

        try:
            current_counts = axis.CommandPositionGet()
            current_mm = current_counts / COUNTS_PER_MM
            if abs(target_counts - current_counts) < 1.0:
                self._node.get_logger().warn(
                    f"[TARGET/{label}] Target {target_mm:.3f} mm == current "
                    f"{current_mm:.3f} mm - no movement will occur"
                )
                return
            self._node.get_logger().info(
                f"[TARGET/{label}] Moving to {target_mm:.3f} mm  "
                f"(from {current_mm:.3f} mm, "
                f"d={target_mm - current_mm:+.3f} mm)"
            )
            axis.MoveSCurve(
                target_counts,
                DEFAULT_VELOCITY[axis_idx],
                DEFAULT_ACCELERATION[axis_idx],
                DEFAULT_DECELERATION[axis_idx],
                DEFAULT_JERK_PERCENT[axis_idx],
            )
        except Exception as exc:
            self._node.get_logger().error(f"[TARGET/{label}] Move failed: {exc}")

    def on_relative_move(self, msg, unit, axis_idx: int):
        """Handle /gantryN/axis{X|Y|Z}/relative_move in mm."""

        axis = unit.axes[axis_idx]
        label = f"{unit.name}/{AXIS_LABELS[axis_idx]}"
        if axis is None:
            self._node.get_logger().warn(f"[RELATIVE/{label}] Axis not available - ignored")
            return

        self._node._axis_done_latch.pop((unit.gantry_id, axis_idx), None)
        delta_mm = float(msg.data)

        if abs(delta_mm) < (1.0 / COUNTS_PER_MM):
            self._node.get_logger().warn(
                f"[RELATIVE/{label}] Delta {delta_mm:.4f} mm is too small - ignored"
            )
            return

        try:
            state_raw = axis.StateGet()
            idle = RapidCode.RSIState_RSIStateIDLE
            moving = RapidCode.RSIState_RSIStateMOVING
            if state_raw not in (idle, moving):
                state_name = helpers.enum_to_name(state_raw, "RSIState")
                self._node.get_logger().warn(
                    f"[RELATIVE/{label}] Axis not ready (state={state_name}) - "
                    f"call /{unit.name}/enable or /{unit.name}/axisX/clear_fault first!"
                )
                return
        except Exception:
            pass

        try:
            current_counts = axis.CommandPositionGet()
            current_mm = current_counts / COUNTS_PER_MM
            target_mm = current_mm + delta_mm
            target_counts = target_mm * COUNTS_PER_MM

            if target_counts > SOFT_LIMIT_POS[axis_idx]:
                self._node.get_logger().error(
                    f"[RELATIVE/{label}] Rejected: target {target_mm:.3f} mm "
                    f"exceeds +limit {SOFT_LIMIT_POS_MM[axis_idx]:.3f} mm"
                )
                return
            if target_counts < SOFT_LIMIT_NEG[axis_idx]:
                self._node.get_logger().error(
                    f"[RELATIVE/{label}] Rejected: target {target_mm:.3f} mm "
                    f"below -limit {SOFT_LIMIT_NEG_MM[axis_idx]:.3f} mm"
                )
                return

            self._node.get_logger().info(
                f"[RELATIVE/{label}] Moving d={delta_mm:+.3f} mm  "
                f"({current_mm:.3f} mm -> {target_mm:.3f} mm)"
            )
            axis.MoveRelative(
                delta_mm * COUNTS_PER_MM,
                DEFAULT_VELOCITY[axis_idx],
                DEFAULT_ACCELERATION[axis_idx],
                DEFAULT_DECELERATION[axis_idx],
                DEFAULT_JERK_PERCENT[axis_idx],
            )
        except Exception as exc:
            self._node.get_logger().error(f"[RELATIVE/{label}] Move failed: {exc}")

    def on_parameter_change(self, params):
        """Handle dynamic jog parameter updates."""

        for param in params:
            if param.name in self._node._jog_param_map:
                gantry_id, axis_idx = self._node._jog_param_map[param.name]
                unit = self._node._gantry_units[gantry_id]
                self.apply_jog(
                    unit.axes[axis_idx],
                    f"{unit.name}/{AXIS_LABELS[axis_idx]}",
                    float(param.value),
                    axis_idx,
                )
        return SetParametersResult(successful=True)

    def apply_jog(self, axis, label: str, velocity: float, axis_idx: int = 0):
        """Apply continuous velocity to one axis."""

        try:
            if velocity == 0.0:
                # Do NOT call axis.Stop() here — STOP_AXIS already calls the stop
                # service which issues axis.Stop().  Calling it a second time from
                # the async parameter callback causes a double-stop race that faults
                # the axis while it is mid-deceleration.
                self._node.get_logger().info(f"[JOG] {label} vel→0 (stop service halts axis)")
                return

            state_raw = axis.StateGet()
            state_name = helpers.enum_to_name(state_raw, "RSIState")
            idle = RapidCode.RSIState_RSIStateIDLE
            moving = RapidCode.RSIState_RSIStateMOVING
            if state_raw not in (idle, moving):
                self._node.get_logger().warn(
                    f"[JOG] {label} state={state_name} - must be IDLE or MOVING"
                )
                return

            pos = axis.ActualPositionGet()
            if velocity > 0 and pos >= SOFT_LIMIT_POS[axis_idx]:
                self._node.get_logger().warn(
                    f"[JOG] {label} at positive limit "
                    f"({pos / COUNTS_PER_MM:.3f} mm) - blocked"
                )
                return
            if velocity < 0 and pos <= SOFT_LIMIT_NEG[axis_idx]:
                self._node.get_logger().warn(
                    f"[JOG] {label} at negative limit "
                    f"({pos / COUNTS_PER_MM:.3f} mm) - blocked"
                )
                return

            velocity_counts = velocity * COUNTS_PER_MM
            axis.MoveVelocity(velocity_counts, DEFAULT_ACCELERATION[axis_idx])
            self._node.get_logger().info(
                f"[JOG] {label} vel={velocity:+.3f} mm/s "
                f"({velocity_counts:.0f} counts/s)  "
                f"pos={pos / COUNTS_PER_MM:.3f} mm"
            )
        except Exception as exc:
            self._node.get_logger().error(f"[JOG] {label} failed: {exc}")
