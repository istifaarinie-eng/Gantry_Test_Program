# TP Gantry Controller Manual

Package: `gantry_bridge`  
Primary entrypoint: `gantry_bridge.TP_gantry_controller_node:main`  
Console script: `gantry_controller_tp`  
Runtime node name: `gantry_controller_4g`

This document describes the modular TP gantry controller built in this workspace. It covers the current file structure, startup behavior, ROS2 interfaces, RapidCode integration, operational guide, and function reference.

## 1. Purpose

`TP_gantry_controller_node.py` is the ROS2 motion controller node that talks to the RSI RapidCode API and exposes a stable ROS2 interface for gantry motion.

Its job is to:

- connect to the RapidCode motion controller
- acquire the gantry axes
- configure axis limits and motion parameters
- expose ROS2 services, topics, and parameters for motion control
- publish feedback and fault text
- provide the motion side used by `nxs_grpc_server`

This node is the hardware-facing side of the pipeline.

## 2. System Role

At runtime the controller sits between ROS2 and the EtherCAT/RapidCode layer:

```text
ROS2 service / topic / parameter requests
    ->
TP gantry controller node
    ->
RapidCode Python API
    ->
RMP controller
    ->
EtherCAT drives and motors
```

The gRPC server does not replace this node. It depends on this node.

## 3. Current File Structure

```text
gantry_bridge/
  docs/
    TP_GANTRY_CONTROLLER_MANUAL.md
    gantry_bridge_user_manual.md
    RSI_ROS2_Integration_Manual.md
  gantry_bridge/
    TP_gantry_controller_node.py
    TP_gantry_sequencer.py
    gantry_sequencer_4g.py
    controller/
      __init__.py
      node.py
      settings.py
      models.py
      rapidcode.py
      rmp_backend.py
      interfaces.py
      feedback.py
      services.py
      motion_commands.py
      io_safety.py
```

## 4. Design Intent of the Refactor

The original TP controller file had become difficult to read because it contained:

- bootstrap logic
- node composition
- RapidCode connection
- axis configuration
- ROS service creation
- ROS subscription creation
- service callbacks
- motion callbacks
- feedback publishing
- safety and IO callbacks

The current build keeps the public entrypoint stable but moves the internals into specialized delegate modules.

Important rule:

- `TP_gantry_controller_node.py` remains the public compatibility entrypoint.
- ROS interface names should remain stable unless the whole upstream pipeline is updated.

## 5. Startup and Runtime Flow

## 5.1 Startup Flow

```text
main()
  ->
GantryController4GNode()
  ->
declare jog parameters
create delegate helpers
connect to RMP
create per-gantry ROS interfaces
create all-gantries interfaces
start feedback timer
```

## 5.2 Internal Composition

`controller/node.py` creates and owns these delegates:

- `RmpBackend`
- `GantryServiceHandlers`
- `MotionCommandHandlers`
- `SafetyIoHandlers`
- `FeedbackPublisher`
- `RosInterfaceBuilder`

Each one owns one responsibility only.

## 5.3 Runtime Data Flow

Command path:

```text
ROS2 service/topic/parameter callback
  ->
delegate handler
  ->
RapidCode axis operation
  ->
state changes in drive/controller
```

Feedback path:

```text
feedback timer
  ->
RapidCode axis state read
  ->
JointState publish
  ->
error_text publish
```

## 6. Public Entry and Launch

Direct run:

```bash
ros2 run gantry_bridge gantry_controller_tp
```

Launch file:

```bash
ros2 launch gantry_bridge gantry_controller_tp.launch.py
```

The launch file documents the hardware preparation step:

```bash
sudo /rsi/rt-configure.sh enp0s31f6 3
sudo -E ros2 launch gantry_bridge gantry_controller_tp.launch.py
```

## 7. ROS2 Interface Reference

The TP controller keeps the same public ROS2 contract after the refactor.

## 7.1 Node Name

- `gantry_controller_4g`

This is important because the gRPC motion bridge sets jog values through this node's parameter service.

## 7.2 Per-Gantry Topics

Subscribed topics per gantry:

- `/gantryN/axisX/target_position`
- `/gantryN/axisY/target_position`
- `/gantryN/axisZ/target_position`
- `/gantryN/axisX/relative_move`
- `/gantryN/axisY/relative_move`
- `/gantryN/axisZ/relative_move`
- `/gantryN/unlock_protective_stop`
- `/gantryN/digital_output`

Published topics per gantry:

- `/gantryN/state`
- `/gantryN/axisX/error_text`
- `/gantryN/axisY/error_text`
- `/gantryN/axisZ/error_text`

## 7.3 Per-Gantry Services

Per gantry:

- `/gantryN/enable`
- `/gantryN/disable`
- `/gantryN/stop`
- `/gantryN/clear_fault`
- `/gantryN/home`
- `/gantryN/run_sequence`
- `/gantryN/run_full_sequence`

Per axis:

- `/gantryN/axisX/enable`
- `/gantryN/axisY/enable`
- `/gantryN/axisZ/enable`
- `/gantryN/axisX/disable`
- `/gantryN/axisY/disable`
- `/gantryN/axisZ/disable`
- `/gantryN/axisX/stop`
- `/gantryN/axisY/stop`
- `/gantryN/axisZ/stop`
- `/gantryN/axisX/clear_fault`
- `/gantryN/axisY/clear_fault`
- `/gantryN/axisZ/clear_fault`

## 7.4 Cross-Gantry Services

- `/all_gantries/enable`
- `/all_gantries/disable`
- `/all_gantries/stop`
- `/all_gantries/clear_fault`
- `/all_gantries/home`

## 7.5 Jog Parameters

Declared parameters:

- `jog_gantry0_X_vel`
- `jog_gantry0_Y_vel`
- `jog_gantry0_Z_vel`
- `jog_gantry1_X_vel`
- `jog_gantry1_Y_vel`
- `jog_gantry1_Z_vel`
- `jog_gantry2_X_vel`
- `jog_gantry2_Y_vel`
- `jog_gantry2_Z_vel`
- `jog_gantry3_X_vel`
- `jog_gantry3_Y_vel`
- `jog_gantry3_Z_vel`

Meaning:

- non-zero value means jog at that velocity in mm/s
- `0.0` means stop jog

## 8. Configuration Reference

The shared constants now live in `controller/settings.py`.

Important current values:

| Constant | Value | Meaning |
|---|---:|---|
| `FEEDBACK_HZ` | `20.0` | feedback publish rate |
| `NUM_GANTRIES` | `4` | number of gantries |
| `AXES_PER_GANTRY` | `3` | X, Y, Z per gantry |
| `COUNTS_PER_MM` | `750` | counts-to-mm conversion |
| `DEFAULT_VELOCITY` | `5000` | default counts/s |
| `DEFAULT_ACCELERATION` | `5000` | default counts/s^2 |
| `DEFAULT_DECELERATION` | `5000` | default counts/s^2 |
| `DEFAULT_JERK_PERCENT` | `50` | S-curve jerk percent |
| `SOFT_LIMIT_POS_MM` | `266.0` | positive travel limit |
| `SOFT_LIMIT_NEG_MM` | `-266.0` | negative travel limit |
| `RAPIDCODE_CALL_TIMEOUT` | `10.0` | worker timeout |
| `HOME_POSITION` | `0.0` | home reference |

## 9. Operational Guide

## 9.1 Build

```bash
colcon build --packages-select gantry_bridge
source install/setup.bash
```

## 9.2 Run

Preferred launch:

```bash
sudo /rsi/rt-configure.sh enp0s31f6 3
sudo -E ros2 launch gantry_bridge gantry_controller_tp.launch.py
```

Direct run:

```bash
ros2 run gantry_bridge gantry_controller_tp
```

## 9.3 Basic Manual Test

Enable a gantry:

```bash
ros2 service call /gantry0/enable std_srvs/srv/Trigger "{}"
```

Move absolute:

```bash
ros2 topic pub --once /gantry0/axisX/target_position std_msgs/msg/Float64 "data: 50.0"
```

Move relative:

```bash
ros2 topic pub --once /gantry0/axisX/relative_move std_msgs/msg/Float64 "data: 10.0"
```

Jog:

```bash
ros2 param set /gantry_controller_4g jog_gantry0_X_vel 4.0
ros2 param set /gantry_controller_4g jog_gantry0_X_vel 0.0
```

Read feedback:

```bash
ros2 topic echo /gantry0/state
ros2 topic echo /gantry0/axisX/error_text
```

Stop and disable:

```bash
ros2 service call /gantry0/stop std_srvs/srv/Trigger "{}"
ros2 service call /gantry0/disable std_srvs/srv/Trigger "{}"
```

## 9.4 Shutdown

The node shutdown path:

- disables all available axes
- deletes the controller object if present
- shuts down the worker pool

This logic lives in `controller/node.py`.

## 10. File and Function Reference

## 10.1 `TP_gantry_controller_node.py`

Purpose:

- public bootstrap entrypoint
- compatibility entry for `ros2 run gantry_bridge gantry_controller_tp`

Functions:

- `main(args=None)`  
  Initializes ROS2, creates `GantryController4GNode`, spins with a `MultiThreadedExecutor`, and shuts down cleanly.

## 10.2 `controller/node.py`

Class: `GantryController4GNode`

Methods:

- `__init__()`  
  Creates callback groups, parameter declarations, delegates, RapidCode connection, ROS interfaces, and feedback timer.
- `shutdown()`  
  Disables all available axes and deletes the RapidCode controller.
- `destroy_node()`  
  Shuts down the worker executor and then destroys the ROS2 node.

## 10.3 `controller/settings.py`

Purpose:

- central location for motion and hardware constants

This file should be the first place to check when changing travel limits, timing, conversion factors, or feedback rate.

## 10.4 `controller/models.py`

Class:

- `GantryUnit`

Purpose:

- stores one gantry's axes and ROS handles

## 10.5 `controller/rapidcode.py`

Purpose:

- keeps the `/rsi/examples/Python` import path setup in one place
- re-exports `RapidCode`, `helpers`, and RapidCode config modules

This prevents the rest of the controller package from repeating the same import bootstrapping.

## 10.6 `controller/rmp_backend.py`

Class: `RmpBackend`

Methods:

- `connect_rmp()`  
  Connects to RapidCode, acquires axes, creates gantry units, creates the sequence object, and configures all axes.
- `configure_all_axes()`  
  Applies per-axis configuration such as user units, stop time, error limits, and software limits.
- `call_with_timeout(fn, timeout=None)`  
  Runs a RapidCode operation in the worker pool with timeout support.
- `enable_one_axis(axis, label)`  
  Clears faults, enables the amplifier, switches to CSP mode, and returns a short result message.

## 10.7 `controller/interfaces.py`

Class: `RosInterfaceBuilder`

Methods:

- `create_gantry_interface(unit)`  
  Creates all per-gantry services, per-axis services, motion subscribers, safety/IO subscribers, and feedback publishers.
- `create_all_gantries_interface()`  
  Creates services that operate across all gantries.

Purpose:

- keep ROS wiring separate from motion logic

## 10.8 `controller/services.py`

Class: `GantryServiceHandlers`

Methods:

- `svc_enable_unit()`
- `svc_disable_unit()`
- `svc_stop_unit()`
- `svc_clear_fault_unit()`
- `svc_enable_axis()`
- `svc_disable_axis()`
- `svc_stop_axis()`
- `svc_clear_fault_axis()`
- `svc_apply_all()`
- `svc_enable_all()`
- `svc_disable_all()`
- `svc_stop_all()`
- `svc_clear_fault_all()`

Purpose:

- own service-side state transitions for gantries and individual axes

## 10.9 `controller/motion_commands.py`

Class: `MotionCommandHandlers`

Methods:

- `on_target_position(msg, unit, axis_idx)`  
  Handles absolute move topics in mm.
- `on_relative_move(msg, unit, axis_idx)`  
  Handles relative move topics in mm.
- `on_parameter_change(params)`  
  Handles dynamic jog parameter updates.
- `apply_jog(axis, label, velocity)`  
  Issues jog velocity or stop behavior to one axis.

Purpose:

- own topic-based motion commands and jog behavior

## 10.10 `controller/io_safety.py`

Class: `SafetyIoHandlers`

Methods:

- `on_unlock_protective_stop(msg, unit)`
- `on_digital_output(msg, unit)`

Purpose:

- keep safety and IO callbacks out of the motion code path

## 10.11 `controller/feedback.py`

Class: `FeedbackPublisher`

Methods:

- `compute_axis_effort(axis, gantry_id, axis_idx)`  
  Converts RapidCode state into the FB-style effort code published in `JointState.effort`.
- `publish_all_feedback()`  
  Publishes `JointState` and `error_text` for every gantry.

Purpose:

- centralize feedback encoding and publication

## 10.12 `TP_gantry_sequencer.py`

Class:

- `GantrySequencer4G`

Purpose:

- owns multi-step homing and gantry sequence logic

This file remains the real sequence implementation.

## 10.13 `gantry_sequencer_4g.py`

Purpose:

- compatibility alias

It re-exports `GantrySequencer4G` from `TP_gantry_sequencer.py` so older imports still work.

## 11. Feedback Encoding

The `JointState.effort` field is used as the FB-style motion state code:

| Effort code | Meaning |
|---:|---|
| `-2.0` | disabled |
| `-1.0` | fault |
| `0.0` | enabled and idle |
| `1.0` | moving |
| `2.0` | done latch |
| `nan` | unavailable |

This encoding is important because the gRPC motion bridge reads it and converts it into machine state and events.

## 12. Maintenance Rules

Recommended maintenance rules for future edits:

- keep `TP_gantry_controller_node.py` bootstrap-only
- keep ROS interface names stable unless all clients are updated
- keep RapidCode setup in `rmp_backend.py`
- keep service logic in `services.py`
- keep topic motion logic in `motion_commands.py`
- keep feedback publishing in `feedback.py`
- keep sequence logic in `TP_gantry_sequencer.py`

## 13. How to Extend Safely

Examples of safe future extensions:

- add more ROS topics by updating `interfaces.py` and the matching handler delegate
- add more IO callbacks in `io_safety.py`
- add new service families in `services.py`
- add new motion policies in `motion_commands.py`
- add new constants in `settings.py`

Examples of changes that need extra care:

- changing node name `gantry_controller_4g`
- changing topic names under `/gantryN/...`
- changing service names under `/gantryN/...`
- changing jog parameter names
- changing feedback encoding in `JointState.effort`

Those items directly affect `nxs_grpc_server`.

## 14. Related Documents

- `../../nxs_grpc_server/GRPC_MACHINE_CONTROL_SERVER_MANUAL.md`
- `gantry_bridge_user_manual.md`
- `RSI_ROS2_Integration_Manual.md`

