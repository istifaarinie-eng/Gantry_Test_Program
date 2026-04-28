"""Shared constants and transport settings for the machine control server."""

GRPC_PORT = 50051
HEARTBEAT_INTERVAL_S = 3.0
ACTIVE_AXES = ["LF_X", "LF_Y"]

# Mechanical scaling. For this package it is currently used for jog conversion.
COUNTS_PER_MM = 750

# TP gantry controller node name.
GANTRY_NODE_NAME = "gantry_controller_4g"

# Maps gRPC axis names to the ROS interfaces owned by the motion controller.
AXIS_CONFIG = {
    "LF_X": {
        "gantry": "gantry0",
        "label": "X",
        "jog_param": "jog_gantry0_X_vel",
        "joint_name": "gantry0_X",
    },
    "LF_Y": {
        "gantry": "gantry0",
        "label": "Y",
        "jog_param": "jog_gantry0_Y_vel",
        "joint_name": "gantry0_Y",
    },
}

SERVICE_CALL_TIMEOUT = 8.0
PARAM_SET_TIMEOUT = 3.0
GET_STATUS_LOG_PERIOD = 10.0

# Soft travel limits matching the gantry controller (SOFT_LIMIT_POS/NEG_MM in settings.py)
SOFT_LIMIT_POS_MM = 266.0
SOFT_LIMIT_NEG_MM = -266.0

GRPC_SERVER_OPTIONS = [
    ("grpc.max_send_message_length", 4 * 1024 * 1024),
    ("grpc.max_receive_message_length", 4 * 1024 * 1024),
    ("grpc.keepalive_time_ms", 30_000),
    ("grpc.keepalive_timeout_ms", 10_000),
    ("grpc.keepalive_permit_without_calls", True),
    ("grpc.http2.min_ping_interval_without_data_ms", 5_000),
]
