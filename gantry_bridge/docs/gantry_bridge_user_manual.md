# Gantry Bridge — Technical User Manual

**Package:** `gantry_bridge`  
**Node:** `gantry_controller`  
**ROS 2 Distribution:** Humble (or later)  
**RapidCode Version:** 11.0.0.0  
**Drive:** MOONS' M56S-EC (EtherCAT)  
**Date:** February 2026  

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Hardware & Software Requirements](#2-hardware--software-requirements)
3. [Architecture](#3-architecture)
4. [Configuration Reference](#4-configuration-reference)
5. [ROS 2 Interface Reference](#5-ros-2-interface-reference)
6. [Build & Run](#6-build--run)
7. [Normal Operation Workflow](#7-normal-operation-workflow)
8. [Software Travel Limits](#8-software-travel-limits)
9. [Motion Parameters](#9-motion-parameters)
10. [Feedback](#10-feedback)
11. [Fault Handling & Recovery](#11-fault-handling--recovery)
12. [Troubleshooting](#12-troubleshooting)
13. [Internal Method Reference](#13-internal-method-reference)

---

## 1. System Overview

`gantry_bridge` is a ROS 2 Python package that acts as a bridge between ROS 2 and the RSI (Rapid Software Interface) RapidCode motion controller SDK. It exposes a clean ROS 2 interface (services + topics) to control a single-axis EtherCAT gantry motor, while all low-level motion control (CSP mode, S-curve profiling, software limits, fault handling) is handled by RSI via the RapidCode API.

```
┌───────────────────────────────────────────────────────────┐
│                      ROS 2 Layer                          │
│                                                           │
│  /gantry/enable         (service)  ──┐                    │
│  /gantry/disable        (service)  ──┤                    │
│  /gantry/stop           (service)  ──┼──► gantry_controller_node
│  /gantry/clear_fault    (service)  ──┤                    │
│  /gantry/target_position (topic)  ──┘                    │
│  /gantry/state           (topic) ◄────────────────────── │
└───────────────────────────────────────────────┬───────────┘
                                                │ RapidCode API
                                                ▼
┌───────────────────────────────────────────────────────────┐
│              RSI RMP MotionController                     │
│              (real-time EtherCAT master)                  │
└───────────────────────────────────────────────┬───────────┘
                                                │ EtherCAT
                                                ▼
┌───────────────────────────────────────────────────────────┐
│              MOONS' M56S-EC Servo Drive                   │
│              CSP mode  |  10000 counts/rev                │
└───────────────────────────────────────────────────────────┘
```

---

## 2. Hardware & Software Requirements

### Hardware

| Component | Details |
|---|---|
| Gantry motor drive | MOONS' M56S-EC (EtherCAT) |
| Motion controller | RSI RMP (EtherCAT master) |
| Communication | EtherCAT (real-time) |
| Host PC | Linux (Ubuntu 22.04 recommended) |

### Software

| Dependency | Version / Notes |
|---|---|
| ROS 2 | Humble or later |
| Python | 3.10+ |
| RapidCode SDK | 11.0.0.0 (`/rsi/examples/Python`) |
| `rclpy` | ROS 2 Python client |
| `std_msgs` | `Float64` |
| `std_srvs` | `Trigger` |
| `sensor_msgs` | `JointState` |

### ROS 2 Package Dependencies (`package.xml`)

```xml
<depend>rclpy</depend>
<depend>std_msgs</depend>
<depend>std_srvs</depend>
<depend>sensor_msgs</depend>
```

---

## 3. Architecture

### Design Principle

> **ROS 2 is the master.**  
> All state transitions (enable, disable, stop, fault clear) are requested via ROS 2 **services**.  
> Motion commands are sent via a ROS 2 **topic**.  
> Feedback is published continuously via a ROS 2 **topic**.

### Node Startup Sequence

```
__init__()
  ├── Register services  (/enable, /disable, /stop, /clear_fault)
  ├── Register subscriber (/target_position)
  ├── Register publisher  (/state)
  └── connect_rmp()
        ├── MotionController.Create()
        ├── config.setup_controller()
        ├── AxisGet(0)
        └── _configure_limits()   ← sets RSI software travel limits
```

### Drive Control Mode

The drive must be in **CSP (Cyclic Synchronous Position) mode — DS402 mode 8** before any motion can occur. This is set automatically each time `/gantry/enable` is called:

```
/gantry/enable →  ClearFaults()
               →  OperationModeSet(CSP)
               →  AmpEnableSet(True)
               →  OperationModeGet() verify
```

---

## 4. Configuration Reference

All tunable parameters are module-level constants in  
`src/gantry_bridge/gantry_bridge/gantry_controller_node.py`:

### Motion Parameters

| Constant | Default | Unit | Description |
|---|---|---|---|
| `COUNTS_PER_REV` | `10000` | counts/rev | Electronic gearing — 1 commanded rev = 10000 counts. **Do not change to 65536.** |
| `DEFAULT_VELOCITY` | `5000` | counts/s | = 30 RPM `(5000 / 10000 × 60)` |
| `DEFAULT_ACCELERATION` | `5000` | counts/s² | Ramp-up rate |
| `DEFAULT_DECELERATION` | `5000` | counts/s² | Ramp-down rate |
| `DEFAULT_JERK_PERCENT` | `50` | % (0–100) | S-curve blend. `0` = trapezoidal, `100` = full S-curve |

### RPM ↔ Counts/s Conversion

$$\text{counts/s} = \frac{\text{RPM} \times \text{COUNTS\_PER\_REV}}{60}$$

Examples:

| RPM | counts/s |
|---|---|
| 6 | 1000 |
| 30 | 5000 |
| 60 | 10000 |
| 120 | 20000 |

### Software Travel Limits

| Constant | Default | Description |
|---|---|---|
| `SOFT_LIMIT_POS` | `200000` | Maximum positive position (counts). Default = +20 rev |
| `SOFT_LIMIT_NEG` | `-200000` | Minimum negative position (counts). Default = −20 rev |

### Feedback Rate

| Constant | Default | Description |
|---|---|---|
| `FEEDBACK_HZ` | `20.0` | Hz — rate at which `/gantry/state` is published |

---

## 5. ROS 2 Interface Reference

### 5.1 Services (State Control)

All services use `std_srvs/srv/Trigger` (no request fields).  
Response fields: `bool success`, `string message`.

#### `/gantry/enable`

| Field | Detail |
|---|---|
| **Action** | Clears faults → sets drive to CSP mode → enables amplifier |
| **Must be called before** | Any motion command |
| **Success response** | `"Amp enabled (took N ms)"` |
| **Failure response** | Error string from RapidCode |

```bash
ros2 service call /gantry/enable std_srvs/srv/Trigger
```

#### `/gantry/disable`

| Field | Detail |
|---|---|
| **Action** | Disables amplifier (motor de-energised) |
| **Success response** | `"Amp disabled"` |

```bash
ros2 service call /gantry/disable std_srvs/srv/Trigger
```

#### `/gantry/stop`

| Field | Detail |
|---|---|
| **Action** | Immediately stops all motion (controlled deceleration) |
| **Success response** | `"Motion stopped"` |
| **Note** | Axis stays enabled after stop |

```bash
ros2 service call /gantry/stop std_srvs/srv/Trigger
```

#### `/gantry/clear_fault`

| Field | Detail |
|---|---|
| **Action** | Clears RapidCode/drive faults only — does **not** re-enable |
| **Success response** | `"Faults cleared"` |
| **Typical use** | After a software limit E-STOP or drive fault |

```bash
ros2 service call /gantry/clear_fault std_srvs/srv/Trigger
```

---

### 5.2 Topic — Motion Command

#### `/gantry/target_position`

| Field | Detail |
|---|---|
| **Message type** | `std_msgs/msg/Float64` |
| **Direction** | Subscribe (node receives) |
| **Unit** | Encoder counts (absolute position) |
| **Motion profile** | S-curve using DEFAULT_VELOCITY / ACCELERATION / DECELERATION / JERK_PERCENT |

**Pre-conditions (checked before motion):**
1. Axis must be initialized
2. Target must be within `[SOFT_LIMIT_NEG, SOFT_LIMIT_POS]`
3. Axis state must be `RSIStateIDLE` (i.e. enabled and not faulted)
4. Target must differ from current position by ≥ 1 count

```bash
# Move to 10000 counts (1 revolution)
ros2 topic pub --once /gantry/target_position std_msgs/msg/Float64 "data: 10000.0"

# Move to home (0)
ros2 topic pub --once /gantry/target_position std_msgs/msg/Float64 "data: 0.0"

# Move to 5 revolutions
ros2 topic pub --once /gantry/target_position std_msgs/msg/Float64 "data: 50000.0"
```

---

### 5.3 Topic — Feedback

#### `/gantry/state`

| Field | Detail |
|---|---|
| **Message type** | `sensor_msgs/msg/JointState` |
| **Direction** | Publish (node sends) |
| **Rate** | 20 Hz (configurable via `FEEDBACK_HZ`) |
| **Joint name** | `"gantry_axis"` |

**Message fields:**

| Field | Content | Unit |
|---|---|---|
| `header.stamp` | ROS timestamp | — |
| `name[0]` | `"gantry_axis"` | — |
| `position[0]` | Actual encoder position | counts |
| `velocity[0]` | Actual encoder velocity | counts/s |
| `effort` | Empty (not used) | — |

```bash
ros2 topic echo /gantry/state
```

---

## 6. Build & Run

### 6.1 Build

```bash
cd ~/ros2_ws
colcon build --packages-select gantry_bridge
source install/setup.bash
```

### 6.2 Run the Node

```bash
ros2 run gantry_bridge gantry_controller
```

### Expected Startup Output

```
[INFO] Connecting to RMP MotionController...
[INFO] RapidCode Version=11.0.0.0  Serial=713113133  AxisCount=1
[INFO] OperationModeSet(CSP) sent via axis PDO      ← optional, during _configure_limits
[INFO] [LIMITS] Software limits enabled — NEG=-200000 counts (-20.0 rev)  POS=200000 counts (20.0 rev)  action=E_STOP
[INFO] RMP connected and Axis0 acquired successfully.
[INFO] gantry_controller_node READY
         Services : /gantry/enable  /gantry/disable  /gantry/stop  /gantry/clear_fault
         Command  : /gantry/target_position  (std_msgs/Float64, absolute counts)
         Feedback : /gantry/state            (sensor_msgs/JointState)
```

---

## 7. Normal Operation Workflow

```
1. Launch node
      └─► RSI connects, software limits applied

2. Call /gantry/enable
      └─► ClearFaults → CSP mode → AmpEnabled

3. Publish /gantry/target_position
      └─► Pre-checks (limits, state, zero-delta)
      └─► MoveSCurve() sent to RMP
      └─► Motion monitor logs position every 200 ms for 5 s

4. Monitor /gantry/state (20 Hz)
      └─► position, velocity

5. Call /gantry/stop  (any time during motion)

6. Call /gantry/disable  (when finished)
```

### Minimal working example (3 terminals)

**Terminal 1 — run node:**
```bash
source ~/ros2_ws/install/setup.bash
ros2 run gantry_bridge gantry_controller
```

**Terminal 2 — monitor feedback:**
```bash
source ~/ros2_ws/install/setup.bash
ros2 topic echo /gantry/state
```

**Terminal 3 — control:**
```bash
source ~/ros2_ws/install/setup.bash

# Enable
ros2 service call /gantry/enable std_srvs/srv/Trigger

# Move 1 revolution forward
ros2 topic pub --once /gantry/target_position std_msgs/msg/Float64 "data: 10000.0"

# Move back to home
ros2 topic pub --once /gantry/target_position std_msgs/msg/Float64 "data: 0.0"

# Disable
ros2 service call /gantry/disable std_srvs/srv/Trigger
```

---

## 8. Software Travel Limits

### Overview

Travel limits are enforced at **two independent layers**:

| Layer | Where | Mechanism |
|---|---|---|
| **ROS-side pre-check** | `_on_target_position()` | Rejects command before sending to RMP. Motor never moves. |
| **RSI firmware** | RMP real-time controller | E-STOP triggered if commanded position crosses limit during motion |

### RSI API Used

```python
# Positive (high) limit
axis.SoftwarePosLimitTriggerValueSet(SOFT_LIMIT_POS)
axis.SoftwarePosLimitActionSet(RSIAction_RSIActionE_STOP)

# Negative (low) limit
axis.SoftwareNegLimitTriggerValueSet(SOFT_LIMIT_NEG)
axis.SoftwareNegLimitActionSet(RSIAction_RSIActionE_STOP)
```

### Changing the Limits

Edit `gantry_controller_node.py` lines 28–29:

```python
SOFT_LIMIT_POS =  200000   # change to your maximum stroke (counts)
SOFT_LIMIT_NEG = -200000   # change to your minimum stroke (counts)
```

Then rebuild:
```bash
colcon build --packages-select gantry_bridge && source install/setup.bash
```

### Counts ↔ Revolutions

$$\text{limit\_counts} = \text{revolutions} \times \text{COUNTS\_PER\_REV}$$

| Revolutions | Counts |
|---|---|
| ±5 | ±50000 |
| ±10 | ±100000 |
| ±20 | ±200000 |

### Recovery After RSI Limit E-STOP

```bash
ros2 service call /gantry/clear_fault std_srvs/srv/Trigger
ros2 service call /gantry/enable std_srvs/srv/Trigger
# Then send a position WITHIN limits
ros2 topic pub --once /gantry/target_position std_msgs/msg/Float64 "data: 0.0"
```

---

## 9. Motion Parameters

### S-Curve Profile

The node uses `MoveSCurve()` for all absolute position moves. The profile shape is controlled by four parameters:

```
Velocity
  ^
  |      _______________
  |     /               \
  |    /                 \
  |___/                   \___
  |
  +---------------------------------> Time
       accel    constant    decel
```

With `DEFAULT_JERK_PERCENT = 50`, the ramp transitions are smoothed (S-curve blending). `0%` gives a pure trapezoidal profile and `100%` gives maximum S-curve smoothing.

### Changing Motion Parameters

Edit the constants in `gantry_controller_node.py`:

```python
DEFAULT_VELOCITY     = 5000    # counts/s  → see RPM table above
DEFAULT_ACCELERATION = 5000    # counts/s²
DEFAULT_DECELERATION = 5000    # counts/s²
DEFAULT_JERK_PERCENT = 50      # 0–100
```

Rebuild after any change:
```bash
colcon build --packages-select gantry_bridge && source install/setup.bash
```

---

## 10. Feedback

### Motion Monitor

After every `MoveSCurve()` command, the node automatically starts an internal monitor that logs axis state every **200 ms** for **5 seconds** (25 ticks):

```
[MONITOR 01/25] pos=500   moved=+500 counts (0.0500 rev)  state=RSIStateIDLE  done=False
[MONITOR 02/25] pos=1200  moved=+1200 counts (0.1200 rev) state=RSIStateIDLE  done=False
...
[MONITOR 25/25] pos=10000 moved=+10000 counts (1.0000 rev) state=RSIStateIDLE done=True
[MONITOR] Done.
```

### JointState Feedback

The `/gantry/state` topic publishes at `FEEDBACK_HZ = 20 Hz`:

```yaml
header:
  stamp:
    sec: 1772086800
    nanosec: 0
name: [gantry_axis]
position: [10000.0]    # actual encoder position (counts)
velocity: [250.0]      # actual velocity (counts/s)
effort: []
```

---

## 11. Fault Handling & Recovery

### Common Fault Scenarios

| Fault | Cause | Recovery |
|---|---|---|
| Software limit E-STOP | Target reached RSI limit during motion | `clear_fault` → `enable` → move within limits |
| ROS pre-check rejection | Published target outside `[NEG, POS]` | Send a valid target — no axis state change needed |
| Amp enable timeout | Drive not ready within 1000 ms | Check EtherCAT link, drive power, firmware state |
| CSP mode not confirmed | Drive PDO mismatch | Check ESI PDO mapping in drive configuration |
| `Axis not initialized` | Node started but RMP connection failed | Check `/rsi/examples/Python` path, RMP service, EtherCAT |

### General Recovery Procedure

```bash
# 1. Clear any existing faults
ros2 service call /gantry/clear_fault std_srvs/srv/Trigger

# 2. Re-enable
ros2 service call /gantry/enable std_srvs/srv/Trigger

# 3. Move to a safe known position
ros2 topic pub --once /gantry/target_position std_msgs/msg/Float64 "data: 0.0"
```

### Safe Shutdown

On `Ctrl+C` or node shutdown, the node automatically:
1. Calls `AmpEnableSet(False)` — motor de-energised
2. Calls `controller.Delete()` — releases RMP resources

---

## 12. Troubleshooting

### Node fails to start — `ModuleNotFoundError`

**Symptom:**
```
ModuleNotFoundError: No module named '_imports'
```
**Fix:** Verify that `/rsi/examples/Python` exists and contains `_imports.py`, `RapidCode.py`, `_config.py`.

---

### `[LIMITS] Failed to configure software limits`

**Symptom:**
```
[ERROR] [LIMITS] Failed to configure software limits: 'Axis' object has no attribute 'SoftwareLimitHighSet'
```
**Cause:** Wrong API method names.  
**Fix:** The correct RSI API is:
```python
axis.SoftwarePosLimitTriggerValueSet(value)
axis.SoftwarePosLimitActionSet(RSIAction_RSIActionE_STOP)
axis.SoftwareNegLimitTriggerValueSet(value)
axis.SoftwareNegLimitActionSet(RSIAction_RSIActionE_STOP)
```

---

### `/gantry/enable` fails — CSP mode not confirmed

**Symptom:**
```
[WARN] Drive mode = 1 (expected CSP=8)
```
**Cause:** Drive PDO mapping does not include object `0x6060` (Modes of Operation).  
**Fix:** Reconfigure the drive's EtherCAT PDO mapping to include object `0x6060/0x6061`.

---

### Motor does not move after enabling

**Checklist:**
1. `/gantry/state` position is updating → axis feedback is live
2. Axis state is `RSIStateIDLE` → check with `ros2 topic echo /gantry/state`
3. Target is within limits → check `SOFT_LIMIT_POS` / `SOFT_LIMIT_NEG`
4. Target differs from current position by ≥ 1 count

---

### Target rejected immediately

**Symptom:**
```
[ERROR] [TARGET] Rejected: 200001 exceeds positive limit 200000 counts (20.0 rev)
```
**Fix:** Either send a target within the limits, or increase `SOFT_LIMIT_POS` / `SOFT_LIMIT_NEG` in the source and rebuild.

---

## 13. Internal Method Reference

| Method | Description |
|---|---|
| `connect_rmp()` | Creates RMP MotionController, configures controller, acquires Axis 0, applies software limits |
| `_configure_limits()` | Sets RSI `SoftwarePosLimit` / `SoftwareNegLimit` trigger values and E_STOP actions |
| `_publish_feedback()` | Publishes `JointState` at `FEEDBACK_HZ` — called by timer |
| `_svc_enable()` | Service handler: `ClearFaults → CSP mode → AmpEnableSet(True)` |
| `_svc_disable()` | Service handler: `AmpEnableSet(False)` |
| `_svc_stop()` | Service handler: `axis.Stop()` |
| `_svc_clear_fault()` | Service handler: `axis.ClearFaults()` |
| `_on_target_position()` | Subscriber handler: limit pre-check → state check → `MoveSCurve()` |
| `_set_drive_mode_csp()` | Sends CSP mode via PDO `OperationModeSet()` |
| `_verify_drive_mode()` | Reads back `OperationModeGet()` and confirms CSP |
| `_get_network_node()` | Returns first EtherCAT NetworkNode (utility) |
| `_start_motion_monitor()` | Starts 200 ms timer for 5 s post-move logging |
| `_monitor_callback()` | Logs position/state/done every 200 ms (25 ticks max) |
| `shutdown()` | Disables amp and deletes RMP controller on node exit |

---

## Appendix A — Quick Reference Card

```
┌─────────────────────────────────────────────────────────────┐
│  GANTRY CONTROLLER — QUICK REFERENCE                        │
├─────────────────────────────────────────────────────────────┤
│  SERVICES                                                   │
│  ros2 service call /gantry/enable      std_srvs/srv/Trigger │
│  ros2 service call /gantry/disable     std_srvs/srv/Trigger │
│  ros2 service call /gantry/stop        std_srvs/srv/Trigger │
│  ros2 service call /gantry/clear_fault std_srvs/srv/Trigger │
├─────────────────────────────────────────────────────────────┤
│  MOTION COMMAND (absolute counts)                           │
│  ros2 topic pub --once /gantry/target_position \            │
│    std_msgs/msg/Float64 "data: 10000.0"                     │
├─────────────────────────────────────────────────────────────┤
│  FEEDBACK                                                   │
│  ros2 topic echo /gantry/state                              │
├─────────────────────────────────────────────────────────────┤
│  UNIT CONVERSIONS  (COUNTS_PER_REV = 10000)                 │
│  1 rev  =  10 000 counts                                    │
│  1 RPM  =  166.7 counts/s                                   │
│  30 RPM =  5 000 counts/s  (DEFAULT_VELOCITY)               │
├─────────────────────────────────────────────────────────────┤
│  LIMITS  (edit lines 28–29, then rebuild)                   │
│  SOFT_LIMIT_POS =  200000   (+20 rev)                       │
│  SOFT_LIMIT_NEG = -200000   (-20 rev)                       │
└─────────────────────────────────────────────────────────────┘
```

---

## Appendix B — File Structure

```
ros2_ws/
└── src/
    └── gantry_bridge/
        ├── package.xml
        ├── setup.py
        ├── docs/
        │   └── gantry_bridge_user_manual.md   ← this file
        └── gantry_bridge/
            ├── __init__.py
            └── gantry_controller_node.py      ← main node
```
