"""Motion-specific state model and status snapshot builder."""

from __future__ import annotations

import math
import threading
import time

from nxs_grpc_server.generated import gRPC_Contract_v1_pb2 as pb2
from nxs_grpc_server.grpc_essentials import ACTIVE_AXES


class AxisState:
    """In-memory state cache per axis, updated from controller feedback."""

    def __init__(self, name: str):
        self.name = name
        self.servo_on = False
        self.homed = False
        self.pos_mm = 0.0
        self.vel_mm_s = 0.0
        self.fault_code = 0
        self.servo_enabled = False
        self.move_complete = True
        self.error_message = ""
        self._state_code = float("nan")
        self._prev_state_code = float("nan")
        self._lock = threading.Lock()

    def update_from_joint_state(
        self,
        pos_mm: float,
        vel_mm_s: float,
        state_code: float = float("nan"),
    ):
        """Update motion state using the controller JointState feedback."""

        with self._lock:
            self.pos_mm = pos_mm
            self.vel_mm_s = vel_mm_s
            self._prev_state_code = self._state_code
            self._state_code = state_code
            if math.isnan(state_code):
                return
            if state_code == -2.0:
                self.fault_code = 0
                self.servo_on = False
                self.servo_enabled = False
                self.move_complete = True
                self.error_message = "Servo disabled. Send SERVO_ON to enable."
            elif state_code == -1.0:
                self.fault_code = 1
                self.servo_on = False
                self.servo_enabled = False
                self.move_complete = False
                if not self.error_message:
                    self.error_message = (
                        "Axis faulted. "
                        "Send RESET_AXIS_FAULT then SERVO_ON to recover."
                    )
            elif state_code == 1.0:
                self.fault_code = 0
                self.servo_on = True
                self.servo_enabled = True
                self.move_complete = False
                self.error_message = ""
            elif state_code == 2.0:
                self.fault_code = 0
                self.servo_on = True
                self.servo_enabled = True
                self.move_complete = True
                self.error_message = ""
            else:
                self.fault_code = 0
                self.servo_on = True
                self.servo_enabled = True
                self.move_complete = True
                self.error_message = ""

    def to_proto(self) -> pb2.AxisStatus:
        with self._lock:
            return pb2.AxisStatus(
                axis_name=self.name,
                pos_mm=self.pos_mm,
                vel_mm_s=self.vel_mm_s,
                homed=self.homed,
                fault_code=self.fault_code,
                servo_enabled=self.servo_enabled,
                move_complete=self.move_complete,
                error_message=self.error_message,
            )


class MotionStatusModel:
    """Top-level motion state reflected into the machine status response."""

    def __init__(self):
        self._lock = threading.Lock()
        self.state = pb2.MACHINE_STATE_IDLE
        self.mode = pb2.MACHINE_MODE_MANUAL
        self.interlocks_ok = True
        self.axes = {name: AxisState(name) for name in ACTIVE_AXES}

    def get_axis(self, name: str):
        return self.axes.get(name)

    def describe_status(self) -> str:
        fb_names = {
            -2.0: "DISABLED",
            -1.0: "FAULT",
            0.0: "ENABLED",
            1.0: "MOVING",
            2.0: "DONE",
        }

        def axis_info(axis: AxisState):
            fb = fb_names.get(axis._state_code, f"code={axis._state_code}")
            info = (
                f"{axis.name}: fb={fb}  pos={axis.pos_mm:.2f}mm  "
                f"vel={axis.vel_mm_s:.1f}mm/s  svo={axis.servo_enabled}  "
                f"done={axis.move_complete}  homed={axis.homed}  "
                f"fault={axis.fault_code}"
            )
            if axis.error_message:
                info += f"  err='{axis.error_message}'"
            return info

        return "  ||  ".join(axis_info(axis) for axis in self.axes.values())

    def make_status(self) -> pb2.MachineStatus:
        with self._lock:
            axis_statuses = [axis.to_proto() for axis in self.axes.values()]
            state_codes = [axis._state_code for axis in self.axes.values()]
            if any(code == -1.0 for code in state_codes if not math.isnan(code)):
                gantry_state = pb2.GANTRY_STATE_FAULT
            elif any(code == 1.0 for code in state_codes if not math.isnan(code)):
                gantry_state = pb2.GANTRY_STATE_MOVING
            else:
                gantry_state = pb2.GANTRY_STATE_IDLE

            any_fault = any(axis.fault_code != 0 for axis in self.axes.values())
            gantry_fault = (
                pb2.GANTRY_FAULT_ERROR if any_fault else pb2.GANTRY_FAULT_NONE
            )
            machine_state = pb2.MACHINE_STATE_FAULT if any_fault else self.state

            gantry = pb2.GantryStatus(
                id=pb2.GANTRY_MAIN,
                state=gantry_state,
                interlocks_ok=self.interlocks_ok,
                fault=gantry_fault,
                axes=axis_statuses,
            )
            machine_snap = pb2.MachineSnapshot(
                state=machine_state,
                mode=self.mode,
                interlocks_ok=self.interlocks_ok,
            )
            return pb2.MachineStatus(
                timestamp_ms=int(time.time() * 1000),
                machine=machine_snap,
                safety=pb2.SafetyStatus(
                    estop_ok=True,
                    safety_ok=True,
                    doors_closed=True,
                    air_ok=True,
                    vacuum_ok=True,
                ),
                gantry=gantry,
                comms=pb2.CommStats(connected=True),
                health=pb2.SystemHealth(
                    server_ok=True,
                    services=[
                        pb2.ServiceHealth(service_name="motion", ok=True),
                        pb2.ServiceHealth(service_name="grpc", ok=True),
                    ],
                ),
            )
