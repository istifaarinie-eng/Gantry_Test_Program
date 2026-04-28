#!/usr/bin/env python3
"""Bootstrap entrypoint for the TP gantry controller node."""

from __future__ import annotations

import os
import sys

import rclpy
from rclpy.executors import MultiThreadedExecutor

if __package__ in (None, ""):
    package_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if package_root not in sys.path:
        sys.path.insert(0, package_root)
    from gantry_bridge.controller.node import GantryController4GNode
else:
    from .controller.node import GantryController4GNode


def main(args=None):
    rclpy.init(args=args)
    node = GantryController4GNode()
    executor = MultiThreadedExecutor(num_threads=10)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
