"""
NXS gRPC Machine Control Server — ROS2 Jazzy Node
===================================================
Bridges WPF gRPC commands → TP_gantry_controller_node (GantryController4GNode).

Physical setup (testing, bare motors, no load/gear):
  RMP Axis 0 → gantry0/axisX  (gRPC axis "LF_X")
  RMP Axis 1 → gantry0/axisY  (gRPC axis "LF_Y")

COUNTS_PER_MM = 750  (same value as TP_gantry_controller_node.py)
  Note: with no mechanical load this is only used for jog velocity conversion.
  MOVE_ABS / MOVE_REL are sent in mm directly to the TP node topics which
  already accept mm natively — no conversion needed there.

gRPC → ROS2 mapping:
  SERVO_ON/OFF      → /gantry0/axis{X|Y}/enable|disable  (std_srvs/Trigger)
  HOME_AXIS         → /gantry0/home                      (std_srvs/Trigger)
  STOP_AXIS         → /gantry0/axis{X|Y}/stop            (std_srvs/Trigger)
  RESET_AXIS_FAULT  → /gantry0/axis{X|Y}/clear_fault     (std_srvs/Trigger)
  MOVE_ABS          → /gantry0/axis{X|Y}/target_position (std_msgs/Float64, mm)
  MOVE_REL          → /gantry0/axis{X|Y}/relative_move   (std_msgs/Float64, mm)
  JOG_POS/NEG       → /gantry_controller_4g/set_parameters (jog_gantry0_{X|Y}_vel)
  GetStatus pos/vel ← /gantry0/state                     (sensor_msgs/JointState, mm)

Server address: 0.0.0.0:50051  (this Linux PC — detected at runtime)
WPF client    : connects from Windows to <this-PC-IP>:50051

Usage:
  ros2 run nxs_grpc_server machine_control_server
"""

import math
import time
import threading
import uuid
import socket

import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64, String
from std_srvs.srv import Trigger
from sensor_msgs.msg import JointState
from rcl_interfaces.srv import SetParameters
from rcl_interfaces.msg import Parameter, ParameterValue, ParameterType

import grpc
from concurrent import futures

# Generated stubs — produced by step 4 of ros2_grpc_server_instructions.md
# (run: python3 -m grpc_tools.protoc ... inside this package)
import robot_pb2 as pb2
import robot_pb2_grpc as pb2_grpc

# ─────────────────────────── Constants ───────────────────────────────────────

# Declaration 

GRPC_PORT            = 50051
HEARTBEAT_INTERVAL_S = 3.0         # must be < WPF HeartbeatTimeoutSeconds (10 s)
ACTIVE_AXES          = ["LF_X", "LF_Y"]

# Mechanical: same as TP_gantry_controller_node.py
# For bare motor testing this factor only matters for jog velocity conversion.
COUNTS_PER_MM = 750                # counts per mm (10000 counts/rev ÷ 13.33 mm/rev)

# Gantry node (TP_gantry_controller_node) ROS2 node name — used for param service
GANTRY_NODE_NAME = "gantry_controller_4g"

# Per-axis configuration — maps gRPC axis name → ROS2 gantry interface names
AXIS_CONFIG = {
    "LF_X": {
        "gantry":     "gantry0",
        "label":      "X",           # used in topic/service paths
        "jog_param":  "jog_gantry0_X_vel",
        "joint_name": "gantry0_X",   # key in JointState feedback
    },
    "LF_Y": {
        "gantry":     "gantry0",
        "label":      "Y",
        "jog_param":  "jog_gantry0_Y_vel",
        "joint_name": "gantry0_Y",
    },
}

SERVICE_CALL_TIMEOUT  = 8.0   # seconds — max wait for a Trigger service response
PARAM_SET_TIMEOUT     = 3.0   # seconds — max wait for parameter set response
GET_STATUS_LOG_PERIOD = 10.0  # seconds — GetStatus is polled often; only log every N s


# ─────────────────────────── Axis State Cache ────────────────────────────────

class AxisState:
    """In-memory state cache per axis, updated from /gantry0/state subscription."""

    def __init__(self, name: str):
        self.name          = name
        self.servo_on      = False   # tracked locally AND reconciled with JointState effort
        self.homed         = False   # tracked locally
        self.pos_mm        = 0.0     # updated from JointState
        self.vel_mm_s      = 0.0     # updated from JointState
        self.fault_code    = 0       # 1 = faulted, 0 = ok
        self.servo_enabled = False   # proto field 6: drive powered and enabled
        self.move_complete = True    # proto field 7: last move finished (True when IDLE)
        self.error_message = ""      # proto field 8: human-readable status text
        self._state_code      = float('nan')  # current effort code from controller
        self._prev_state_code = float('nan')  # previous effort code (transition detection)
        self._lock            = threading.Lock()

    def update_from_joint_state(self, pos_mm: float, vel_mm_s: float,
                                state_code: float = float('nan')):
        """
        Update in-memory state from JointState feedback.

        Effort codes from controller node (AOI/FB encoding):
          -2.0  DISABLED   Amp off, no fault
          -1.0  FAULT      Hardware fault  (latched)
           0.0  ENABLED    Amp on, ready  (no pending Done)
           1.0  MOVING     Motion in progress
           2.0  DONE       Last motion complete (Done latch set)
           nan  UNAVAIL    Axis not initialised
        """
        with self._lock:
            self.pos_mm           = pos_mm
            self.vel_mm_s         = vel_mm_s
            self._prev_state_code = self._state_code
            self._state_code      = state_code
            if math.isnan(state_code):
                return
            if state_code == -2.0:          # DISABLED (amp off, no fault)
                self.fault_code    = 0
                self.servo_on      = False
                self.servo_enabled = False
                self.move_complete = True   # not moving
                self.error_message = "Servo disabled. Send SERVO_ON to enable."
            elif state_code == -1.0:        # FAULT (latched)
                self.fault_code    = 1
                self.servo_on      = False
                self.servo_enabled = False
                self.move_complete = False
                if not self.error_message:
                    self.error_message = (
                        "Axis faulted. "
                        "Send RESET_AXIS_FAULT then SERVO_ON to recover."
                    )
            elif state_code == 1.0:         # MOVING
                self.fault_code    = 0
                self.servo_on      = True
                self.servo_enabled = True
                self.move_complete = False
                self.error_message = ""
            elif state_code == 2.0:         # DONE (latched by controller node)
                self.fault_code    = 0
                self.servo_on      = True
                self.servo_enabled = True
                self.move_complete = True
                self.error_message = ""
            else:                           # 0.0 = ENABLED (idle, ready)
                self.fault_code    = 0
                self.servo_on      = True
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


# ─────────────────────────── Machine State Model ───────────────────────────── test title

class MachineStateModel:
    """Top-level machine state; axes updated by /gantry0/state subscription."""

    def __init__(self):
        self._lock  = threading.Lock()
        self.state  = pb2.MACHINE_STATE_IDLE
        self.mode   = pb2.MACHINE_MODE_MANUAL
        self.interlocks_ok = True

        self.axes   = {name: AxisState(name) for name in ACTIVE_AXES}

        # Event queue for SubscribeEvents streaming
        self._event_queue: list[pb2.MachineEvent] = []
        self._event_lock  = threading.Lock()

    def get_axis(self, name: str):
        return self.axes.get(name)

    def push_event(self, event: pb2.MachineEvent):
        with self._event_lock:
            self._event_queue.append(event)

    def drain_events(self) -> list[pb2.MachineEvent]:
        with self._event_lock:
            evts, self._event_queue = list(self._event_queue), []
            return evts

    def make_status(self) -> pb2.MachineStatus:
        with self._lock:
            axis_statuses = [ax.to_proto() for ax in self.axes.values()]

            # Derive GantryState from per-axis state_code:
            #   any fault (-1) → GANTRY_STATE_FAULT
            #   any moving (1) → GANTRY_STATE_MOVING
            #   else            → GANTRY_STATE_IDLE
            state_codes = [ax._state_code for ax in self.axes.values()]
            # -2.0 = DISABLED (amp off) is not a hardware fault; only -1.0 = FAULT
            if any(c == -1.0 for c in state_codes if not math.isnan(c)):
                gantry_state = pb2.GANTRY_STATE_FAULT
            elif any(c == 1.0 for c in state_codes if not math.isnan(c)):
                gantry_state = pb2.GANTRY_STATE_MOVING
            else:
                gantry_state = pb2.GANTRY_STATE_IDLE

            any_fault     = any(ax.fault_code != 0 for ax in self.axes.values())
            gantry_fault  = pb2.GANTRY_FAULT_ERROR if any_fault else pb2.GANTRY_FAULT_NONE

            # Escalate machine state to FAULT when any axis is faulted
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
                        pb2.ServiceHealth(service_name="grpc",   ok=True),
                    ],
                ),
            )


# ─────────────────────────── gRPC Servicer ───────────────────────────────────

class MachineControlServicer(pb2_grpc.MachineControlServicer):

    def __init__(self, model: MachineStateModel, node: "GrpcServerNode"):
        self._model         = model
        self._node          = node
        self._hb_seq        = 0
        self._last_status_log = 0.0   # throttle GetStatus logs

    # ── SendCommand ──────────────────────────────────────────────────────────

    def SendCommand(self, request: pb2.CommandRequest, context) -> pb2.CommandReply:
        cmd_id       = request.command_id or str(uuid.uuid4())
        payload_case = request.WhichOneof("command_payload")
        peer         = context.peer() if context else "unknown"

        self._node.get_logger().info(
            f"[RX] SendCommand  peer={peer}  id={cmd_id}  type={payload_case}"
        )

        try:
            ok, err = self._dispatch(payload_case, request)
        except Exception as exc:
            self._node.get_logger().error(f"[SendCommand] exception: {exc}")
            ok, err = False, str(exc)

        reply = pb2.CommandReply(
            command_id=cmd_id,
            ok=ok,
            error_message=err,
            current_state=self._model.state,
        )
        status_name = pb2.MachineState.Name(self._model.state)
        if ok:
            self._node.get_logger().info(
                f"[TX] CommandReply  id={cmd_id}  ok=True  "
                f"machine_state={status_name}"
            )
        else:
            self._node.get_logger().warn(
                f"[TX] CommandReply  id={cmd_id}  ok=False  "
                f"error='{err}'  machine_state={status_name}"
            )
        return reply

    def _dispatch(self, case, req: pb2.CommandRequest):
        if case == "axis_control_cmd":
            return self._handle_axis_control(req.axis_control_cmd)
        if case == "axis_motion_cmd":
            return self._handle_axis_motion(req.axis_motion_cmd)
        if case == "machine_cmd":
            return self._handle_machine(req.machine_cmd)
        return True, ""

    # ── AxisControlCMD ────────────────────────────────────────────────────────

    def _handle_axis_control(self, cmd: pb2.AxisControlCMD):
        axis = self._model.get_axis(cmd.target_axis)
        if axis is None:
            return False, (
                f"Unknown axis: '{cmd.target_axis}'. "
                f"Active axes: {ACTIVE_AXES}"
            )

        cfg  = AXIS_CONFIG[cmd.target_axis]
        unit = cmd.unit

        if unit == pb2.AxisControlCMD.SERVO_ON:
            ok, err = self._node.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/enable"
            )
            if ok:
                axis.servo_on      = True
                axis.servo_enabled = True
                axis.error_message = ""
                self._node.get_logger().info(
                    f"[AxisControl] SERVO_ON → {axis.name}"
                )
            else:
                axis.error_message = f"SERVO_ON failed: {err}"
            return ok, err

        if unit == pb2.AxisControlCMD.SERVO_OFF:
            ok, err = self._node.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/disable"
            )
            if ok:
                axis.servo_on      = False
                axis.servo_enabled = False
                axis.move_complete = True
                axis.error_message = ""
                self._node.get_logger().info(
                    f"[AxisControl] SERVO_OFF → {axis.name}"
                )
            return ok, err

        if unit == pb2.AxisControlCMD.HOME_AXIS:
            if not axis.servo_on:
                return False, (
                    f"Servo is OFF for {axis.name}. "
                    f"Enable servo before homing."
                )
            # /gantry0/home homes ALL axes (Z→Y→X); target_axis is advisory only
            self._node.get_logger().info(
                f"[AxisControl] HOME_AXIS requested for {axis.name} — "
                f"homing all axes on {cfg['gantry']} (Z→Y→X order)"
            )
            # Set Busy=True (move_complete=False) for all axes during homing
            for ax_state in self._model.axes.values():
                ax_state.move_complete = False
            ok, err = self._node.call_trigger(f"/{cfg['gantry']}/home")
            if ok:
                # Mark both axes homed since the service homes the whole gantry
                for ax_state in self._model.axes.values():
                    ax_state.homed         = True
                    ax_state.move_complete = True
                self._node.get_logger().info(
                    f"[AxisControl] HOME_AXIS → {axis.name} complete"
                )
            else:
                for ax_state in self._model.axes.values():
                    ax_state.error_message = f"Home failed: {err}"
            return ok, err

        if unit == pb2.AxisControlCMD.STOP_AXIS:
            # Also zero any active jog
            self._node.set_jog_param(cfg["jog_param"], 0.0)
            ok, err = self._node.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/stop"
            )
            if ok:
                # Done bit: axis stopped — motion is no longer pending
                axis.move_complete = True
                axis.error_message = ""
                self._node.get_logger().info(
                    f"[AxisControl] STOP_AXIS → {axis.name}"
                )
            return ok, err

        if unit == pb2.AxisControlCMD.RESET_AXIS_FAULT:
            ok, err = self._node.call_trigger(
                f"/{cfg['gantry']}/axis{cfg['label']}/clear_fault"
            )
            if ok:
                axis.fault_code    = 0
                axis.error_message = ""
                self._node.get_logger().info(
                    f"[AxisControl] RESET_FAULT → {axis.name}"
                )
            else:
                axis.error_message = f"RESET_FAULT failed: {err}"
            return ok, err

        return False, f"Unknown AxisControlCMD unit: {unit}"

    # ── AxisMotionCMD ─────────────────────────────────────────────────────────

    def _handle_axis_motion(self, cmd: pb2.AxisMotionCMD):
        axis = self._model.get_axis(cmd.target_axis)
        if axis is None:
            return False, (
                f"Unknown axis: '{cmd.target_axis}'. "
                f"Active axes: {ACTIVE_AXES}"
            )

        if not axis.servo_on:
            return False, (
                f"Servo is OFF for {axis.name}. "
                f"Enable servo before moving."
            )

        if axis.fault_code != 0:
            msg = (
                f"Axis {axis.name} has an active fault (fault_code={axis.fault_code}). "
                f"Send RESET_AXIS_FAULT then SERVO_ON before moving."
            )
            axis.error_message = msg
            return False, msg

        cfg  = AXIS_CONFIG[cmd.target_axis]
        unit = cmd.unit

        if unit == pb2.AxisMotionCMD.MOVE_ABS:
            self._node.get_logger().info(
                f"[AxisMotion] MOVE_ABS → {axis.name}  "
                f"pos={cmd.pos_mm:.3f} mm  vel={cmd.vel_mm_s:.1f} mm/s"
            )
            # TP node topic accepts mm directly
            # move_complete goes False immediately; will recover to True when
            # controller node reports IDLE in the JointState effort field
            axis.move_complete = False
            axis.error_message = ""
            self._node.publish_abs_move(cmd.target_axis, cmd.pos_mm)
            return True, ""

        if unit == pb2.AxisMotionCMD.MOVE_REL:
            self._node.get_logger().info(
                f"[AxisMotion] MOVE_REL → {axis.name}  "
                f"delta={cmd.delta_mm:+.3f} mm  vel={cmd.vel_mm_s:.1f} mm/s"
            )
            axis.move_complete = False
            axis.error_message = ""
            self._node.publish_rel_move(cmd.target_axis, cmd.delta_mm)
            return True, ""

        if unit == pb2.AxisMotionCMD.JOG_POS:
            vel_counts = cmd.vel_mm_s * COUNTS_PER_MM
            self._node.get_logger().info(
                f"[AxisMotion] JOG_POS → {axis.name}  "
                f"vel={cmd.vel_mm_s:.1f} mm/s ({vel_counts:.0f} counts/s)"
            )
            ok, err = self._node.set_jog_param(cfg["jog_param"], +vel_counts)
            return ok, err

        if unit == pb2.AxisMotionCMD.JOG_NEG:
            vel_counts = cmd.vel_mm_s * COUNTS_PER_MM
            self._node.get_logger().info(
                f"[AxisMotion] JOG_NEG → {axis.name}  "
                f"vel={cmd.vel_mm_s:.1f} mm/s ({vel_counts:.0f} counts/s)"
            )
            ok, err = self._node.set_jog_param(cfg["jog_param"], -vel_counts)
            return ok, err

        return False, f"Unknown AxisMotionCMD unit: {unit}"

    # ── MachineCMD ────────────────────────────────────────────────────────────

    def _handle_machine(self, cmd: pb2.MachineCMD):
        unit = cmd.unit
        self._node.get_logger().info(f"[MachineCMD] unit={unit}")

        if unit == pb2.MachineCMD.INITIALIZE:
            self._model.state = pb2.MACHINE_STATE_INIT
        elif unit == pb2.MachineCMD.START:
            self._model.state = pb2.MACHINE_STATE_RUNNING
        elif unit in (pb2.MachineCMD.STOP, pb2.MachineCMD.RESET,
                      pb2.MachineCMD.CLEAR_ALARMS):
            self._model.state = pb2.MACHINE_STATE_IDLE

        self._push_state_changed_event()
        return True, ""

    def _push_state_changed_event(self):
        evt = pb2.MachineEvent(
            type=pb2.EVT_STATE_CHANGED,
            timestamp_ms=int(time.time() * 1000),
            state_changed=pb2.MachineSnapshot(
                state=self._model.state,
                mode=self._model.mode,
                interlocks_ok=self._model.interlocks_ok,
            ),
        )
        self._model.push_event(evt)

    # ── GetStatus ─────────────────────────────────────────────────────────────

    def GetStatus(self, request, context) -> pb2.MachineStatus:
        now = time.time()
        if now - self._last_status_log >= GET_STATUS_LOG_PERIOD:
            self._last_status_log = now
            def _ax_info(ax):
                fb_names = {-2.0: "DISABLED", -1.0: "FAULT", 0.0: "ENABLED",
                             1.0: "MOVING",   2.0: "DONE"}
                fb = fb_names.get(ax._state_code, f"code={ax._state_code}")
                s  = (
                    f"{ax.name}: fb={fb}  pos={ax.pos_mm:.2f}mm  "
                    f"vel={ax.vel_mm_s:.1f}mm/s  svo={ax.servo_enabled}  "
                    f"done={ax.move_complete}  homed={ax.homed}  fault={ax.fault_code}"
                )
                if ax.error_message:
                    s += f"  err='{ax.error_message}'"
                return s
            axes_info  = "  ||  ".join(_ax_info(ax) for ax in self._model.axes.values())
            state_name = pb2.MachineState.Name(self._model.state)
            mode_name  = pb2.MachineMode.Name(self._model.mode)
            self._node.get_logger().info(
                f"[TX] MachineStatus  state={state_name}  mode={mode_name}  "
                f"interlocks={self._model.interlocks_ok}  [{axes_info}]"
            )
        return self._model.make_status()

    # ── SubscribeEvents (server-streaming) ────────────────────────────────────

    def SubscribeEvents(self, request: pb2.SubscribeRequest, context):
        client = request.client_name or "unknown"
        peer   = context.peer() if context else "unknown"
        self._node.get_logger().info(
            f"[RX] SubscribeEvents  client='{client}'  peer={peer}  "
            f"io_events={request.include_io_events}  "
            f"motion_feedback={request.include_motion_feedback}"
        )

        last_hb = 0.0
        try:
            while context.is_active():
                now = time.time()

                # Drain queued events first
                for evt in self._model.drain_events():
                    if not context.is_active():
                        return
                    evt_type = pb2.EventType.Name(evt.type)
                    data_case = evt.WhichOneof("event_data")
                    data_str = ""
                    if data_case == "state_changed":
                        s = evt.state_changed
                        data_str = (
                            f"  state={pb2.MachineState.Name(s.state)}"
                            f"  mode={pb2.MachineMode.Name(s.mode)}"
                            f"  interlocks={s.interlocks_ok}"
                        )
                    elif data_case == "alarm_raised":
                        a = evt.alarm_raised
                        data_str = (
                            f"  code={a.code}"
                            f"  sev={pb2.Severity.Name(a.severity)}"
                            f"  msg='{a.message}'"
                        )
                    elif data_case == "alarm_cleared":
                        data_str = f"  code={evt.alarm_cleared.code}"
                    elif data_case == "io_changed":
                        io = evt.io_changed
                        data_str = f"  tag={io.tag}  val={io.value}"
                    self._node.get_logger().info(
                        f"[TX] MachineEvent  type={evt_type}{data_str}"
                    )
                    yield evt

                # Heartbeat
                if now - last_hb >= HEARTBEAT_INTERVAL_S:
                    self._hb_seq += 1
                    hb = pb2.MachineEvent(
                        type=pb2.EVT_HEARTBEAT,
                        timestamp_ms=int(now * 1000),
                        heartbeat=pb2.Heartbeat(sequence_number=self._hb_seq),
                    )
                    self._node.get_logger().debug(
                        f"[TX] MachineEvent  type=EVT_HEARTBEAT"
                        f"  seq={self._hb_seq}  client='{client}'"
                    )
                    yield hb
                    last_hb = now

                time.sleep(0.1)

        except Exception as exc:
            self._node.get_logger().warn(
                f"[SubscribeEvents] client='{client}' disconnected: {exc}"
            )
        finally:
            self._node.get_logger().info(
                f"[SubscribeEvents] client='{client}' stream ended"
            )


# ─────────────────────────── ROS2 Node ───────────────────────────────────────

class GrpcServerNode(Node):
    """
    ROS2 node that:
      1. Hosts the gRPC server (port 50051)
      2. Creates service clients → TP_gantry_controller_node
      3. Publishes motion commands to TP node topics
      4. Subscribes to /gantry0/state for position feedback
      5. Sets jog velocity parameters on the TP node
    """

    def __init__(self):
        super().__init__("machine_control_server")

        self._model  = MachineStateModel()
        self._server = None

        # ── Service clients (one per axis per operation) ──────────────────────
        # Format: key = "/gantry0/axisX/enable"  →  value = Client
        self._svc_clients: dict[str, rclpy.client.Client] = {}

        for axis_name, cfg in AXIS_CONFIG.items():
            gantry = cfg["gantry"]
            label  = cfg["label"]
            for svc in ("enable", "disable", "stop", "clear_fault"):
                topic = f"/{gantry}/axis{label}/{svc}"
                self._svc_clients[topic] = self.create_client(Trigger, topic)

        # Home service (shared for both axes — TP node homes all axes on gantry0)
        home_topic = f"/{AXIS_CONFIG['LF_X']['gantry']}/home"
        self._svc_clients[home_topic] = self.create_client(Trigger, home_topic)

        # ── Parameter service client (for jog velocity) ───────────────────────
        self._param_svc = self.create_client(
            SetParameters,
            f"/{GANTRY_NODE_NAME}/set_parameters",
        )

        # ── Publishers: absolute and relative move topics ─────────────────────
        self._pub_abs: dict[str, rclpy.publisher.Publisher] = {}
        self._pub_rel: dict[str, rclpy.publisher.Publisher] = {}

        for axis_name, cfg in AXIS_CONFIG.items():
            gantry = cfg["gantry"]
            label  = cfg["label"]
            self._pub_abs[axis_name] = self.create_publisher(
                Float64, f"/{gantry}/axis{label}/target_position", 10
            )
            self._pub_rel[axis_name] = self.create_publisher(
                Float64, f"/{gantry}/axis{label}/relative_move", 10
            )

        # ── Subscriber: position/velocity feedback ────────────────────────────
        # JointState names from TP node: ["gantry0_X", "gantry0_Y", "gantry0_Z"]
        # Position and velocity are already in mm (TP node divides by COUNTS_PER_MM)
        self._state_sub = self.create_subscription(
            JointState,
            f"/{AXIS_CONFIG['LF_X']['gantry']}/state",
            self._on_gantry_state,
            10,
        )
        # ── Subscribers: per-axis error text ────────────────────────────────────
        # Topic: /gantry0/axis{X|Y}/error_text  published by controller node
        self._error_subs = []
        for axis_name, cfg in AXIS_CONFIG.items():
            self._error_subs.append(
                self.create_subscription(
                    String,
                    f"/{cfg['gantry']}/axis{cfg['label']}/error_text",
                    lambda msg, an=axis_name: self._on_axis_error(msg, an),
                    10,
                )
            )
        self.get_logger().info("GrpcServerNode initialised")

    # ── /gantry0/axis{X|Y}/error_text callback ───────────────────────────────────

    def _on_axis_error(self, msg: String, axis_name: str):
        """Update AxisState.error_message from controller node error_text topic.
        Empty string means no error (axis is healthy).
        """
        ax = self._model.get_axis(axis_name)
        if ax is not None:
            # Only update from hardware when the gRPC layer hasn't already set
            # a command-level error (e.g. 'SERVO_ON failed').  Hardware clear
            # (empty string) always wins.
            with ax._lock:
                if msg.data or not ax.error_message or "state=" in ax.error_message:
                    ax.error_message = msg.data

    # ── Axis FB transition detector (AOI/FB event emission) ────────────────────────

    def _check_axis_transitions(self, axis, prev_code: float, new_code: float):
        """
        Detect FB state transitions and push gRPC events to SubscribeEvents stream.

        Transitions handled:
          1.0 → 2.0  MOVING → DONE       → push EVT_ALARM_RAISED (info, done)
          * → -1.0   → FAULT            → push EVT_ALARM_RAISED (error, fault)
         -1.0 → ≥0   FAULT → cleared    → push EVT_ALARM_CLEARED
        """
        if math.isnan(prev_code) or math.isnan(new_code):
            return

        # Move completed (Done rising edge: MOVING→DONE)
        if prev_code == 1.0 and new_code == 2.0:
            self._model.push_event(pb2.MachineEvent(
                type=pb2.EVT_ALARM_RAISED,
                timestamp_ms=int(time.time() * 1000),
                event_message=f"{axis.name} move complete  pos={axis.pos_mm:.3f} mm",
                alarm_raised=pb2.AlarmItem(
                    code=100,
                    severity=pb2.SEVERITY_INFO,
                    message=(
                        f"{axis.name} DONE  pos={axis.pos_mm:.3f} mm  "
                        f"vel={axis.vel_mm_s:.1f} mm/s"
                    ),
                    source=axis.name,
                    latched=False,
                ),
            ))
            self.get_logger().info(
                f"[FB] {axis.name} DONE — pos={axis.pos_mm:.3f} mm"
            )

        # Fault (any → -1.0)
        if new_code == -1.0 and prev_code != -1.0:
            self._model.push_event(pb2.MachineEvent(
                type=pb2.EVT_ALARM_RAISED,
                timestamp_ms=int(time.time() * 1000),
                event_message=f"{axis.name} FAULT",
                alarm_raised=pb2.AlarmItem(
                    code=200,
                    severity=pb2.SEVERITY_ERROR,
                    message=axis.error_message or f"{axis.name} faulted",
                    source=axis.name,
                    latched=True,
                ),
            ))
            self.get_logger().warn(
                f"[FB] {axis.name} FAULT — {axis.error_message}"
            )

        # Fault cleared (-1.0 → any non-fault)
        if prev_code == -1.0 and new_code not in (-1.0, -2.0) and not math.isnan(new_code):
            self._model.push_event(pb2.MachineEvent(
                type=pb2.EVT_ALARM_CLEARED,
                timestamp_ms=int(time.time() * 1000),
                alarm_cleared=pb2.AlarmRef(code=200, source=axis.name),
            ))
            self.get_logger().info(f"[FB] {axis.name} fault cleared")

    def _update_machine_state(self):
        """
        Derive machine-level state from all axis FB codes and push
        EVT_STATE_CHANGED when the state transitions.

        Priority: FAULT > RUNNING (any moving) > IDLE
        """
        codes = [ax._state_code for ax in self._model.axes.values()]
        any_faulted = any(c == -1.0 for c in codes if not math.isnan(c))
        any_moving  = any(c == 1.0  for c in codes if not math.isnan(c))

        with self._model._lock:
            prev_state = self._model.state
            if any_faulted:
                new_state = pb2.MACHINE_STATE_FAULT
            elif any_moving:
                new_state = pb2.MACHINE_STATE_RUNNING
            elif prev_state in (pb2.MACHINE_STATE_RUNNING,
                                pb2.MACHINE_STATE_FAULT):
                new_state = pb2.MACHINE_STATE_IDLE
            else:
                new_state = prev_state
            self._model.state = new_state

        if new_state != prev_state:
            self._model.push_event(pb2.MachineEvent(
                type=pb2.EVT_STATE_CHANGED,
                timestamp_ms=int(time.time() * 1000),
                state_changed=pb2.MachineSnapshot(
                    state=new_state,
                    mode=self._model.mode,
                    interlocks_ok=self._model.interlocks_ok,
                ),
            ))
            self.get_logger().info(
                f"[MACHINE] state "
                f"{pb2.MachineState.Name(prev_state)} → "
                f"{pb2.MachineState.Name(new_state)}"
            )

    # ── /gantry0/state callback ───────────────────────────────────────────────

    def _on_gantry_state(self, msg: JointState):
        """
        Update axis state cache from TP node JointState feedback.

        Controller node effort encoding (AOI/FB FB state machine):
          -2.0  DISABLED   Amp off, no fault
          -1.0  FAULT      Hardware fault (latched)
           0.0  ENABLED    Amp on, idle, ready
           1.0  MOVING     Motion in progress
           2.0  DONE       Last motion complete (Done latch set by controller)
           nan  UNAVAIL    Axis not initialised
        """
        name_to_pos    = dict(zip(msg.name, msg.position))
        name_to_vel    = dict(zip(msg.name, msg.velocity))
        name_to_effort = dict(zip(msg.name, msg.effort)) if msg.effort else {}

        for axis_name, cfg in AXIS_CONFIG.items():
            jn = cfg["joint_name"]
            ax = self._model.get_axis(axis_name)
            if ax is not None:
                pos        = name_to_pos.get(jn, ax.pos_mm)
                vel        = name_to_vel.get(jn, ax.vel_mm_s)
                state_code = name_to_effort.get(jn, float('nan'))
                prev_code  = ax._state_code   # save before update
                ax.update_from_joint_state(pos, vel, state_code)
                self._check_axis_transitions(ax, prev_code, state_code)

        self._update_machine_state()

    # ── Helper: call a Trigger service from a gRPC thread ────────────────────

    def call_trigger(self, service_path: str) -> tuple[bool, str]:
        """
        Call a std_srvs/Trigger service synchronously from any thread.
        Returns (success, error_message).
        """
        client = self._svc_clients.get(service_path)
        if client is None:
            return False, f"No client registered for '{service_path}'"

        if not client.service_is_ready():
            # Brief wait — TP node may still be starting
            if not client.wait_for_service(timeout_sec=2.0):
                return False, f"Service '{service_path}' not available"

        event         = threading.Event()
        result_holder = [None, None]   # [response, error_str]

        def _done(future):
            try:
                result_holder[0] = future.result()
            except Exception as exc:
                result_holder[1] = str(exc)
            event.set()

        req = Trigger.Request()
        future = client.call_async(req)
        future.add_done_callback(_done)

        if not event.wait(timeout=SERVICE_CALL_TIMEOUT):
            return False, f"Service '{service_path}' timed out after {SERVICE_CALL_TIMEOUT}s"

        if result_holder[1]:
            return False, result_holder[1]

        resp = result_holder[0]
        self.get_logger().info(
            f"[SVC] {service_path} → success={resp.success}  msg='{resp.message}'"
        )
        if not resp.success:
            return False, resp.message
        return True, ""

    # ── Helper: publish absolute move ─────────────────────────────────────────

    def publish_abs_move(self, axis_name: str, pos_mm: float):
        msg = Float64()
        msg.data = pos_mm
        self._pub_abs[axis_name].publish(msg)
        self.get_logger().info(
            f"[PUB] {self._pub_abs[axis_name].topic} ← {pos_mm:.3f} mm"
        )

    # ── Helper: publish relative move ─────────────────────────────────────────

    def publish_rel_move(self, axis_name: str, delta_mm: float):
        msg = Float64()
        msg.data = delta_mm
        self._pub_rel[axis_name].publish(msg)
        self.get_logger().info(
            f"[PUB] {self._pub_rel[axis_name].topic} ← {delta_mm:+.3f} mm"
        )

    # ── Helper: set jog velocity parameter on TP node ────────────────────────

    def set_jog_param(self, param_name: str, vel_counts: float) -> tuple[bool, str]:
        """
        Set jog_gantry0_{X|Y}_vel parameter on the gantry_controller_4g node.
        vel_counts > 0 → positive direction, < 0 → negative, 0 → stop.
        """
        if not self._param_svc.service_is_ready():
            if not self._param_svc.wait_for_service(timeout_sec=2.0):
                return False, (
                    f"Parameter service '/{GANTRY_NODE_NAME}/set_parameters' "
                    f"not available"
                )

        pv = ParameterValue()
        pv.type         = ParameterType.PARAMETER_DOUBLE
        pv.double_value = vel_counts

        p      = Parameter()
        p.name = param_name
        p.value = pv

        req              = SetParameters.Request()
        req.parameters   = [p]

        event         = threading.Event()
        result_holder = [None, None]

        def _done(future):
            try:
                result_holder[0] = future.result()
            except Exception as exc:
                result_holder[1] = str(exc)
            event.set()

        future = self._param_svc.call_async(req)
        future.add_done_callback(_done)

        if not event.wait(timeout=PARAM_SET_TIMEOUT):
            return False, f"Parameter set '{param_name}' timed out"

        if result_holder[1]:
            return False, result_holder[1]

        results = result_holder[0].results
        if results and not results[0].successful:
            return False, f"Param set rejected: {results[0].reason}"

        self.get_logger().info(
            f"[PARAM] {param_name} = {vel_counts:.1f} counts/s "
            f"({vel_counts / COUNTS_PER_MM:.2f} mm/s)"
        )
        return True, ""

    # ── gRPC server lifecycle ─────────────────────────────────────────────────

    def start_grpc_server(self):
        servicer = MachineControlServicer(self._model, self)

        self._server = grpc.server(
            futures.ThreadPoolExecutor(max_workers=10),
            options=[
                ("grpc.max_send_message_length",               4 * 1024 * 1024),
                ("grpc.max_receive_message_length",            4 * 1024 * 1024),
                ("grpc.keepalive_time_ms",                     30_000),
                ("grpc.keepalive_timeout_ms",                  10_000),
                ("grpc.keepalive_permit_without_calls",        True),
                ("grpc.http2.min_ping_interval_without_data_ms", 5_000),
            ],
        )
        pb2_grpc.add_MachineControlServicer_to_server(servicer, self._server)

        listen_addr = f"0.0.0.0:{GRPC_PORT}"
        self._server.add_insecure_port(listen_addr)
        self._server.start()

        try:
            local_ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            local_ip = "<unknown>"

        self.get_logger().info(
            f"gRPC server started  listen={listen_addr}  ip={local_ip}  "
            f"axes={ACTIVE_AXES}"
        )

    def stop_grpc_server(self):
        if self._server:
            self._server.stop(grace=2.0)
            self.get_logger().info("gRPC server stopped.")


# ─────────────────────────── Entry Point ─────────────────────────────────────

def main(args=None):
    rclpy.init(args=args)
    node = GrpcServerNode()
    node.start_grpc_server()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.stop_grpc_server()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
