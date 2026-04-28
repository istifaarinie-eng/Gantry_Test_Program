"""ROS2 node and module composition root for the machine control server."""

from __future__ import annotations

import socket

from rclpy.node import Node

from nxs_grpc_server.core.command_router import CommandRouter
from nxs_grpc_server.core.event_bus import EventBus
from nxs_grpc_server.core.grpc_server import MachineControlServicer, build_grpc_server
from nxs_grpc_server.core.status_registry import StatusRegistry
from nxs_grpc_server.devices.motion.module import MotionModule
from nxs_grpc_server.grpc_essentials import ACTIVE_AXES, GRPC_PORT


class MachineControlNode(Node):
    """Main ROS2 node that owns shared transport and registered device modules."""

    def __init__(self):
        super().__init__("machine_control_server")

        self._command_router = CommandRouter()
        self._status_registry = StatusRegistry()
        self._event_bus = EventBus()
        self._server = None

        self._modules = {
            "motion": MotionModule(
                self,
                self._command_router,
                self._status_registry,
                self._event_bus,
            ),
        }

        self.get_logger().info("MachineControlNode initialised with modules=['motion']")

    def start_grpc_server(self):
        servicer = MachineControlServicer(
            command_router=self._command_router,
            status_registry=self._status_registry,
            event_bus=self._event_bus,
            node=self,
        )

        self._server = build_grpc_server(servicer)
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
