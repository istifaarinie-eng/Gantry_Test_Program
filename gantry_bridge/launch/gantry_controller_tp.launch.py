"""
ROS2 launch file — TP 4-Gantry / 12-Axis gantry controller.

Usage
-----
    ros2 launch gantry_bridge gantry_controller_tp.launch.py
    ros2 launch gantry_bridge gantry_controller_tp.launch.py log_level:=debug

Hardware pre-requisite (run once per session as root):
    sudo /rsi/rt-configure.sh enp0s31f6 3

Then launch with elevated privileges (required for EtherCAT NIC access):
    sudo -E ros2 launch gantry_bridge gantry_controller_tp.launch.py

Axis mapping
------------
  Gantry 0 : RMP axis  0 (X),  axis  1 (Y),  axis  2 (Z)   →  ns=/gantry0/
  Gantry 1 : RMP axis  3 (X),  axis  4 (Y),  axis  5 (Z)   →  ns=/gantry1/
  Gantry 2 : RMP axis  6 (X),  axis  7 (Y),  axis  8 (Z)   →  ns=/gantry2/
  Gantry 3 : RMP axis  9 (X),  axis 10 (Y),  axis 11 (Z)   →  ns=/gantry3/

Quick-test commands (after launch)
-----------------------------------
  # Enable all gantries at once
  ros2 service call /all_gantries/enable std_srvs/srv/Trigger '{}'

  # Enable a single gantry
  ros2 service call /gantry0/enable std_srvs/srv/Trigger '{}'

  # Absolute move — move gantry0 X-axis to 50 mm
  ros2 topic pub --once /gantry0/axisX/target_position std_msgs/msg/Float64 "data: 50.0"

  # Relative move — move gantry0 X-axis +10 mm from current
  ros2 topic pub --once /gantry0/axisX/relative_move std_msgs/msg/Float64 "data: 10.0"

  # Home all gantries (G3→G2→G1→G0, Z→Y→X per gantry)
  ros2 service call /all_gantries/home std_srvs/srv/Trigger '{}'

  # Home a single gantry
  ros2 service call /gantry0/home std_srvs/srv/Trigger '{}'

  # Jog gantry0 X-axis at 4 mm/s forward  (3000 counts/s)
  ros2 param set /gantry_controller_4g jog_gantry0_X_vel 4.0
  # Stop jog
  ros2 param set /gantry_controller_4g jog_gantry0_X_vel 0.0

  # Stop and disable
  ros2 service call /gantry0/stop std_srvs/srv/Trigger '{}'
  ros2 service call /gantry0/disable std_srvs/srv/Trigger '{}'

  # Watch live joint states
  ros2 topic echo /gantry0/state
  ros2 topic echo /gantry1/state
  ros2 topic echo /gantry2/state
  ros2 topic echo /gantry3/state
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    # ── Launch arguments ────────────────────────────────────────────────────
    log_level_arg = DeclareLaunchArgument(
        "log_level",
        default_value="info",
        description="ROS2 logger level: debug | info | warn | error | fatal",
    )

    # ── TP 4-Gantry controller node ──────────────────────────────────────────
    gantry_tp_node = Node(
        package="gantry_bridge",
        executable="gantry_controller_tp",
        name="gantry_controller_4g",
        output="screen",
        emulate_tty=True,
        arguments=[
            "--ros-args",
            "--log-level", LaunchConfiguration("log_level"),
        ],
    )

    return LaunchDescription([
        log_level_arg,
        gantry_tp_node,
    ])
