import os
import uuid

import grpc
from google.protobuf.empty_pb2 import Empty

from app.config.gantry_axis_config import GANTRY_REGISTRY
from app.models.gantry_axis_state import GantryAxisState
from app.services.generated import machine_pb2 as pb2
from app.services.generated import machine_pb2_grpc as pb2_grpc


DEFAULT_GRPC_TARGET = os.getenv("NXS_GRPC_TARGET") or os.getenv("BACKEND_GRPC_TARGET") or "127.0.0.1:50051"
RPC_TIMEOUT_S = 3.0


class ModuleGrpcService:
    """gRPC adapter layer used by Tkinter view-models."""

    def __init__(self) -> None:
        self._target = DEFAULT_GRPC_TARGET
        self._channel = grpc.insecure_channel(self._target)
        self._stub = pb2_grpc.MachineControlStub(self._channel)
        self._connected = False
        self._axis_store: dict[str, GantryAxisState] = {}
        self._selected_module = ""
        self.refresh_status()

    def notify_module_selected(self, module_key: str) -> None:
        self._selected_module = module_key

    def is_connected(self) -> bool:
        return self._connected

    def _rpc_error_message(self, exc: grpc.RpcError) -> str:
        code = exc.code().name if hasattr(exc, "code") else "RPC_ERROR"
        details = exc.details() if hasattr(exc, "details") else str(exc)
        return f"{code}: {details}"

    def _set_axis_error(self, axis_name: str, message: str, fault_code: int | None = None) -> None:
        axis = self.get_or_create_axis(axis_name)
        axis.servo_error_message = message
        if fault_code is not None:
            axis.fault_code = fault_code

    def _sync_axis_status(self, status: pb2.MachineStatus) -> None:
        seen_axes: set[str] = set()
        for axis_status in status.gantry.axes:
            axis = self.get_or_create_axis(axis_status.axis_name)
            axis.position_mm = axis_status.pos_mm
            axis.velocity_mm_s = axis_status.vel_mm_s
            axis.is_homed = axis_status.homed
            axis.fault_code = axis_status.fault_code
            axis.servo_enabled = axis_status.servo_enabled
            axis.is_move_complete = axis_status.move_complete
            axis.servo_error_message = axis_status.error_message
            if axis_status.move_complete or not axis_status.servo_enabled:
                axis.is_jogging = False
            seen_axes.add(axis.axis_name)

        for axis_name, axis in self._axis_store.items():
            if axis_name not in seen_axes:
                axis.velocity_mm_s = 0.0
                axis.is_jogging = False

    def refresh_status(self) -> bool:
        try:
            status = self._stub.GetStatus(Empty(), timeout=RPC_TIMEOUT_S)
        except grpc.RpcError:
            self._connected = False
            return False

        self._connected = bool(status.comms.connected)
        self._sync_axis_status(status)
        return self._connected

    def _send_command(self, request: pb2.CommandRequest) -> pb2.CommandReply:
        reply = self._stub.SendCommand(request, timeout=RPC_TIMEOUT_S)
        self._connected = True
        self.refresh_status()
        return reply

    def _send_axis_control(self, unit: int, axis_name: str) -> pb2.CommandReply | None:
        request = pb2.CommandRequest(
            command_id=str(uuid.uuid4()),
            axis_control_cmd=pb2.AxisControlCMD(unit=unit, target_axis=axis_name),
        )
        try:
            reply = self._send_command(request)
        except grpc.RpcError as exc:
            self._connected = False
            self._set_axis_error(axis_name, self._rpc_error_message(exc), fault_code=1)
            return None

        if not reply.ok:
            self._set_axis_error(axis_name, reply.error_message or "Command failed", fault_code=1)
        return reply

    def _send_axis_motion(
        self,
        axis_name: str,
        unit: int,
        *,
        pos_mm: float = 0.0,
        delta_mm: float = 0.0,
        vel_mm_s: float = 0.0,
        acc_mm_s2: float = 0.0,
    ) -> pb2.CommandReply | None:
        request = pb2.CommandRequest(
            command_id=str(uuid.uuid4()),
            axis_motion_cmd=pb2.AxisMotionCMD(
                unit=unit,
                target_axis=axis_name,
                pos_mm=pos_mm,
                delta_mm=delta_mm,
                vel_mm_s=vel_mm_s,
                acc_mm_s2=acc_mm_s2,
            ),
        )
        try:
            reply = self._send_command(request)
        except grpc.RpcError as exc:
            self._connected = False
            self._set_axis_error(axis_name, self._rpc_error_message(exc), fault_code=1)
            return None

        if not reply.ok:
            self._set_axis_error(axis_name, reply.error_message or "Command failed", fault_code=1)
        return reply

    def get_or_create_axis(self, axis_name: str) -> GantryAxisState:
        if axis_name not in self._axis_store:
            self._axis_store[axis_name] = GantryAxisState(axis_name=axis_name)
        return self._axis_store[axis_name]

    def toggle_servo(self, axis_name: str) -> bool:
        axis = self.get_or_create_axis(axis_name)
        unit = pb2.AxisControlCMD.SERVO_OFF if axis.servo_enabled else pb2.AxisControlCMD.SERVO_ON
        reply = self._send_axis_control(unit, axis_name)
        if reply and reply.ok:
            self.refresh_status()
        return self.get_or_create_axis(axis_name).servo_enabled

    def home_axis(self, axis_name: str) -> None:
        self._send_axis_control(pb2.AxisControlCMD.HOME_AXIS, axis_name)

    def stop_axis(self, axis_name: str) -> None:
        axis = self.get_or_create_axis(axis_name)
        axis.is_jogging = False
        self._send_axis_control(pb2.AxisControlCMD.STOP_AXIS, axis_name)

    def reset_fault(self, axis_name: str) -> None:
        self._send_axis_control(pb2.AxisControlCMD.RESET_AXIS_FAULT, axis_name)

    def submit_move(
        self,
        axis_name: str,
        is_absolute: bool,
        position_mm: float,
        velocity_mm_s: float,
        accel_mm_s2: float,
    ) -> None:
        if is_absolute:
            self._send_axis_motion(
                axis_name,
                pb2.AxisMotionCMD.MOVE_ABS,
                pos_mm=position_mm,
                vel_mm_s=velocity_mm_s,
                acc_mm_s2=accel_mm_s2,
            )
        else:
            self._send_axis_motion(
                axis_name,
                pb2.AxisMotionCMD.MOVE_REL,
                delta_mm=position_mm,
                vel_mm_s=velocity_mm_s,
                acc_mm_s2=accel_mm_s2,
            )

    def jog_start(self, axis_name: str, direction: int, velocity_mm_s: float) -> None:
        axis = self.get_or_create_axis(axis_name)
        unit = pb2.AxisMotionCMD.JOG_POS if direction >= 0 else pb2.AxisMotionCMD.JOG_NEG
        axis.is_jogging = True
        axis.is_move_complete = False
        self._send_axis_motion(
            axis_name,
            unit,
            vel_mm_s=abs(velocity_mm_s),
        )

    def get_gantry_snapshot(self) -> dict[str, dict[str, bool]]:
        self.refresh_status()
        snapshot: dict[str, dict[str, bool]] = {}
        for key, cfg in GANTRY_REGISTRY.items():
            axes = [self.get_or_create_axis(name) for name in cfg.axis_names]
            has_fault = any(a.fault_code != 0 for a in axes)
            is_ready = all(a.servo_enabled for a in axes) and not has_fault
            is_busy = any(a.is_jogging or not a.is_move_complete for a in axes)
            snapshot[key] = {
                "is_ready": is_ready,
                "has_fault": has_fault,
                "is_safety_ok": True,
                "is_busy": is_busy,
            }
        return snapshot

    def simulate_status_tick(self) -> None:
        self.refresh_status()
