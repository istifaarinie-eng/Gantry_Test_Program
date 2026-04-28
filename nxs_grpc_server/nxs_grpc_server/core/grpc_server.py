"""gRPC servicer and server builder for the modular machine control stack."""

from __future__ import annotations

import time
import uuid
from concurrent import futures

import grpc

from nxs_grpc_server.core.command_router import CommandRouter
from nxs_grpc_server.core.event_bus import EventBus
from nxs_grpc_server.core.status_registry import StatusRegistry
from nxs_grpc_server.generated import (
    gRPC_Contract_v1_pb2 as pb2,
    gRPC_Contract_v1_pb2_grpc as pb2_grpc,
)
from nxs_grpc_server.grpc_essentials import (
    GET_STATUS_LOG_PERIOD,
    GRPC_SERVER_OPTIONS,
    HEARTBEAT_INTERVAL_S,
)


class MachineControlServicer(pb2_grpc.MachineControlServicer):
    """Thin gRPC transport layer that delegates to router, status, and events."""

    def __init__(
        self,
        command_router: CommandRouter,
        status_registry: StatusRegistry,
        event_bus: EventBus,
        node,
    ):
        self._command_router = command_router
        self._status_registry = status_registry
        self._event_bus = event_bus
        self._node = node
        self._hb_seq = 0
        self._last_status_log = 0.0

    def SendCommand(self, request: pb2.CommandRequest, context) -> pb2.CommandReply:
        cmd_id = request.command_id or str(uuid.uuid4())
        payload_case = request.WhichOneof("command_payload")
        peer = context.peer() if context else "unknown"

        self._node.get_logger().info(
            f"[RX] SendCommand  peer={peer}  id={cmd_id}  type={payload_case}"
        )

        try:
            _, ok, err = self._command_router.dispatch(request, payload_case)
        except Exception as exc:
            self._node.get_logger().error(f"[SendCommand] exception: {exc}")
            ok, err = False, str(exc)

        current_status = self._status_registry.get_status()
        current_state = current_status.machine.state
        reply = pb2.CommandReply(
            command_id=cmd_id,
            ok=ok,
            error_message=err,
            current_state=current_state,
        )

        state_name = pb2.MachineState.Name(current_state)
        if ok:
            self._node.get_logger().info(
                f"[TX] CommandReply  id={cmd_id}  ok=True  machine_state={state_name}"
            )
        else:
            self._node.get_logger().warn(
                f"[TX] CommandReply  id={cmd_id}  ok=False  "
                f"error='{err}'  machine_state={state_name}"
            )
        return reply

    def GetStatus(self, request, context) -> pb2.MachineStatus:
        status = self._status_registry.get_status()
        now = time.time()
        if now - self._last_status_log >= GET_STATUS_LOG_PERIOD:
            self._last_status_log = now
            state_name = pb2.MachineState.Name(status.machine.state)
            mode_name = pb2.MachineMode.Name(status.machine.mode)
            description = self._status_registry.describe_status()
            self._node.get_logger().info(
                f"[TX] MachineStatus  state={state_name}  mode={mode_name}  "
                f"interlocks={status.machine.interlocks_ok}  [{description}]"
            )
        return status

    def SubscribeEvents(self, request: pb2.SubscribeRequest, context):
        client = request.client_name or "unknown"
        peer = context.peer() if context else "unknown"
        self._node.get_logger().info(
            f"[RX] SubscribeEvents  client='{client}'  peer={peer}  "
            f"io_events={request.include_io_events}  "
            f"motion_feedback={request.include_motion_feedback}"
        )

        last_hb = 0.0
        try:
            while context.is_active():
                now = time.time()

                for evt in self._event_bus.drain():
                    if not context.is_active():
                        return
                    evt_type = pb2.EventType.Name(evt.type)
                    data_case = evt.WhichOneof("event_data")
                    data_str = ""
                    if data_case == "state_changed":
                        snap = evt.state_changed
                        data_str = (
                            f"  state={pb2.MachineState.Name(snap.state)}"
                            f"  mode={pb2.MachineMode.Name(snap.mode)}"
                            f"  interlocks={snap.interlocks_ok}"
                        )
                    elif data_case == "alarm_raised":
                        alarm = evt.alarm_raised
                        data_str = (
                            f"  code={alarm.code}"
                            f"  sev={pb2.Severity.Name(alarm.severity)}"
                            f"  msg='{alarm.message}'"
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

                if now - last_hb >= HEARTBEAT_INTERVAL_S:
                    self._hb_seq += 1
                    heartbeat = pb2.MachineEvent(
                        type=pb2.EVT_HEARTBEAT,
                        timestamp_ms=int(now * 1000),
                        heartbeat=pb2.Heartbeat(sequence_number=self._hb_seq),
                    )
                    self._node.get_logger().debug(
                        f"[TX] MachineEvent  type=EVT_HEARTBEAT  "
                        f"seq={self._hb_seq}  client='{client}'"
                    )
                    yield heartbeat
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


def build_grpc_server(servicer: MachineControlServicer):
    """Create the configured gRPC server instance for the machine servicer."""

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10),
        options=GRPC_SERVER_OPTIONS,
    )
    pb2_grpc.add_MachineControlServicer_to_server(servicer, server)
    return server
