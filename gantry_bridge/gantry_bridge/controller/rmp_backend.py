"""RapidCode/RMP backend operations for the TP gantry controller."""

from __future__ import annotations

import time as _time

from gantry_bridge.TP_gantry_sequencer import GantrySequencer4G
from gantry_bridge.controller.models import GantryUnit
from gantry_bridge.controller.rapidcode import RapidCode, helpers, rc_config
from gantry_bridge.controller.settings import (
    AXES_PER_GANTRY,
    AXIS_LABELS,
    COUNTS_PER_MM,
    DEFAULT_ACCELERATION,
    DEFAULT_DECELERATION,
    DEFAULT_JERK_PERCENT,
    DEFAULT_VELOCITY,
    HOME_POSITION,
    NUM_GANTRIES,
    RAPIDCODE_CALL_TIMEOUT,
    SOFT_LIMIT_NEG,
    SOFT_LIMIT_NEG_MM,
    SOFT_LIMIT_POS,
    SOFT_LIMIT_POS_MM,
    TOTAL_AXES,
    Z_BRAKE_APPLY_DELAY_S,
    Z_BRAKE_RELEASE_DELAY_S,
)


class RmpBackend:
    """Owns connection, configuration, and low-level RapidCode axis helpers."""

    def __init__(self, node):
        self._node = node

    def connect_rmp(self):
        self._node.get_logger().info(
            f"Connecting to RMP MotionController (configured for {TOTAL_AXES} axes)..."
        )

        creation_params = helpers.get_creation_parameters()
        self._node.controller = RapidCode.MotionController.Create(creation_params)
        helpers.check_errors(self._node.controller)

        actual_axes = self._node.controller.AxisCountGet()
        self._node.get_logger().info(
            f"RapidCode Version={self._node.controller.VersionGet()}  "
            f"Serial={self._node.controller.SerialNumberGet()}  "
            f"AxisCount={actual_axes} (configured for {TOTAL_AXES})"
        )

        rc_config.setup_controller(self._node.controller, numAxes=actual_axes)

        motion_cfg = {
            "velocity":      DEFAULT_VELOCITY[0],
            "acceleration":  DEFAULT_ACCELERATION[0],
            "deceleration":  DEFAULT_DECELERATION[0],
            "jerk_percent":  DEFAULT_JERK_PERCENT[0],
            "home_position": HOME_POSITION,
        }

        self._node._gantry_units = []
        all_gantry_axes = []
        for gantry_id in range(NUM_GANTRIES):
            base = gantry_id * AXES_PER_GANTRY
            axes = []
            for axis_offset in range(AXES_PER_GANTRY):
                axis_idx = base + axis_offset
                if axis_idx < actual_axes:
                    try:
                        axis = self._node.controller.AxisGet(axis_idx)
                        helpers.check_errors(axis)
                        axes.append(axis)
                    except Exception as exc:
                        self._node.get_logger().warn(
                            f"[INIT] Axis {axis_idx} failed to acquire: {exc}"
                        )
                        axes.append(None)
                else:
                    self._node.get_logger().warn(
                        f"[INIT] Axis {axis_idx} not present "
                        f"(hardware has {actual_axes} axes)"
                    )
                    axes.append(None)

            available = sum(1 for axis in axes if axis is not None)
            unit = GantryUnit(gantry_id=gantry_id, name=f"gantry{gantry_id}", axes=axes)
            self._node._gantry_units.append(unit)
            all_gantry_axes.append(axes)
            self._node.get_logger().info(
                f"[INIT] {unit.name}: axes "
                f"{base}(X) {base + 1}(Y) {base + 2}(Z) - "
                f"{available}/{AXES_PER_GANTRY} available"
            )

        self._node._sequencer = GantrySequencer4G(
            gantries=all_gantry_axes,
            logger=self._node.get_logger(),
            cfg=motion_cfg,
        )

        self.configure_all_axes()
        available_total = sum(
            1 for unit in self._node._gantry_units for axis in unit.axes if axis is not None
        )
        self._node.get_logger().info(
            f"RMP connected - {available_total}/{TOTAL_AXES} axes ready."
        )

    def configure_all_axes(self):
        """Apply the common RapidCode configuration to every available axis."""

        position_tolerance = 100
        error_limit = COUNTS_PER_MM * 40
        e_stop = RapidCode.RSIAction_RSIActionE_STOP

        for unit in self._node._gantry_units:
            for axis_idx, axis in enumerate(unit.axes):
                label = f"{unit.name}/{AXIS_LABELS[axis_idx]}"
                global_axis_idx = unit.gantry_id * AXES_PER_GANTRY + axis_idx
                if axis is None:
                    self._node.get_logger().warn(
                        f"[INIT] Axis{global_axis_idx} ({label}) not available - skipping config"
                    )
                    continue
                try:
                    axis.UserUnitsSet(1)
                    axis.PositionSet(0)
                    axis.ErrorLimitTriggerValueSet(error_limit)
                    axis.ErrorLimitActionSet(RapidCode.RSIAction_RSIActionABORT)
                    axis.PositionToleranceCoarseSet(position_tolerance)
                    axis.PositionToleranceFineSet(position_tolerance)
                    stop_time = DEFAULT_VELOCITY[axis_idx] / DEFAULT_DECELERATION[axis_idx]
                    axis.StopTimeSet(stop_time)
                    axis.Abort()
                    axis.ClearFaults()
                    axis.SoftwarePosLimitTriggerValueSet(SOFT_LIMIT_POS[axis_idx])
                    axis.SoftwarePosLimitActionSet(e_stop)
                    axis.SoftwareNegLimitTriggerValueSet(SOFT_LIMIT_NEG[axis_idx])
                    axis.SoftwareNegLimitActionSet(e_stop)
                    self._node.get_logger().info(
                        f"[INIT] Axis{global_axis_idx} ({label}) - "
                        f"ErrLim={error_limit}  PosTol={position_tolerance}  "
                        f"StopTime={stop_time:.2f}s  "
                        f"Limits=[{SOFT_LIMIT_NEG_MM[axis_idx]} mm, {SOFT_LIMIT_POS_MM[axis_idx]} mm]"
                    )
                    # Z-axis: configure the holding brake (SM3L-105YXBUK)
                    if axis_idx == 2:
                        self._configure_z_brake(axis, label)
                except Exception as exc:
                    self._node.get_logger().error(
                        f"[INIT] Axis{global_axis_idx} ({label}) config failed: {exc}"
                    )

    def _configure_z_brake(self, axis, label: str):
        """Configure the RapidCode brake mode for the Z-axis holding brake.

        SM3L-105YXBUK uses a 24 V DC electromagnetic holding brake (fail-safe):
        - Brake RELEASES when 24 V is applied  (motor can move)
        - Brake ENGAGES  when 24 V is removed  (motor is locked)

        Two paths are tried in order:
        1. Dedicated brake output exists on the RMP controller → use
           RSIMotorBrakeModeDELAY so RapidCode automatically releases the
           brake after AmpEnableSet(True) and applies it after AmpEnableSet(False).
        2. No dedicated output found (common for EtherCAT drives that have an
           internal brake relay) → log a diagnostic reminder; the drive's own
           firmware handles the brake via its CN1 BRK+/BRK- terminals.
        """
        try:
            brake_out = RapidCode.RSIMotorDedicatedOut_RSIMotorDedicatedOutBRAKE_RELEASE
            if axis.DedicatedOutExists(brake_out):
                axis.BrakeModeSet(
                    RapidCode.RSIMotorBrakeMode_RSIMotorBrakeModeDELAY
                )
                axis.BrakeReleaseDelaySet(Z_BRAKE_RELEASE_DELAY_S)
                axis.BrakeApplyDelaySet(Z_BRAKE_APPLY_DELAY_S)
                self._node.get_logger().info(
                    f"[INIT] {label} brake: DELAY mode  "
                    f"release_delay={Z_BRAKE_RELEASE_DELAY_S * 1000:.0f} ms  "
                    f"apply_delay={Z_BRAKE_APPLY_DELAY_S * 1000:.0f} ms"
                )
            else:
                self._node.get_logger().warn(
                    f"[INIT] {label} brake: no RapidCode dedicated output found. "
                    "The M56S-EC drive controls the brake internally via its BRK+/BRK- "
                    "terminals. Verify drive parameter Pn.506 (brake release timing) is "
                    "set appropriately in the drive firmware."
                )
        except Exception as exc:
            self._node.get_logger().error(f"[INIT] {label} brake config error: {exc}")

    def call_with_timeout(self, fn, timeout=None):
        """Run a RapidCode call inside the worker pool with a timeout."""

        if timeout is None:
            timeout = RAPIDCODE_CALL_TIMEOUT
        future = self._node._rpc_executor.submit(fn)
        return future.result(timeout=timeout)

    def enable_one_axis(self, axis, label: str) -> str:
        """Enable amp and set CSP mode on a single axis.

        For the Z-axis (SM3L-105YXBUK with holding brake):
        - If RapidCode BrakeModeDELAY is configured, AmpEnableSet blocks until
          the brake release delay has elapsed, so motion commands issued after
          this call are safe.
        - If the drive manages the brake internally (no dedicated brake output),
          the 500 ms sleep below provides sufficient margin for the drive's BRK
          relay to open before the first motion command arrives.
        """

        try:
            state_name = helpers.enum_to_name(axis.StateGet(), "RSIState")
            self._node.get_logger().info(f"[ENABLE] {label} state before: {state_name}")
        except Exception:
            pass

        try:
            self.call_with_timeout(lambda: axis.ClearFaults(), timeout=3.0)
        except Exception as exc:
            self._node.get_logger().warn(f"[ENABLE] {label} pre-clear skipped: {exc}")

        # Set CSP mode BEFORE enabling - required by MOONS' drives
        self.call_with_timeout(
            lambda: axis.OperationModeSet(
                RapidCode.RSIOperationMode_RSIOperationModeCYCLIC_SYNCHRONOUS_POSITION_MODE
            ),
            timeout=5.0,
        )

        ms = self.call_with_timeout(lambda: axis.AmpEnableSet(True, 12000), timeout=20.0)

        _time.sleep(0.5)
        try:
            self.call_with_timeout(lambda: axis.ClearFaults(), timeout=3.0)
        except Exception as exc:
            self._node.get_logger().warn(f"[ENABLE] {label} post-clear skipped: {exc}")

        try:
            state_name = helpers.enum_to_name(axis.StateGet(), "RSIState")
            self._node.get_logger().info(f"[ENABLE] {label} state after: {state_name}")
        except Exception:
            pass

        return f"{label} enabled in {ms} ms"
