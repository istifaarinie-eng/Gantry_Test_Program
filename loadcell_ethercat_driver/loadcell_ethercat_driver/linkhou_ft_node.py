"""
ROS 2 node for the LinkHou FT Sensor EtherCAT driver.

Topics published:
  ft_sensor/wrench     (geometry_msgs/WrenchStamped)  – zeroed + scaled
  ft_sensor/wrench_raw (geometry_msgs/WrenchStamped)  – raw sensor values
  diagnostics          (diagnostic_msgs/DiagnosticArray)

Services:
  ft_sensor/zero       (std_srvs/Trigger) – capture current reading as offset
  ft_sensor/reset_zero (std_srvs/Trigger) – clear offset

Subscriptions:
  ft_sensor/led        (std_msgs/Int32)   – write LED register (0x7010:01)
"""

import threading

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSPresetProfiles

from geometry_msgs.msg import WrenchStamped
from std_msgs.msg import Int32
from std_srvs.srv import Trigger
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue

from loadcell_ethercat_driver.linkhou_ft_driver import (
    FTData,
    DriverState,
    LinkHouFTDriver,
)


class LinkHouFTNode(Node):
    def __init__(self) -> None:
        super().__init__("linkhou_ft_sensor")

        # ── Parameters ──────────────────────────────────────────────────────
        self.declare_parameter("interface",    "eth0")
        self.declare_parameter("slave_pos",    1)
        self.declare_parameter("publish_rate", 1.0)
        self.declare_parameter("cycle_us",     1000)
        self.declare_parameter("frame_id",     "ft_sensor_link")
        self.declare_parameter("range_fx", 800.0)
        self.declare_parameter("range_fy", 800.0)
        self.declare_parameter("range_fz", 1000.0)
        self.declare_parameter("range_mx", 36.0)
        self.declare_parameter("range_my", 36.0)
        self.declare_parameter("range_mz", 36.0)

        interface    = self.get_parameter("interface").value
        slave_pos    = int(self.get_parameter("slave_pos").value)
        publish_rate = float(self.get_parameter("publish_rate").value)
        cycle_us     = int(self.get_parameter("cycle_us").value)
        self._frame_id = self.get_parameter("frame_id").value
        self._range_fx = float(self.get_parameter("range_fx").value)
        self._range_fy = float(self.get_parameter("range_fy").value)
        self._range_fz = float(self.get_parameter("range_fz").value)
        self._range_mx = float(self.get_parameter("range_mx").value)
        self._range_my = float(self.get_parameter("range_my").value)
        self._range_mz = float(self.get_parameter("range_mz").value)

        self.get_logger().info(
            f"LinkHou FT driver: interface={interface}  slave={slave_pos}"
            f"  rate={publish_rate:.0f}Hz  cycle={cycle_us}µs"
        )

        # ── Publishers ───────────────────────────────────────────────────────
        self._wrench_pub = self.create_publisher(
            WrenchStamped, "ft_sensor/wrench", QoSPresetProfiles.SENSOR_DATA.value
        )
        self._raw_wrench_pub = self.create_publisher(
            WrenchStamped, "ft_sensor/wrench_raw", QoSPresetProfiles.SENSOR_DATA.value
        )
        self._diag_pub = self.create_publisher(DiagnosticArray, "diagnostics", 10)

        # ── Services ─────────────────────────────────────────────────────────
        self._offset_lock = threading.Lock()
        self._offset = FTData()

        self._zero_srv = self.create_service(
            Trigger, "ft_sensor/zero", self._zero_callback
        )
        self._reset_zero_srv = self.create_service(
            Trigger, "ft_sensor/reset_zero", self._reset_zero_callback
        )

        # ── Subscription ─────────────────────────────────────────────────────
        self._led_sub = self.create_subscription(
            Int32, "ft_sensor/led", self._led_callback, 10
        )

        # ── Driver ───────────────────────────────────────────────────────────
        self._driver = LinkHouFTDriver(
            interface=interface,
            slave_pos=slave_pos,
            cycle_us=cycle_us,
        )

        if not self._driver.init():
            self.get_logger().fatal(
                "EtherCAT initialisation failed.  "
                "Ensure the interface name is correct and this process has "
                "CAP_NET_RAW privileges (or run as root for testing)."
            )
            self._driver = None
            return

        self._driver.start()

        # ── Timers ───────────────────────────────────────────────────────────
        publish_period = 1.0 / publish_rate
        self._publish_timer = self.create_timer(publish_period, self._publish_cb)
        self._diag_timer    = self.create_timer(1.0, self._diagnostics_cb)

        self.get_logger().info("Driver running.  Publishing on ft_sensor/wrench.")

    def destroy_node(self) -> None:
        if self._driver is not None:
            self._driver.stop()
        super().destroy_node()

    # ── Publish callback ──────────────────────────────────────────────────────

    def _publish_cb(self) -> None:
        if self._driver is None:
            return
        if self._driver.state != DriverState.OPERATIONAL:
            self.get_logger().warn(
                f"Driver not OPERATIONAL (state={self._driver.state.name})",
                throttle_duration_sec=2.0,
            )
            return

        raw = self._driver.get_ft_data()
        with self._offset_lock:
            offset = self._offset

        stamp = self.get_clock().now().to_msg()

        # Raw (unzeroed) message
        raw_msg = WrenchStamped()
        raw_msg.header.stamp    = stamp
        raw_msg.header.frame_id = self._frame_id
        raw_msg.wrench.force.x  = float(raw.fx)
        raw_msg.wrench.force.y  = float(raw.fy)
        raw_msg.wrench.force.z  = float(raw.fz)
        raw_msg.wrench.torque.x = float(raw.mx)
        raw_msg.wrench.torque.y = float(raw.my)
        raw_msg.wrench.torque.z = float(raw.mz)
        self._raw_wrench_pub.publish(raw_msg)

        # Zeroed + scaled message (raw is normalised [-1,1]; multiply by range)
        msg = WrenchStamped()
        msg.header.stamp    = stamp
        msg.header.frame_id = self._frame_id
        msg.wrench.force.x  = (raw.fx - offset.fx) * self._range_fx
        msg.wrench.force.y  = (raw.fy - offset.fy) * self._range_fy
        msg.wrench.force.z  = (raw.fz - offset.fz) * self._range_fz
        msg.wrench.torque.x = (raw.mx - offset.mx) * self._range_mx
        msg.wrench.torque.y = (raw.my - offset.my) * self._range_my
        msg.wrench.torque.z = (raw.mz - offset.mz) * self._range_mz
        self._wrench_pub.publish(msg)

    # ── Diagnostics callback ──────────────────────────────────────────────────

    def _diagnostics_cb(self) -> None:
        status = DiagnosticStatus()
        status.name        = "LinkHou FT Sensor"
        status.hardware_id = "linkhou_ft_0x000C7011"

        if self._driver is None:
            status.level   = DiagnosticStatus.ERROR
            status.message = "Driver not initialised"
        else:
            ds     = self._driver.state
            missed = self._driver.missed_frames()
            self._driver.reset_missed_frames()

            kv = KeyValue()
            kv.key   = "missed_frames_last_1s"
            kv.value = str(missed)
            status.values.append(kv)

            if ds == DriverState.OPERATIONAL and missed == 0:
                status.level   = DiagnosticStatus.OK
                status.message = "Operational"
            elif ds == DriverState.OPERATIONAL:
                status.level   = DiagnosticStatus.WARN
                status.message = f"Operational with {missed} missed frame(s)"
            else:
                status.level   = DiagnosticStatus.ERROR
                status.message = f"Driver error (state={ds.name})"

        diag_array = DiagnosticArray()
        diag_array.header.stamp = self.get_clock().now().to_msg()
        diag_array.status.append(status)
        self._diag_pub.publish(diag_array)

    # ── Service callbacks ─────────────────────────────────────────────────────

    def _zero_callback(
        self,
        _request: Trigger.Request,
        response: Trigger.Response,
    ) -> Trigger.Response:
        if self._driver is None or not self._driver.is_running():
            response.success = False
            response.message = "Driver not running"
            return response

        data = self._driver.get_ft_data()
        with self._offset_lock:
            self._offset = data

        self.get_logger().info("Sensor zeroed.")
        response.success = True
        response.message = "Sensor zeroed"
        return response

    def _reset_zero_callback(
        self,
        _request: Trigger.Request,
        response: Trigger.Response,
    ) -> Trigger.Response:
        with self._offset_lock:
            self._offset = FTData()
        self.get_logger().info("Zero offset cleared.")
        response.success = True
        response.message = "Zero offset cleared"
        return response

    def _led_callback(self, msg: Int32) -> None:
        if self._driver is not None:
            self._driver.set_led(msg.data)


# ── Entry point ───────────────────────────────────────────────────────────────

def main(args=None):
    rclpy.init(args=args)
    node = LinkHouFTNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
