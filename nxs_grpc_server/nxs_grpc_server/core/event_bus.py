"""Thread-safe event queue shared by all device modules."""

from __future__ import annotations

import threading

from nxs_grpc_server.generated import gRPC_Contract_v1_pb2 as pb2


class EventBus:
    """Simple in-memory event queue for SubscribeEvents streaming."""

    def __init__(self):
        self._events: list[pb2.MachineEvent] = []
        self._lock = threading.Lock()

    def publish(self, event: pb2.MachineEvent):
        with self._lock:
            self._events.append(event)

    def drain(self) -> list[pb2.MachineEvent]:
        with self._lock:
            events, self._events = list(self._events), []
            return events
