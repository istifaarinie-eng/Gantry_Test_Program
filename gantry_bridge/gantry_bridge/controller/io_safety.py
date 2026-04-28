"""Safety and IO subscribers for the TP gantry controller."""

from __future__ import annotations

from gantry_bridge.controller.settings import AXIS_LABELS


class SafetyIoHandlers:
    """Owns the ROS callbacks for protective-stop unlock and digital outputs."""

    def __init__(self, node):
        self._node = node

    def on_unlock_protective_stop(self, msg, unit):
        """Clear controller and per-axis faults after a protective stop."""

        try:
            self._node.controller.ClearFaults()
            self._node.get_logger().info(f"[UNLOCK_PSTOP] {unit.name}: controller cleared")
        except Exception as exc:
            self._node.get_logger().error(
                f"[UNLOCK_PSTOP] {unit.name}: controller failed: {exc}"
            )
        for axis, label_name in zip(unit.axes, AXIS_LABELS):
            try:
                axis.ClearFaults()
                self._node.get_logger().info(
                    f"[UNLOCK_PSTOP] {unit.name}/{label_name} cleared"
                )
            except Exception as exc:
                self._node.get_logger().error(
                    f"[UNLOCK_PSTOP] {unit.name}/{label_name} failed: {exc}"
                )

    def on_digital_output(self, msg, unit):
        """Set a network digital output from Int32MultiArray [index, value]."""

        if self._node.controller is None:
            self._node.get_logger().error(
                f"[DOUT] {unit.name}: Controller not initialized"
            )
            return
        if len(msg.data) < 2:
            self._node.get_logger().error(
                f"[DOUT] {unit.name}: Expected data=[index, value], got {list(msg.data)}"
            )
            return

        index = int(msg.data[0])
        value = bool(msg.data[1])
        try:
            self._node.controller.NetworkOutputValueSet(index, value)
            self._node.get_logger().info(
                f"[DOUT] {unit.name}: output {index} -> {'ON' if value else 'OFF'}"
            )
        except Exception as exc:
            self._node.get_logger().error(
                f"[DOUT] {unit.name}: failed output {index}: {exc}"
            )
