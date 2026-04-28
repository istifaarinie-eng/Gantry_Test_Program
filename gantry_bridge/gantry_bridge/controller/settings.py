"""Shared configuration constants for the TP gantry controller."""

FEEDBACK_HZ = 20.0
NUM_GANTRIES = 4
AXES_PER_GANTRY = 3
TOTAL_AXES = NUM_GANTRIES * AXES_PER_GANTRY

# Mechanical: 10000 counts/rev x gear ratio 3 / ball-screw lead 40 mm/rev.
COUNTS_PER_REV = 10000  # encoder counts per motor revolution
COUNTS_PER_MM  = 750
_C = COUNTS_PER_REV / 60  # RPM → counts/s conversion factor

# Per-axis motion parameters indexed [X, Y, Z]
# Edit the RPM / RPM·s⁻¹ values below; counts/s conversion is automatic.
DEFAULT_VELOCITY     = [int(30 * _C), int(30 * _C), int(60 * _C)]  # 30 RPM
DEFAULT_ACCELERATION = [int(30 * _C), int(30 * _C), int(300 * _C)]  # 30 RPM/s
DEFAULT_DECELERATION = [int(30 * _C), int(30 * _C), int(300 * _C)]  # 30 RPM/s
DEFAULT_JERK_PERCENT = [         50,          50,          50]     # %
JOG_VELOCITY         = [int(18 * _C), int(18 * _C), int(18 * _C)]  # 18 RPM

# Per-axis soft limits indexed [X, Y, Z]  (mm)
SOFT_LIMIT_POS_MM = [ 266.0,  266.0,  80.0]  # mm
SOFT_LIMIT_NEG_MM = [-266.0, -266.0, -80.0]  # mm
SOFT_LIMIT_POS = [int(v * COUNTS_PER_MM) for v in SOFT_LIMIT_POS_MM]  # counts
SOFT_LIMIT_NEG = [int(v * COUNTS_PER_MM) for v in SOFT_LIMIT_NEG_MM]  # counts

RAPIDCODE_CALL_TIMEOUT = 10.0
HOME_POSITION = 0.0

AXIS_LABELS = ["X", "Y", "Z"]
Z_AXIS_INDEX = 2  # index of the Z axis within AXIS_LABELS / per-gantry axis lists

# Z-axis holding brake (SM3L-105YXBUK has an internal 24V DC electromagnetic brake).
# The brake is released when 24V is applied and engaged when power is removed.
# These delays ensure the brake is fully released before motion starts and fully
# engaged before the drive is de-powered.
Z_BRAKE_RELEASE_DELAY_S = 0.10   # seconds after amp enable for brake to physically open
Z_BRAKE_APPLY_DELAY_S   = 0.10   # seconds after amp disable before brake physically closes
