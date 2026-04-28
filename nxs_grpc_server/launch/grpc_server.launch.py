from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    """
    Launch the NXS gRPC server node.

    Assumes TP_gantry_controller_node (gantry_controller_4g) is already running.
    Start order:
      1. ros2 run gantry_bridge TP_gantry_controller_node
      2. ros2 launch nxs_grpc_server grpc_server.launch.py
    """
    grpc_server_node = Node(
        package='nxs_grpc_server',
        executable='machine_control_server',
        name='machine_control_server',
        output='screen',
        emulate_tty=True,
    )

    return LaunchDescription([grpc_server_node])
