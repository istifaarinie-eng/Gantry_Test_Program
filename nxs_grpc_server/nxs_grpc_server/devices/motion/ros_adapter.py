"""ROS2 transport adapter for the motion device module."""

from __future__ import annotations

import math
import threading
import time

from rcl_interfaces.msg import Parameter, ParameterType, ParameterValue
from rcl_interfaces.srv import SetParameters
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64, String
from std_srvs.srv import Trigger

from nxs_grpc_server.core.event_bus import EventBus
from nxs_grpc_server.devices.motion.status import MotionStatusModel
from nxs_grpc_server.generated import gRPC_Contract_v1_pb2 as pb2
from nxs_grpc_server.grpc_essentials import (
    AXIS_CONFIG,
    COUNTS_PER_MM,
    GANTRY_NODE_NAME,
    PARAM_SET_TIMEOUT,
    SERVICE_CALL_TIMEOUT,
)


class MotionRosAdapter:
    """Owns ROS publishers, subscribers, and service clients for motion."""

    def __init__(self, node, model: MotionStatusModel, event_bus: EventBus):
        self._node = node
        self._model = model
        self._event_bus = event_bus

        self._svc_clients: dict[str, object] = {}
        for _, cfg in AXIS_CONFIG.items():
            gantry = cfg["gantry"]
            label = cfg["label"]
            for svc in ("enable", "disable", "stop", "clear_fault", "home"):
                topic = f"/{gantry}/axis{label}/{svc}"
                self._svc_clients[topic] = self._node.create_client(Trigger, topic)

        self._param_svc = self._node.create_client(
            SetParameters,
            f"/{GANTRY_NODE_NAME}/set_parameters",
        )

        self._pub_abs: dict[str, object] = {}
        self._pub_rel: dict[str, object] = {}
        for axis_name, cfg in AXIS_CONFIG.items():
            gantry = cfg["gantry"]
            label = cfg["label"]
            self._pub_abs[axis_name] = self._node.create_publisher(
                Float64, f"/{gantry}/axis{label}/target_position", 10
            )
            self._pub_rel[axis_name] = self._node.create_publisher(
                Float64, f"/{gantry}/axis{label}/relative_move", 10
            )

        self._state_sub = self._node.create_subscription(
            JointState,
            f"/{AXIS_CONFIG['LF_X']['gantry']}/state",
            self._on_gantry_state,
            10,
        )

        self._error_subs = []
        for axis_name, cfg in AXIS_CONFIG.items():
            self._error_subs.append(
                self._node.create_subscription(
                    String,
                    f"/{cfg['gantry']}/axis{cfg['label']}/error_text",
                    lambda msg, an=axis_name: self._on_axis_error(msg, an),
                    10,
                )
            )

        self._node.get_logger().info("MotionRosAdapter initialised")

    def _on_axis_error(self, msg: String, axis_name: str):
        """Update axis error text from controller feedback."""

        axis = self._model.get_axis(axis_name)
        if axis is not None:
            with axis._lock:
                if msg.data or not axis.error_message or "state=" in axis.error_message:
                    axis.error_message = msg.data

    def _check_axis_transitions(self, axis, prev_code: float, new_code: float):
        """Detect motion transitions and publish events for gRPC streaming."""

        if math.isnan(prev_code) or math.isnan(new_code):
            return

        if prev_code == 1.0 and new_code == 2.0:
            self._event_bus.publish(
                pb2.MachineEvent(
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
                )
            )
            self._node.get_logger().info(
                f"[FB] {axis.name} DONE - pos={axis.pos_mm:.3f} mm"
            )

        if new_code == -1.0 and prev_code != -1.0:
            self._event_bus.publish(
                pb2.MachineEvent(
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
                )
            )
            self._node.get_logger().warn(
                f"[FB] {axis.name} FAULT - {axis.error_message}"
            )

        if prev_code == -1.0 and new_code not in (-1.0, -2.0) and not math.isnan(new_code):
            self._event_bus.publish(
                pb2.MachineEvent(
                    type=pb2.EVT_ALARM_CLEARED,
                    timestamp_ms=int(time.time() * 1000),
                    alarm_cleared=pb2.AlarmRef(code=200, source=axis.name),
                )
            )
            self._node.get_logger().info(f"[FB] {axis.name} fault cleared")

    def _update_machine_state(self):
        """Derive machine state from all motion axis feedback codes."""

        codes = [axis._state_code for axis in self._model.axes.values()]
        any_faulted = any(code == -1.0 for code in codes if not math.isnan(code))
        any_moving = any(code == 1.0 for code in codes if not math.isnan(code))

        with self._model._lock:
            prev_state = self._model.state
            if any_faulted:
                new_state = pb2.MACHINE_STATE_FAULT
            elif any_moving:
                new_state = pb2.MACHINE_STATE_RUNNING
            elif prev_state in (pb2.MACHINE_STATE_RUNNING, pb2.MACHINE_STATE_FAULT):
                new_state = pb2.MACHINE_STATE_IDLE
            else:
                new_state = prev_state
            self._model.state = new_state

        if new_state != prev_state:
            self._event_bus.publish(
                pb2.MachineEvent(
                    type=pb2.EVT_STATE_CHANGED,
                    timestamp_ms=int(time.time() * 1000),
                    state_changed=pb2.MachineSnapshot(
                        state=new_state,
                        mode=self._model.mode,
                        interlocks_ok=self._model.interlocks_ok,
                    ),
                )
            )
            self._node.get_logger().info(
                f"[MACHINE] state "
                f"{pb2.MachineState.Name(prev_state)} -> "
                f"{pb2.MachineState.Name(new_state)}"
            )

    def _on_gantry_state(self, msg: JointState):
        """Update motion state cache from the controller JointState message."""

        name_to_pos = dict(zip(msg.name, msg.position))
        name_to_vel = dict(zip(msg.name, msg.velocity))
        name_to_effort = dict(zip(msg.name, msg.effort)) if msg.effort else {}

        for axis_name, cfg in AXIS_CONFIG.items():
            joint_name = cfg["joint_name"]
            axis = self._model.get_axis(axis_name)
            if axis is not None:
                pos = name_to_pos.get(joint_name, axis.pos_mm)
                vel = name_to_vel.get(joint_name, axis.vel_mm_s)
                state_code = name_to_effort.get(joint_name, float("nan"))
                prev_code = axis._state_code
                axis.update_from_joint_state(pos, vel, state_code)
                self._check_axis_transitions(axis, prev_code, state_code)

        self._update_machine_state()

    def call_trigger(self, service_path: str) -> tuple[bool, str]:
        """Call a Trigger service synchronously from any thread."""

        client = self._svc_clients.get(service_path)
        if client is None:
            return False, f"No client registered for '{service_path}'"

        if not client.service_is_ready():
            if not client.wait_for_service(timeout_sec=2.0):
                return False, f"Service '{service_path}' not available"

        event = threading.Event()
        result_holder = [None, None]

        def done(future):
            try:
                result_holder[0] = future.result()
            except Exception as exc:
                result_holder[1] = str(exc)
            event.set()

        future = client.call_async(Trigger.Request())
        future.add_done_callback(done)

        if not event.wait(timeout=SERVICE_CALL_TIMEOUT):
            return (
                False,
                f"Service '{service_path}' timed out after {SERVICE_CALL_TIMEOUT}s",
            )

        if result_holder[1]:
            return False, result_holder[1]

        response = result_holder[0]
        self._node.get_logger().info(
            f"[SVC] {service_path} -> success={response.success}  "
            f"msg='{response.message}'"
        )
        if not response.success:
            return False, response.message
        return True, ""

    def publish_abs_move(self, axis_name: str, pos_mm: float):
        message = Float64()
        message.data = pos_mm
        self._pub_abs[axis_name].publish(message)
        self._node.get_logger().info(
            f"[PUB] {self._pub_abs[axis_name].topic} <- {pos_mm:.3f} mm"
        )

    def publish_rel_move(self, axis_name: str, delta_mm: float):
        message = Float64()
        message.data = delta_mm
        self._pub_rel[axis_name].publish(message)
        self._node.get_logger().info(
            f"[PUB] {self._pub_rel[axis_name].topic} <- {delta_mm:+.3f} mm"
        )

    def call_clear_faults(self) -> tuple[bool, str]:
        """Call the per-axis clear_fault service for every configured axis."""

        errors = []
        for axis_name, cfg in AXIS_CONFIG.items():
            topic = f"/{cfg['gantry']}/axis{cfg['label']}/clear_fault"
            ok, err = self.call_trigger(topic)
            if not ok:
                errors.append(f"{axis_name}: {err}")
        if errors:
            return False, " | ".join(errors)
        return True, ""

    def set_jog_param(self, param_name: str, vel_counts: float) -> tuple[bool, str]:
        """Set the motion controller jog velocity parameter."""

        if not self._param_svc.service_is_ready():
            if not self._param_svc.wait_for_service(timeout_sec=2.0):
                return (
                    False,
                    f"Parameter service '/{GANTRY_NODE_NAME}/set_parameters' "
                    f"not available",
                )

        param_value = ParameterValue()
        param_value.type = ParameterType.PARAMETER_DOUBLE
        param_value.double_value = vel_counts

        param = Parameter()
        param.name = param_name
        param.value = param_value

        request = SetParameters.Request()
        request.parameters = [param]

        event = threading.Event()
        result_holder = [None, None]

        def done(future):
            try:
                result_holder[0] = future.result()
            except Exception as exc:
                result_holder[1] = str(exc)
            event.set()

        future = self._param_svc.call_async(request)
        future.add_done_callback(done)

        if not event.wait(timeout=PARAM_SET_TIMEOUT):
            return False, f"Parameter set '{param_name}' timed out"

        if result_holder[1]:
            return False, result_holder[1]

        results = result_holder[0].results
        if results and not results[0].successful:
            return False, f"Param set rejected: {results[0].reason}"

        self._node.get_logger().info(
            f"[PARAM] {param_name} = {vel_counts:.1f} counts/s "
            f"({vel_counts / COUNTS_PER_MM:.2f} mm/s)"
        )
        return True, ""
