"""ROS service handlers for the TP gantry controller."""

from __future__ import annotations

import concurrent.futures

from std_srvs.srv import Trigger

from gantry_bridge.controller.rapidcode import RapidCode
from gantry_bridge.controller.settings import AXES_PER_GANTRY, AXIS_LABELS, Z_AXIS_INDEX


class GantryServiceHandlers:
    """Owns enable/disable/stop/clear-fault handlers for gantries and axes."""

    def __init__(self, node):
        self._node = node

    def svc_enable_unit(self, request, response, unit):
        msgs, ok = [], True
        for axis, label_name in zip(unit.axes, AXIS_LABELS):
            label = f"{unit.name}/{label_name}"
            if axis is None:
                msgs.append(f"{label}: not available")
                continue
            try:
                msgs.append(self._node._backend.enable_one_axis(axis, label))
            except concurrent.futures.TimeoutError:
                msgs.append(f"{label}: TIMEOUT")
                ok = False
            except Exception as exc:
                msgs.append(f"{label}: ERROR {exc}")
                ok = False
        response.success = ok
        response.message = "  |  ".join(msgs)
        self._node.get_logger().info(f"[ENABLE] {response.message}")
        return response

    def svc_disable_unit(self, request, response, unit):
        msgs, ok = [], True
        for axis, label_name in zip(unit.axes, AXIS_LABELS):
            label = f"{unit.name}/{label_name}"
            if axis is None:
                msgs.append(f"{label}: not available")
                continue
            try:
                self._node._backend.call_with_timeout(
                    lambda a=axis: a.AmpEnableSet(False, 500),
                    timeout=5.0,
                )
                msgs.append(f"{label} disabled")
            except Exception as exc:
                msgs.append(f"{label}: ERROR {exc}")
                ok = False
        response.success = ok
        response.message = "  |  ".join(msgs)
        self._node.get_logger().info(f"[DISABLE] {response.message}")
        return response

    def svc_stop_unit(self, request, response, unit):
        msgs, ok = [], True
        for axis, label_name in zip(unit.axes, AXIS_LABELS):
            label = f"{unit.name}/{label_name}"
            if axis is None:
                msgs.append(f"{label}: not available")
                continue
            try:
                axis.Stop()
                msgs.append(f"{label} stopped")
            except Exception as exc:
                msgs.append(f"{label}: ERROR {exc}")
                ok = False
        response.success = ok
        response.message = "  |  ".join(msgs)
        self._node.get_logger().info(f"[STOP] {response.message}")
        return response

    def svc_clear_fault_unit(self, request, response, unit):
        msgs, ok = [], True
        for axis, label_name in zip(unit.axes, AXIS_LABELS):
            label = f"{unit.name}/{label_name}"
            if axis is None:
                msgs.append(f"{label}: not available")
                continue
            try:
                axis.ClearFaults()
                msgs.append(f"{label} cleared")
            except Exception as exc:
                msgs.append(f"{label}: ERROR {exc}")
                ok = False

        response.success = ok
        response.message = "  |  ".join(msgs)
        self._node.get_logger().info(f"[CLEAR FAULT] {response.message}")
        for axis_idx in range(AXES_PER_GANTRY):
            key = (unit.gantry_id, axis_idx)
            self._node._axis_done_latch.pop(key, None)
            self._node._axis_prev_effort[key] = -1.0
        return response

    def svc_enable_axis(self, request, response, unit, axis_idx: int):
        label = f"{unit.name}/{AXIS_LABELS[axis_idx]}"
        axis = unit.axes[axis_idx]
        if axis is None:
            response.success = False
            response.message = f"{label}: not available"
            return response
        try:
            response.success = True
            response.message = self._node._backend.enable_one_axis(axis, label)
        except concurrent.futures.TimeoutError:
            response.success = False
            response.message = f"{label}: TIMEOUT"
        except Exception as exc:
            response.success = False
            response.message = f"{label}: ERROR {exc}"
        self._node.get_logger().info(f"[ENABLE] {response.message}")
        return response

    def svc_disable_axis(self, request, response, unit, axis_idx: int):
        label = f"{unit.name}/{AXIS_LABELS[axis_idx]}"
        axis = unit.axes[axis_idx]
        if axis is None:
            response.success = False
            response.message = f"{label}: not available"
            return response
        try:
            self._node._backend.call_with_timeout(
                lambda a=axis: a.AmpEnableSet(False, 500),
                timeout=5.0,
            )
            response.success = True
            response.message = f"{label} disabled"
        except Exception as exc:
            response.success = False
            response.message = f"{label}: ERROR {exc}"
        self._node.get_logger().info(f"[DISABLE] {response.message}")
        return response

    def svc_stop_axis(self, request, response, unit, axis_idx: int):
        label = f"{unit.name}/{AXIS_LABELS[axis_idx]}"
        axis = unit.axes[axis_idx]
        if axis is None:
            response.success = False
            response.message = f"{label}: not available"
            return response
        try:
            axis.Stop()
            response.success = True
            response.message = f"{label} stopped"
        except Exception as exc:
            response.success = False
            response.message = f"{label}: ERROR {exc}"
        self._node.get_logger().info(f"[STOP] {response.message}")
        return response

    def svc_clear_fault_axis(self, request, response, unit, axis_idx: int):
        label = f"{unit.name}/{AXIS_LABELS[axis_idx]}"
        axis = unit.axes[axis_idx]
        if axis is None:
            response.success = False
            response.message = f"{label}: not available"
            return response
        try:
            axis.ClearFaults()
            response.success = True
            response.message = f"{label} cleared"
        except Exception as exc:
            response.success = False
            response.message = f"{label}: ERROR {exc}"
        self._node.get_logger().info(f"[CLEAR FAULT] {response.message}")
        if response.success:
            key = (unit.gantry_id, axis_idx)
            self._node._axis_done_latch.pop(key, None)
            self._node._axis_prev_effort[key] = -1.0
        return response

    def svc_apply_all(self, request, response, per_unit_fn):
        """Apply a per-unit handler across all gantries and aggregate results."""

        msgs, ok = [], True
        for unit in self._node._gantry_units:
            sub = per_unit_fn(Trigger.Request(), Trigger.Response(), unit)
            msgs.append(f"{unit.name}: {'OK' if sub.success else 'FAIL'}")
            if not sub.success:
                ok = False
        response.success = ok
        response.message = "  |  ".join(msgs)
        return response

    def svc_enable_all(self, req, res):
        return self.svc_apply_all(req, res, self.svc_enable_unit)

    def svc_disable_all(self, req, res):
        return self.svc_apply_all(req, res, self.svc_disable_unit)

    def svc_stop_all(self, req, res):
        return self.svc_apply_all(req, res, self.svc_stop_unit)

    def svc_clear_fault_all(self, req, res):
        return self.svc_apply_all(req, res, self.svc_clear_fault_unit)

    def svc_brake_release_axis(self, request, response, unit):
        """Release the Z-axis holding brake by enabling the amplifier.

        For SM3L-105YXBUK: the brake is released (24V applied) when the amp is
        enabled.  If RapidCode BrakeModeDELAY is active, AmpEnableSet blocks
        until the release delay has elapsed before returning, guaranteeing the
        brake is physically open when this service call returns.
        If the M56S-EC drive manages the brake internally, the drive opens its
        BRK relay automatically upon amp enable.
        """
        label = f"{unit.name}/{AXIS_LABELS[Z_AXIS_INDEX]}"
        axis = unit.axes[Z_AXIS_INDEX]
        if axis is None:
            response.success = False
            response.message = f"{label}: Z-axis not available"
            self._node.get_logger().warn(f"[BRAKE_RELEASE] {response.message}")
            return response
        try:
            response.message = self._node._backend.enable_one_axis(axis, label)
            response.success = True
            self._node.get_logger().info(f"[BRAKE_RELEASE] {label}: brake released (amp enabled)")
        except concurrent.futures.TimeoutError:
            response.success = False
            response.message = f"{label}: TIMEOUT during brake release"
            self._node.get_logger().error(f"[BRAKE_RELEASE] {response.message}")
        except Exception as exc:
            response.success = False
            response.message = f"{label}: ERROR {exc}"
            self._node.get_logger().error(f"[BRAKE_RELEASE] {response.message}")
        return response

    def svc_brake_apply_axis(self, request, response, unit):
        """Apply (engage) the Z-axis holding brake by disabling the amplifier.

        For SM3L-105YXBUK: the brake is engaged (24V removed) when the amp is
        disabled.  If RapidCode BrakeModeDELAY is active, the firmware ensures
        the brake apply delay elapses before the amp output is de-energised,
        preventing the load from dropping before the brake has clamped.
        """
        label = f"{unit.name}/{AXIS_LABELS[Z_AXIS_INDEX]}"
        axis = unit.axes[Z_AXIS_INDEX]
        if axis is None:
            response.success = False
            response.message = f"{label}: Z-axis not available"
            self._node.get_logger().warn(f"[BRAKE_APPLY] {response.message}")
            return response
        try:
            self._node._backend.call_with_timeout(
                lambda a=axis: a.AmpEnableSet(False, 500),
                timeout=5.0,
            )
            response.success = True
            response.message = f"{label}: brake applied (amp disabled)"
            self._node.get_logger().info(f"[BRAKE_APPLY] {response.message}")
        except Exception as exc:
            response.success = False
            response.message = f"{label}: ERROR {exc}"
            self._node.get_logger().error(f"[BRAKE_APPLY] {response.message}")
        return response

    def svc_brake_status_axis(self, request, response, unit):
        """Return the current brake state for the Z-axis.

        Two sources are tried in order:
        1. RSIMotorDedicatedInBRAKE_APPLIED input bit (hardware feedback from
           the motor's brake-applied sensor, if the drive exposes it).
           True  = brake IS applied (motor locked).
           False = brake IS released (motor free to move).
        2. AmpEnableGet() fallback — if no dedicated input exists, amp-on is
           used as a proxy: amp off → brake applied, amp on → brake released.

        The response message includes the source used so you know which path
        was taken.
        """
        label = f"{unit.name}/{AXIS_LABELS[Z_AXIS_INDEX]}"
        axis = unit.axes[Z_AXIS_INDEX]
        if axis is None:
            response.success = False
            response.message = f"{label}: Z-axis not available"
            self._node.get_logger().warn(f"[BRAKE_STATUS] {response.message}")
            return response
        try:
            brake_in = RapidCode.RSIMotorDedicatedIn_RSIMotorDedicatedInBRAKE_APPLIED
            if axis.DedicatedInExists(brake_in):
                applied = bool(axis.DedicatedInGet(brake_in))
                source = "dedicated_input"
            else:
                # fallback: amp off → brake applied
                applied = not bool(axis.AmpEnableGet())
                source = "amp_enable_fallback"

            state_str = "APPLIED (motor locked)" if applied else "RELEASED (motor free)"
            response.success = True
            response.message = f"{label}: brake={state_str}  source={source}"
            self._node.get_logger().info(f"[BRAKE_STATUS] {response.message}")
        except Exception as exc:
            response.success = False
            response.message = f"{label}: ERROR {exc}"
            self._node.get_logger().error(f"[BRAKE_STATUS] {response.message}")
        return response
