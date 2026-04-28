"""Routes gRPC command payloads to registered device handlers."""

from __future__ import annotations

from typing import Callable

from nxs_grpc_server.generated import gRPC_Contract_v1_pb2 as pb2

CommandHandler = Callable[[object], tuple[bool, str]]


class CommandRouter:
    """Maps request payload names to handler callables."""

    def __init__(self):
        self._handlers: dict[str, CommandHandler] = {}

    def register_handler(self, payload_case: str, handler: CommandHandler):
        self._handlers[payload_case] = handler

    def dispatch(
        self,
        request: pb2.CommandRequest,
        payload_case: str | None = None,
    ) -> tuple[str | None, bool, str]:
        payload_case = payload_case or request.WhichOneof("command_payload")
        if not payload_case:
            return None, False, "CommandRequest has no command_payload"

        handler = self._handlers.get(payload_case)
        if handler is None:
            return payload_case, False, f"No handler registered for '{payload_case}'"

        payload = getattr(request, payload_case)
        ok, err = handler(payload)
        return payload_case, ok, err
