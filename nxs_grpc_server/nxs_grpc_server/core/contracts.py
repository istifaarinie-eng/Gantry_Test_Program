"""Lightweight protocols shared across the modular server layout."""

from __future__ import annotations

from typing import Protocol

from nxs_grpc_server.generated import gRPC_Contract_v1_pb2 as pb2


class StatusProvider(Protocol):
    """Builds the current machine status snapshot for gRPC clients."""

    def make_status(self) -> pb2.MachineStatus:
        ...

    def describe_status(self) -> str:
        ...
