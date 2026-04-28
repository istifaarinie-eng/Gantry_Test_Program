"""Launch the LinkHou FT Sensor EtherCAT driver node."""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    pkg_share = FindPackageShare("loadcell_ethercat_driver")

    # ── Launch arguments ────────────────────────────────────────────────────
    interface_arg = DeclareLaunchArgument(
        "interface",
        default_value="eth0",
        description="Network interface connected to the EtherCAT bus.",
    )
    slave_pos_arg = DeclareLaunchArgument(
        "slave_pos",
        default_value="1",
        description="1-based EtherCAT slave position of the FT sensor.",
    )
    publish_rate_arg = DeclareLaunchArgument(
        "publish_rate",
        default_value="1.0",
        description="Wrench publish rate in Hz.",
    )
    cycle_us_arg = DeclareLaunchArgument(
        "cycle_us",
        default_value="1000",
        description="EtherCAT cyclic PDO period in microseconds (1000 = 1 kHz).",
    )
    frame_id_arg = DeclareLaunchArgument(
        "frame_id",
        default_value="ft_sensor_link",
        description="TF frame_id placed in the published WrenchStamped header.",
    )
    params_file_arg = DeclareLaunchArgument(
        "params_file",
        default_value=PathJoinSubstitution(
            [pkg_share, "config", "linkhou_ft_params.yaml"]
        ),
        description="Path to a YAML parameters file (overrides individual arguments).",
    )

    # ── Node ────────────────────────────────────────────────────────────────
    driver_node = Node(
        package="loadcell_ethercat_driver",
        executable="linkhou_ft_node",
        name="linkhou_ft_sensor",
        output="screen",
        parameters=[
            LaunchConfiguration("params_file"),
            {
                "interface":    LaunchConfiguration("interface"),
                "slave_pos":    LaunchConfiguration("slave_pos"),
                "publish_rate": LaunchConfiguration("publish_rate"),
                "cycle_us":     LaunchConfiguration("cycle_us"),
                "frame_id":     LaunchConfiguration("frame_id"),
            },
        ],
        # EtherCAT raw sockets require elevated privileges.
        # In production set CAP_NET_RAW on the binary instead of running
        # the whole node as root.
        # additional_env={"LD_PRELOAD": ""},
    )

    return LaunchDescription(
        [
            interface_arg,
            slave_pos_arg,
            publish_rate_arg,
            cycle_us_arg,
            frame_id_arg,
            params_file_arg,
            driver_node,
        ]
    )
