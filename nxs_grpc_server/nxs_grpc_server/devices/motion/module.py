"""Motion module registration for the shared machine control server."""

from __future__ import annotations

from nxs_grpc_server.core.command_router import CommandRouter
from nxs_grpc_server.core.event_bus import EventBus
from nxs_grpc_server.core.status_registry import StatusRegistry
from nxs_grpc_server.devices.motion.command_handler import MotionCommandHandler
from nxs_grpc_server.devices.motion.ros_adapter import MotionRosAdapter
from nxs_grpc_server.devices.motion.status import MotionStatusModel


class MotionModule:
    """Wires the motion device into the shared router, status, and event layers."""

    def __init__(
        self,
        node,
        command_router: CommandRouter,
        status_registry: StatusRegistry,
        event_bus: EventBus,
    ):
        self.model = MotionStatusModel()
        self.ros_adapter = MotionRosAdapter(node, self.model, event_bus)
        self.command_handler = MotionCommandHandler(
            self.model,
            self.ros_adapter,
            event_bus,
            node.get_logger(),
        )

        self.command_handler.register(command_router)
        status_registry.register_provider("motion", self.model, primary=True)
