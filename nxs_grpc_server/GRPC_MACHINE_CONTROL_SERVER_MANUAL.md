# NXS gRPC Machine Control Server Manual

Package: `nxs_grpc_server`  
Primary entrypoint: `nxs_grpc_server.machine_control_server:main`  
Runtime node name: `machine_control_server`  
Default gRPC listen address: `0.0.0.0:50051`

This document describes the modular gRPC machine control server that was built in this workspace. It covers purpose, startup, runtime data flow, file structure, ROS dependencies, gRPC behavior, and the current function reference.

## 1. Purpose

`nxs_grpc_server` is the front door between external clients such as WPF and the ROS2 device nodes running on the Linux machine.

Its job is to:

- receive gRPC requests from the client
- route those requests to the correct device module
- translate motion commands into ROS2 services, topics, and parameter updates
- collect ROS2 feedback and convert it into gRPC status and event streams

In the current build, only the `motion` device module is implemented. The architecture is intentionally prepared for future modules such as `vision`, `io`, and `safety`.

## 2. System Role

At runtime, the package sits between the client and the ROS2 control nodes:

```text
WPF or other gRPC client
    ->
nxs_grpc_server
    ->
ROS2 topics / services / parameter service
    ->
device node such as TP_gantry_controller_node
```

Important point:

- `nxs_grpc_server` does not drive hardware directly.
- It depends on ROS2 device nodes being available.
- For motion, it depends on the TP gantry controller node being active.

## 3. Startup Order

Recommended startup order:

1. Start the ROS2 motion controller node.
2. Start the gRPC machine control server.
3. Connect the client.

Typical commands:

```bash
ros2 launch gantry_bridge gantry_controller_tp.launch.py
ros2 launch nxs_grpc_server grpc_server.launch.py
```

Or run the gRPC server directly:

```bash
ros2 run nxs_grpc_server machine_control_server
```

The launch file already documents that the TP gantry controller must be running first.

## 4. Current File Structure

```text
nxs_grpc_server/
  GRPC_MACHINE_CONTROL_SERVER_MANUAL.md
  launch/
    grpc_server.launch.py
  nxs_grpc_server/
    machine_control_server.py
    ros_gateway.py
    grpc_essentials.py
    core/
      command_router.py
      contracts.py
      event_bus.py
      grpc_server.py
      status_registry.py
    devices/
      motion/
        module.py
        command_handler.py
        ros_adapter.py
        status.py
    generated/
      gRPC_Contract_v1_pb2.py
      gRPC_Contract_v1_pb2_grpc.py
```

## 5. Architectural Layers

### 5.1 Bootstrap Layer

File: `nxs_grpc_server/machine_control_server.py`

Responsibility:

- initialize ROS2
- create the main node
- start the gRPC server
- spin the ROS2 node
- handle shutdown

Rule:

- keep this file thin
- do not move device logic back into this file

### 5.2 Composition Layer

File: `nxs_grpc_server/ros_gateway.py`

Responsibility:

- create the shared router, status registry, and event bus
- register device modules
- create and start the gRPC servicer

This is the place where future device modules will be plugged in.

### 5.3 Core Layer

Files under `nxs_grpc_server/core`

Responsibility:

- generic routing
- generic status access
- generic event queue
- gRPC transport logic

The core layer should stay device-agnostic.

### 5.4 Device Layer

Files under `nxs_grpc_server/devices/motion`

Responsibility:

- motion command meaning
- motion ROS2 communication
- motion state cache

Each future device should follow the same pattern.

## 6. Runtime Data Flow

### 6.1 Startup Flow

```text
main()
  ->
MachineControlNode()
  ->
create CommandRouter
create StatusRegistry
create EventBus
register MotionModule
  ->
start_grpc_server()
  ->
MachineControlServicer
  ->
gRPC server starts on port 50051
```

### 6.2 Command Flow

```text
client SendCommand()
  ->
MachineControlServicer.SendCommand()
  ->
CommandRouter.dispatch()
  ->
MotionCommandHandler.handle_*
  ->
MotionRosAdapter
  ->
ROS2 service call / topic publish / parameter update
```

### 6.3 Status Flow

```text
TP gantry controller publishes feedback
  ->
MotionRosAdapter subscriptions receive it
  ->
MotionStatusModel updates cached state
  ->
GetStatus() asks StatusRegistry for current status
  ->
gRPC client receives MachineStatus
```

### 6.4 Event Flow

```text
motion feedback detects state transition or fault change
  ->
EventBus.publish()
  ->
SubscribeEvents() drains EventBus
  ->
gRPC client receives MachineEvent stream
```

## 7. External Interfaces

## 7.1 gRPC RPC Methods

The servicer currently exposes these RPC entrypoints:

- `SendCommand`
- `GetStatus`
- `SubscribeEvents`

Their implementation lives in `nxs_grpc_server/core/grpc_server.py`.

## 7.2 Motion Command Routing

The current router handles these protobuf payload cases:

- `axis_control_cmd`
- `axis_motion_cmd`
- `machine_cmd`

These are registered by `MotionCommandHandler.register()`.

## 7.3 Motion ROS2 Dependencies

The motion module expects the TP gantry controller node to provide these ROS2 interfaces.

Services called by gRPC motion logic:

- `/gantry0/axisX/enable`
- `/gantry0/axisY/enable`
- `/gantry0/axisX/disable`
- `/gantry0/axisY/disable`
- `/gantry0/axisX/stop`
- `/gantry0/axisY/stop`
- `/gantry0/axisX/clear_fault`
- `/gantry0/axisY/clear_fault`
- `/gantry0/home`

Topics published by gRPC motion logic:

- `/gantry0/axisX/target_position`
- `/gantry0/axisY/target_position`
- `/gantry0/axisX/relative_move`
- `/gantry0/axisY/relative_move`

Topics subscribed by gRPC motion logic:

- `/gantry0/state`
- `/gantry0/axisX/error_text`
- `/gantry0/axisY/error_text`

Parameter service used by gRPC motion logic:

- `/{GANTRY_NODE_NAME}/set_parameters`
- with `GANTRY_NODE_NAME = gantry_controller_4g`

## 7.4 Axis Mapping

Current active axes:

- `LF_X`
- `LF_Y`

Current mapping:

| gRPC axis | ROS gantry | ROS axis label | JointState name | Jog parameter |
|---|---|---|---|---|
| `LF_X` | `gantry0` | `X` | `gantry0_X` | `jog_gantry0_X_vel` |
| `LF_Y` | `gantry0` | `Y` | `gantry0_Y` | `jog_gantry0_Y_vel` |

## 8. Operational Guide

### 8.1 Build

From the ROS2 workspace:

```bash
colcon build --packages-select gantry_bridge nxs_grpc_server
source install/setup.bash
```

### 8.2 Run

Recommended:

```bash
ros2 launch gantry_bridge gantry_controller_tp.launch.py
ros2 launch nxs_grpc_server grpc_server.launch.py
```

Direct run:

```bash
ros2 run nxs_grpc_server machine_control_server
```

### 8.3 Basic Smoke Check

Use ROS2 tools to confirm the upstream node exists:

```bash
ros2 node list
ros2 service list | grep gantry0
ros2 topic list | grep gantry0
```

Confirm the gRPC server process started and printed its listen address.

### 8.4 Shutdown

Stop the client first, then stop the gRPC server, then stop the TP gantry controller if needed.

## 9. File and Function Reference

## 9.1 `machine_control_server.py`

Purpose:

- public bootstrap entrypoint

Functions:

- `main(args=None)`  
  Initializes ROS2, creates `MachineControlNode`, starts the gRPC server, spins, and shuts down cleanly.

## 9.2 `ros_gateway.py`

Class: `MachineControlNode`

Methods:

- `__init__()`  
  Creates the shared core objects and registers the `motion` device module.
- `start_grpc_server()`  
  Builds `MachineControlServicer`, binds the gRPC port, and starts the server.
- `stop_grpc_server()`  
  Stops the server gracefully.

## 9.3 `grpc_essentials.py`

Purpose:

- central constants and transport settings

Important constants:

- `GRPC_PORT`
- `HEARTBEAT_INTERVAL_S`
- `ACTIVE_AXES`
- `COUNTS_PER_MM`
- `GANTRY_NODE_NAME`
- `AXIS_CONFIG`
- `SERVICE_CALL_TIMEOUT`
- `PARAM_SET_TIMEOUT`
- `GET_STATUS_LOG_PERIOD`
- `GRPC_SERVER_OPTIONS`

## 9.4 `core/command_router.py`

Class: `CommandRouter`

Methods:

- `register_handler(payload_case, handler)`  
  Associates a protobuf payload name with a callable.
- `dispatch(request, payload_case=None)`  
  Resolves the request payload and forwards it to the registered handler.

## 9.5 `core/contracts.py`

Protocol:

- `StatusProvider`

Methods:

- `make_status()`
- `describe_status()`

This protocol defines the minimum interface for a status-producing module.

## 9.6 `core/event_bus.py`

Class: `EventBus`

Methods:

- `publish(event)`  
  Pushes a `MachineEvent` onto the in-memory queue.
- `drain()`  
  Returns all queued events and clears the queue.

## 9.7 `core/status_registry.py`

Class: `StatusRegistry`

Methods:

- `register_provider(name, provider, primary=False)`  
  Registers a status provider.
- `get_status()`  
  Returns the current provider's status snapshot.
- `describe_status()`  
  Returns a short human-readable status summary for logging.

Important current limitation:

- only one provider is treated as the active `primary` provider
- this is fine for motion-only today
- it should evolve into a real status aggregator when multiple devices become active

## 9.8 `core/grpc_server.py`

Class: `MachineControlServicer`

Methods:

- `SendCommand(request, context)`  
  Receives command RPCs, routes them, and returns `CommandReply`.
- `GetStatus(request, context)`  
  Returns the current machine status snapshot.
- `SubscribeEvents(request, context)`  
  Streams queued events and periodic heartbeats.

Function:

- `build_grpc_server(servicer)`  
  Creates the configured gRPC server instance.

## 9.9 `devices/motion/module.py`

Class: `MotionModule`

Purpose:

- creates the motion status model, ROS adapter, and command handler
- registers motion handlers with `CommandRouter`
- registers motion status with `StatusRegistry`

## 9.10 `devices/motion/status.py`

Classes:

- `AxisState`
- `MotionStatusModel`

`AxisState` methods:

- `__init__(name)`
- `update_from_joint_state(pos_mm, vel_mm_s, state_code)`
- `to_proto()`

`MotionStatusModel` methods:

- `__init__()`
- `get_axis(name)`
- `describe_status()`
- `make_status()`

Purpose:

- cache current per-axis state
- derive machine status from ROS feedback

## 9.11 `devices/motion/command_handler.py`

Class: `MotionCommandHandler`

Methods:

- `register(router)`
- `handle_axis_control(cmd)`
- `handle_axis_motion(cmd)`
- `handle_machine(cmd)`
- `_push_state_changed_event()`

Purpose:

- own the meaning of motion commands
- validate local state before issuing ROS actions
- update cached state when commands change expected behavior

## 9.12 `devices/motion/ros_adapter.py`

Class: `MotionRosAdapter`

Methods:

- `__init__(node, model, event_bus)`
- `_on_axis_error(msg, axis_name)`
- `_check_axis_transitions(axis, prev_code, new_code)`
- `_update_machine_state()`
- `_on_gantry_state(msg)`
- `call_trigger(service_path)`
- `publish_abs_move(axis_name, pos_mm)`
- `publish_rel_move(axis_name, delta_mm)`
- `set_jog_param(param_name, vel_counts)`

Purpose:

- create the ROS clients, publishers, and subscriptions used by the motion module
- transform ROS feedback into cached state and gRPC events

## 10. Extension Guide

This package was intentionally organized for future devices.

Recommended future device layout:

```text
nxs_grpc_server/
  nxs_grpc_server/
    devices/
      vision/
        module.py
        command_handler.py
        ros_adapter.py
        status.py
      io/
        module.py
        command_handler.py
        ros_adapter.py
        status.py
      safety/
        module.py
        command_handler.py
        ros_adapter.py
        status.py
```

Recommended rules:

- keep `machine_control_server.py` bootstrap-only
- keep `ros_gateway.py` composition-only
- keep `core` device-agnostic
- keep device-specific ROS wiring inside each device's `ros_adapter.py`
- keep device command meaning inside each device's `command_handler.py`
- keep device state inside each device's `status.py`

Recommended steps to add a device:

1. Create a new module directory under `devices/`.
2. Add `status.py`, `ros_adapter.py`, `command_handler.py`, and `module.py`.
3. Register new protobuf payload handlers in the device module.
4. Register the device module in `MachineControlNode`.
5. Extend status aggregation once more than one device must contribute to the public machine status.

## 11. Current Design Constraints

- The current public status is motion-centric.
- `StatusRegistry` currently returns a single primary provider.
- The current motion module only maps `LF_X` and `LF_Y` to `gantry0`.
- The gRPC layer assumes the upstream TP gantry controller is already active.

## 12. Related Documents

- `gantry_bridge/docs/TP_GANTRY_CONTROLLER_MANUAL.md`
- `gantry_bridge/docs/gantry_bridge_user_manual.md`
- `gantry_bridge/docs/RSI_ROS2_Integration_Manual.md`

