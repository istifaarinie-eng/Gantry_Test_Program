"""Command handler for the motion device module."""

from __future__ import annotations

import time

from nxs_grpc_server.core.command_router import CommandRouter
from nxs_grpc_server.core.event_bus import EventBus
from nxs_grpc_server.devices.motion.status import MotionStatusModel
from nxs_grpc_server.generated import gRPC_Contract_v1_pb2 as pb2
from nxs_grpc_server.grpc_essentials import ACTIVE_AXES, AXIS_CONFIG, COUNTS_PER_MM, SOFT_LIMIT_NEG_MM, SOFT_LIMIT_POS_MM


class MotionCommandHandler:
    """Owns motion business logic while delegating ROS transport elsewhere."""

    def __init__(
        self,
        model: MotionStatusModel,
        ros_adapter,
        event_bus: EventBus,
        logger,
    ):
        self._model = model
        self._ros_adapter = ros_adapter
        self._event_bus = event_bus
        self._logger = logger

    def register(self, router: CommandRouter):
        router.register_handler("axis_control_cmd", self.handle_axis_control)
        router.register_handler("axis_motion_cmd", self.handle_axis_motion)
        router.register_handler("machine_cmd", self.handle_machine)

    def handle_axis_control(self, cmd: pb2.AxisControlCMD):
        axis = self._model.get_axis(cmd.target_axis)
        if axis is None:
            return False, (
                f"Unknown axis: '{cmd.target_axis}'. Active axes: {ACTIVE_AXES}"
            )

        cfg = AXIS_CONFIG[cmd.target_axis]
        unit = cmd.unit

        if unit == pb2.AxisControlCMD.SERVO_ON:
            ok, err = self._ros_adapter.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/enable"
            )
            if ok:
                axis.servo_on = True
                axis.servo_enabled = True
                axis.error_message = ""
                self._logger.info(f"[AxisControl] SERVO_ON -> {axis.name}")
            else:
                axis.error_message = f"SERVO_ON failed: {err}"
            return ok, err

        if unit == pb2.AxisControlCMD.SERVO_OFF:
            ok, err = self._ros_adapter.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/disable"
            )
            if ok:
                axis.servo_on = False
                axis.servo_enabled = False
                axis.move_complete = True
                axis.error_message = ""
                self._logger.info(f"[AxisControl] SERVO_OFF -> {axis.name}")
            return ok, err

        if unit == pb2.AxisControlCMD.HOME_AXIS:
            if not axis.servo_on:
                return False, (
                    f"Servo is OFF for {axis.name}. Enable servo before homing."
                )
            self._logger.info(
                f"[AxisControl] HOME_AXIS requested for {axis.name} - "
                f"homing only {cfg['label']} axis on {cfg['gantry']}"
            )
            axis.move_complete = False
            ok, err = self._ros_adapter.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/home"
            )
            if ok:
                axis.homed = True
                axis.move_complete = True
                self._logger.info(f"[AxisControl] HOME_AXIS -> {axis.name} complete")
            else:
                axis.error_message = f"Home failed: {err}"
            return ok, err

        if unit == pb2.AxisControlCMD.STOP_AXIS:
            self._ros_adapter.set_jog_param(cfg["jog_param"], 0.0)
            ok, err = self._ros_adapter.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/stop"
            )
            if ok:
                axis.move_complete = True
                axis.error_message = ""
                self._logger.info(f"[AxisControl] STOP_AXIS -> {axis.name}")
            return ok, err

        if unit == pb2.AxisControlCMD.RESET_AXIS_FAULT:
            ok, err = self._ros_adapter.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/clear_fault"
            )
            if ok:
                axis.fault_code = 0
                axis.error_message = ""
                self._logger.info(f"[AxisControl] RESET_FAULT -> {axis.name}")
            else:
                axis.error_message = f"RESET_FAULT failed: {err}"
            return ok, err

        return False, f"Unknown AxisControlCMD unit: {unit}"

    def handle_axis_motion(self, cmd: pb2.AxisMotionCMD):
        axis = self._model.get_axis(cmd.target_axis)
        if axis is None:
            return False, (
                f"Unknown axis: '{cmd.target_axis}'. Active axes: {ACTIVE_AXES}"
            )

        if not axis.servo_on:
            return False, (
                f"Servo is OFF for {axis.name}. Enable servo before moving."
            )

        if axis.fault_code != 0:
            message = (
                f"Axis {axis.name} has an active fault (fault_code={axis.fault_code}). "
                f"Send RESET_AXIS_FAULT then SERVO_ON before moving."
            )
            axis.error_message = message
            return False, message

        cfg = AXIS_CONFIG[cmd.target_axis]
        unit = cmd.unit

        if unit == pb2.AxisMotionCMD.MOVE_ABS:
            if cmd.pos_mm > SOFT_LIMIT_POS_MM or cmd.pos_mm < SOFT_LIMIT_NEG_MM:
                return False, (
                    f"Target {cmd.pos_mm:.3f} mm is outside soft limits "
                    f"[{SOFT_LIMIT_NEG_MM:.1f}, {SOFT_LIMIT_POS_MM:.1f}] mm"
                )
            self._logger.info(
                f"[AxisMotion] MOVE_ABS -> {axis.name}  "
                f"pos={cmd.pos_mm:.3f} mm  vel={cmd.vel_mm_s:.1f} mm/s"
            )
            axis.move_complete = False
            axis.error_message = ""
            self._ros_adapter.publish_abs_move(cmd.target_axis, cmd.pos_mm)
            return True, ""

        if unit == pb2.AxisMotionCMD.MOVE_REL:
            target_mm = axis.pos_mm + cmd.delta_mm
            if target_mm > SOFT_LIMIT_POS_MM or target_mm < SOFT_LIMIT_NEG_MM:
                return False, (
                    f"Target {target_mm:.3f} mm (pos={axis.pos_mm:.3f} mm "
                    f"delta={cmd.delta_mm:+.3f} mm) is outside soft limits "
                    f"[{SOFT_LIMIT_NEG_MM:.1f}, {SOFT_LIMIT_POS_MM:.1f}] mm"
                )
            self._logger.info(
                f"[AxisMotion] MOVE_REL -> {axis.name}  "
                f"delta={cmd.delta_mm:+.3f} mm  vel={cmd.vel_mm_s:.1f} mm/s"
            )
            axis.move_complete = False
            axis.error_message = ""
            self._ros_adapter.publish_rel_move(cmd.target_axis, cmd.delta_mm)
            return True, ""

        if unit == pb2.AxisMotionCMD.JOG_POS:
            vel_counts = cmd.vel_mm_s * COUNTS_PER_MM
            self._logger.info(
                f"[AxisMotion] JOG_POS -> {axis.name}  "
                f"vel={cmd.vel_mm_s:.1f} mm/s ({vel_counts:.0f} counts/s)"
            )
            return self._ros_adapter.set_jog_param(cfg["jog_param"], +vel_counts)

        if unit == pb2.AxisMotionCMD.JOG_NEG:
            vel_counts = cmd.vel_mm_s * COUNTS_PER_MM
            self._logger.info(
                f"[AxisMotion] JOG_NEG -> {axis.name}  "
                f"vel={cmd.vel_mm_s:.1f} mm/s ({vel_counts:.0f} counts/s)"
            )
            return self._ros_adapter.set_jog_param(cfg["jog_param"], -vel_counts)

        return False, f"Unknown AxisMotionCMD unit: {unit}"

    def handle_machine(self, cmd: pb2.MachineCMD):
        unit = cmd.unit
        self._logger.info(f"[MachineCMD] unit={unit}")

        if unit == pb2.MachineCMD.INITIALIZE:
            self._model.state = pb2.MACHINE_STATE_INIT
        elif unit == pb2.MachineCMD.START:
            self._model.state = pb2.MACHINE_STATE_RUNNING
        elif unit in (pb2.MachineCMD.STOP, pb2.MachineCMD.RESET):
            self._model.state = pb2.MACHINE_STATE_IDLE
        elif unit == pb2.MachineCMD.CLEAR_ALARMS:
            hw_ok, hw_err = self._ros_adapter.call_clear_faults()
            if hw_ok:
                for axis_state in self._model.axes.values():
                    axis_state.fault_code = 0
                    axis_state.error_message = ""
                self._logger.info("[MachineCMD] CLEAR_ALARMS -> hardware faults cleared")
            else:
                self._logger.warn(f"[MachineCMD] CLEAR_ALARMS hardware call failed: {hw_err}")
            self._model.state = pb2.MACHINE_STATE_IDLE

        self._push_state_changed_event()
        return True, ""

    def _push_state_changed_event(self):
        self._event_bus.publish(
            pb2.MachineEvent(
                type=pb2.EVT_STATE_CHANGED,
                timestamp_ms=int(time.time() * 1000),
                state_changed=pb2.MachineSnapshot(
                    state=self._model.state,
                    mode=self._model.mode,
                    interlocks_ok=self._model.interlocks_ok,
                ),
            )
        )
