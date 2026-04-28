"""Bootstrap entrypoint for the modular machine control server."""

from __future__ import annotations

import os
import sys

import rclpy

if __package__ in (None, ""):
    package_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if package_root not in sys.path:
        sys.path.insert(0, package_root)
    from nxs_grpc_server.ros_gateway import MachineControlNode
else:
    from .ros_gateway import MachineControlNode


def main(args=None):
    rclpy.init(args=args)
    node = MachineControlNode()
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
