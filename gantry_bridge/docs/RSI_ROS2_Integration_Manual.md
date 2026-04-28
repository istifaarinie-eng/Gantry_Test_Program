# RSI RapidCode + ROS 2 Integration — Technical User Manual

**Package:** `gantry_bridge`  
**ROS 2 Distro:** Jazzy  
**RapidCode Version:** 11.0.0.0  
**Drive:** MOONS' M56S-EC EtherCAT Servo Drive  
**Motor:** MOONS' SM3H-062ATNPV Servo Motor  
**Platform:** Linux (Ubuntu, x86-64)  
**Date:** February 2026

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Hardware & Software Requirements](#2-hardware--software-requirements)
3. [Architecture](#3-architecture)
4. [File Structure](#4-file-structure)
5. [Configuration Reference](#5-configuration-reference)
6. [Build & Installation](#6-build--installation)
7. [Running the Node](#7-running-the-node)
8. [ROS 2 Interface Reference](#8-ros-2-interface-reference)
9. [Command Reference](#9-command-reference)
10. [Motion Parameter Specification](#10-motion-parameter-specification)
11. [DS402 Drive State Machine](#11-ds402-drive-state-machine)
12. [Step-by-Step Operating Procedure](#12-step-by-step-operating-procedure)
13. [Diagnostics & Troubleshooting](#13-diagnostics--troubleshooting)
14. [Known Issues & Solutions](#14-known-issues--solutions)
15. [Extending the Bridge](#15-extending-the-bridge)

---

## 1. System Overview

This package (`gantry_bridge`) provides a ROS 2 node that acts as a bridge between the RSI RapidCode motion controller API and the ROS 2 ecosystem. It allows any ROS 2 node, application, or terminal to:

- **Control** a servo motor axis over EtherCAT via high-level string commands
- **Monitor** real-time position feedback and axis state at 20 Hz
- **Diagnose** the EtherCAT drive's DS402 state machine, operation mode, and faults

```
┌─────────────────────────────────────────────────────────────┐
│                        ROS 2 Layer                          │
│                                                             │
│  /gantry/command  ──►  gantry_controller_node  ──►  /gantry/position  │
│  (std_msgs/String)          │               (std_msgs/Float64)         │
│                             │               /gantry/enabled            │
│                             │               (std_msgs/Bool)            │
└─────────────────────────────┼───────────────────────────────┘
                              │ RapidCode Python API
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                RSI RMP Motion Controller                    │
│         (EtherCAT Master, 1 ms cycle, CPU core 3)          │
└─────────────────────────────┼───────────────────────────────┘
                              │ EtherCAT (NIC: enp0s31f6)
                              ▼
┌─────────────────────────────────────────────────────────────┐
│       MOONS' M56S-EC EtherCAT Servo Drive                   │
│       DS402 CSP Mode (Cyclic Synchronous Position)          │
└─────────────────────────────┼───────────────────────────────┘
                              │ Encoder + Power
                              ▼
                  MOONS' SM3H-062ATNPV Servo Motor
```

---

## 2. Hardware & Software Requirements

### 2.1 Hardware

| Component | Specification |
|---|---|
| PC | HP Precision 3650 Tower (or equivalent) |
| EtherCAT NIC | `enp0s31f6` (dedicated, no other traffic) |
| Servo Drive | MOONS' M56S-EC (VendorId `0x00000168`, ProductCode `0x1A`) |
| Servo Motor | MOONS' SM3H-062ATNPV |
| ESI File | `AMA Servo EtherCAT v3.4.20.xml` |
| Power Supply | 24 V DC logic + motor bus voltage per drive spec |

### 2.2 Software

| Component | Version / Detail |
|---|---|
| OS | Ubuntu 24.04 LTS (Jazzy base) |
| ROS 2 | Jazzy |
| Python | 3.12 |
| RapidCode | 11.0.0.0 (installed at `/rsi`) |
| RapidCode Python binding | `RapidCodePython.py` at `/rsi` |
| `std_msgs` | ROS 2 standard (Float64, Bool, String) |

### 2.3 Pre-conditions

- EtherCAT network must be configured in **RapidSetup** with the M56S-EC mapped to Axis 0.
- The NIC `enp0s31f6` must be dedicated to EtherCAT (no DHCP, no other traffic).
- RSI RMP firmware must be running (started by `MotionController.Create()`).
- `USE_HARDWARE = True` in `/rsi/examples/Python/_constants.py`.

---

## 3. Architecture

### 3.1 Node Lifecycle

```
rclpy.init()
    └─► GantryControllerNode.__init__()
            ├─► create_subscription("/gantry/command")
            ├─► create_publisher("/gantry/position")
            ├─► create_publisher("/gantry/enabled")
            ├─► connect_rmp()
            │       ├─► MotionController.Create()
            │       ├─► config.setup_controller()   ← _config.py
            │       └─► controller.AxisGet(0)
            └─► create_timer(50ms, _publish_feedback)
```

### 3.2 Command Flow

```
ros2 topic pub /gantry/command  "data: 'enable'"
        │
        ▼
on_command()
    ├─► axis.ClearFaults()
    ├─► axis.OperationModeSet(CSP)   ◄─── writes 0x6060=8 via PDO output
    ├─► axis.AmpEnableSet(True)      ◄─── DS402 state → Operation Enabled
    └─► axis.OperationModeGet()      ◄─── verify 0x6061=8
```

### 3.3 EtherCAT PDO Mapping (M56S-EC default)

| Direction | PDO Object | Contents |
|---|---|---|
| RxPDO `0x1600` (Master→Drive) | `0x6040` ControlWord | DS402 control |
| | `0x6060` Modes-of-Op | Operation mode (set to 8=CSP) |
| | `0x607A` Target Position | Commanded position (counts) |
| TxPDO `0x1A00` (Drive→Master) | `0x6041` StatusWord | DS402 state |
| | `0x6061` Mode Display | Active operation mode |
| | `0x6064` Position Actual | Encoder position (counts) |
| | Following Error | Position error |
| | Digital I/O | Limit switches, etc. |

> **Important:** Because `0x6060` is in the RxPDO, the RMP streams it every 1 ms EtherCAT cycle.  
> DS402 mode **must** be set via `axis.OperationModeSet()` (PDO API), **not** via `node.ServiceChannelWrite(0x6060)` (SDO), as the SDO write will be overridden by the next PDO frame.

---

## 4. File Structure

```
ros2_ws/
└── src/
    └── gantry_bridge/
        ├── package.xml                          # ROS 2 package manifest
        ├── setup.py                             # Python package setup
        ├── setup.cfg
        ├── resource/
        │   └── gantry_bridge
        ├── docs/
        │   └── RSI_ROS2_Integration_Manual.md   # ← this document
        └── gantry_bridge/
            ├── __init__.py
            └── gantry_controller_node.py        # main ROS 2 node

/rsi/examples/Python/
├── _constants.py    # hardware config: NIC, CPU affinity, USE_HARDWARE
├── _config.py       # axis config: COUNTS_PER_REV, UserUnits, tolerances
├── _helpers.py      # utilities: check_errors, start_the_network, enum_to_name
├── _imports.py      # auto-locates RapidCode, wires imports
└── axis-motion_servo.py   # standalone RSI servo test (reference)
```

---

## 5. Configuration Reference

### 5.1 `/rsi/examples/Python/_constants.py`

| Parameter | Default | Description |
|---|---|---|
| `RMP_PATH` | `"/rsi"` | Path to RapidCode install directory |
| `RMP_NIC_PRIMARY` | `"enp0s31f6"` | Linux EtherCAT NIC name |
| `RMP_CPU_AFFINITY` | `3` | CPU core for RMP firmware |
| `USE_HARDWARE` | `True` | `True` = real hardware; `False` = phantom axes |

### 5.2 `/rsi/examples/Python/_config.py`

| Parameter | Value | Description |
|---|---|---|
| `USER_UNITS` | `1` | 1 user unit = 1 encoder count (raw counts mode) |
| `COUNTS_PER_REV` | `10000` | Commanded counts/rev **after** M56S-EC electronic gearing. Do **not** change to raw encoder value (e.g. `65536` or `131072`). |
| `POSITION_TOLERANCE` | `100` counts | Fine and coarse position tolerance for `MotionDoneGet()` |
| Error Limit | `COUNTS_PER_REV × 2` = `20000` | Max following error before abort (±2 rev) |

### 5.3 `gantry_controller_node.py` constants

| Constant | Value | Description |
|---|---|---|
| `COUNTS_PER_REV` | `10000` | Must match `_config.py` |
| `FEEDBACK_HZ` | `20.0` | Position/state publish rate (Hz) |
| `DEFAULT_VELOCITY` | `5000` counts/s | 30 RPM default |
| `DEFAULT_ACCELERATION` | `5000` counts/s² | Reaches full speed in 1 s |
| `DEFAULT_DECELERATION` | `5000` counts/s² | Same as accel for symmetry |
| `DEFAULT_JERK_PERCENT` | `50` % | S-curve blend (0=trapezoidal, 100=full S-curve) |

---

## 6. Build & Installation

### 6.1 First-time setup

```bash
cd ~/ros2_ws
# Source ROS 2 environment
source /opt/ros/jazzy/setup.bash

# Build the package
colcon build --packages-select gantry_bridge

# Source the local overlay
source install/setup.bash
```

### 6.2 Rebuild after code changes

```bash
cd ~/ros2_ws
colcon build --packages-select gantry_bridge && source install/setup.bash
```

> **Note:** Always stop the running node **before** sourcing the new overlay, then restart it. Running the node from an old terminal without re-sourcing will execute the stale build.

---

## 7. Running the Node

### Terminal 1 — Start the node

```bash
source ~/ros2_ws/install/setup.bash
ros2 run gantry_bridge gantry_controller
```

Expected startup output:
```
[INFO] Connecting to RMP MotionController...
[INFO] RapidCode Version=11.0.0.0 Serial=713113133 AxisCount=1
Network Started
[INFO] RMP connected and Axis0 acquired successfully.
[INFO] gantry_controller_node READY (commands: enable, disable, move <abs>, mover <rel>, stop, status, info, diagnose)
```

### Terminal 2 — Send commands

```bash
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'enable'"
```

### Terminal 3 — Monitor position

```bash
ros2 topic echo /gantry/position    # Float64, counts, 20 Hz
ros2 topic echo /gantry/enabled     # Bool, True when axis is in IDLE state
```

---

## 8. ROS 2 Interface Reference

### 8.1 Subscribed Topics

| Topic | Type | Description |
|---|---|---|
| `/gantry/command` | `std_msgs/msg/String` | Text command string (see Section 9) |

### 8.2 Published Topics

| Topic | Type | Rate | Description |
|---|---|---|---|
| `/gantry/position` | `std_msgs/msg/Float64` | 20 Hz | `axis.ActualPositionGet()` in encoder counts |
| `/gantry/enabled` | `std_msgs/msg/Bool` | 20 Hz | `True` when axis state == `RSIStateIDLE` |

### 8.3 Topic QoS

All topics use the default ROS 2 QoS profile:
- Reliability: `RELIABLE`
- Durability: `VOLATILE`
- History: `KEEP_LAST(10)`

---

## 9. Command Reference

Commands are sent as plain text strings to `/gantry/command`.  
All position values are in **encoder counts** (`UserUnits = 1`).

### 9.1 enable

```
enable
```

Actions performed in order:
1. `axis.ClearFaults()` — clears any active drive faults
2. `axis.OperationModeSet(CSP)` — sets DS402 mode to Cyclic Synchronous Position (8) via PDO
3. `axis.AmpEnableSet(True, 1000)` — transitions DS402 state machine to **Operation Enabled**
4. Verifies `axis.OperationModeGet() == CSP`

### 9.2 disable

```
disable
```

Calls `axis.AmpEnableSet(False, 500)`. DS402 state transitions to **Switch On Disabled**.

### 9.3 move (absolute)

```
move <position> [velocity] [acceleration] [deceleration] [jerk_percent]
```

| Argument | Unit | Default | Description |
|---|---|---|---|
| `position` | counts | — | **Required.** Absolute target position |
| `velocity` | counts/s | `5000` (30 RPM) | Peak velocity |
| `acceleration` | counts/s² | `5000` | Ramp-up rate |
| `deceleration` | counts/s² | `5000` | Ramp-down rate |
| `jerk_percent` | % (0–100) | `50` | S-curve blend amount |

> **Note:** If the axis is already at `position`, the command is rejected with a warning. Use `mover` for relative moves.

Examples:
```bash
# Move to absolute position 10000 (1 revolution), default vel/accel
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'move 10000'"

# Move to 50000 counts at 100 RPM
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'move 50000 16667'"

# Return to home
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'move 0'"
```

### 9.4 mover (relative)

```
mover <delta> [velocity] [acceleration] [deceleration] [jerk_percent]
```

Same parameters as `move`, but `delta` is relative to **current position**.  
Uses `axis.MoveRelative()` internally.

Examples:
```bash
# Move 1 revolution forward from current position
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'mover 10000'"

# Move 1 revolution backward
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'mover -10000'"

# Move 5 revolutions at 60 RPM
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'mover 50000 10000'"
```

### 9.5 stop

```
stop
```

Calls `axis.Stop()`. Decelerates to zero using the current deceleration profile.

### 9.6 status

```
status
```

Logs to Terminal 1:
```
[STATUS] state=IDLE  pos=10000.0000  motion_done=True  ready_to_move=True
```

### 9.7 info

```
info
```

Logs axis configuration: UserUnits, actual/command position, error limits, tolerances, and suggested move commands based on `COUNTS_PER_REV`.

### 9.8 diagnose

```
diagnose
```

Reads drive state via SDO and logs:
- EtherCAT AL State (must be `OP`)
- DS402 StatusWord and decoded state (must be `Operation Enabled`)
- Mode of Operation display `0x6061` (must be `8 = CSP`)
- Error Register `0x1001` (must be `0x00`)
- Current command and actual positions

---

## 10. Motion Parameter Specification

### 10.1 Encoder / Unit Mapping

| Item | Value |
|---|---|
| Drive model | MOONS' M56S-EC |
| Raw encoder resolution (obj `0x2A0B`) | Hardware-dependent (e.g. 131072 counts/rev physical) |
| **Commanded unit after electronic gearing** | **10000 counts/rev** |
| `UserUnits` | `1` (raw counts, no scaling) |
| 1 revolution | `10000` counts |
| 1° of rotation | `~27.78` counts |

### 10.2 Velocity Conversion

$$\text{RPM} = \frac{\text{velocity (counts/s)} \times 60}{\text{COUNTS\_PER\_REV}}$$

$$\text{counts/s} = \frac{\text{RPM} \times \text{COUNTS\_PER\_REV}}{60}$$

| RPM | counts/s |
|---|---|
| 10 | 1667 |
| 30 *(default)* | 5000 |
| 60 | 10000 |
| 120 | 20000 |
| 300 | 50000 |

### 10.3 MoveSCurve Signature

```python
axis.MoveSCurve(position, velocity, acceleration, deceleration, jerk_percent)
```

| Parameter | Type | Unit | Range |
|---|---|---|---|
| `position` | float | counts | Any valid axis range |
| `velocity` | float | counts/s | > 0 |
| `acceleration` | float | counts/s² | > 0 |
| `deceleration` | float | counts/s² | > 0 |
| `jerk_percent` | float | % | 0–100 |

> **Critical:** `jerk_percent` is a **percentage (0–100)**, not an absolute jerk value.  
> Passing absolute values (e.g. `50000`) causes error: `Argument invalid :: {motion.c, line 9334}`.

### 10.4 MoveRelative Signature

```python
axis.MoveRelative(delta, velocity, acceleration, deceleration, jerk_percent)
```

Same parameter types as `MoveSCurve`. `delta` is added to the current command position.

---

## 11. DS402 Drive State Machine

The M56S-EC implements the CiA 402 state machine. The node automates transitions on `enable`.

```
Power On
    │
    ▼
Not Ready to Switch On
    │  (automatic)
    ▼
Switch On Disabled  ◄─── after disable / fault clear
    │  ControlWord bit 1 (Shutdown)
    ▼
Ready to Switch On
    │  ControlWord bit 0 (Switch On)
    ▼
Switched On
    │  ControlWord bit 3 (Enable Operation)
    ▼
Operation Enabled  ◄─── REQUIRED for motion commands
    │
    ▼  (fault occurs)
Fault Reaction Active
    │
    ▼
Fault  ◄─── ClearFaults() + re-enable clears this
```

### 11.1 StatusWord Bit Interpretation (key bits)

| Bit | Mask | Meaning |
|---|---|---|
| 0–3, 5–6 | `0x006F` | DS402 state encoding |
| 7 | `0x0080` | Warning active |
| 13 | `0x2000` | Following error |

---

## 12. Step-by-Step Operating Procedure

### 12.1 Normal Operation

**Step 1 — Build and source (first time or after code changes)**
```bash
cd ~/ros2_ws
colcon build --packages-select gantry_bridge
source install/setup.bash
```

**Step 2 — Start the node (Terminal 1)**
```bash
ros2 run gantry_bridge gantry_controller
```
Wait for: `gantry_controller_node READY`

**Step 3 — Enable the drive (Terminal 2)**
```bash
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'enable'"
```
Confirm: `Amp enabled (took ~36 ms)` and `Drive confirmed CSP mode`

**Step 4 — Verify drive state (optional but recommended)**
```bash
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'diagnose'"
```
Confirm: `DS402 State: [Operation Enabled]` and `Mode of Op: 8 (CSP)`

**Step 5 — Open position monitor (Terminal 3)**
```bash
ros2 topic echo /gantry/position
```

**Step 6 — Send motion commands (Terminal 2)**
```bash
# Relative move +1 revolution
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'mover 10000'"

# Return to home
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'move 0'"
```

**Step 7 — Disable and shutdown**
```bash
ros2 topic pub --once /gantry/command std_msgs/msg/String "data: 'disable'"
# Then Ctrl+C in Terminal 1
```
The shutdown handler automatically calls `AmpEnableSet(False)` and `controller.Delete()`.

---

## 13. Diagnostics & Troubleshooting

### 13.1 `status` command output guide

| Field | Expected | Problem if different |
|---|---|---|
| `state` | `IDLE` (after enable) | `FAULT` → re-send `enable`; `ERROR` → check hardware |
| `pos` | Changes during motion | Always 0 → TxPDO feedback not connected |
| `motion_done` | `False` during move, `True` after | Always `True` → move didn't start |
| `ready_to_move` | `True` | `False` → enable first |

### 13.2 `diagnose` command output guide

| Field | Expected | Problem if different |
|---|---|---|
| `Node AL State` | `OP` | `SAFEOP`, `PREOP` → EtherCAT network issue |
| `DS402 State` | `Operation Enabled` | Any other → `enable` not completed |
| `Mode of Op` | `8 (CSP)` | `0 (No mode)` → `OperationModeSet` not applied |
| `Error Register` | `0x00 (no error)` | Non-zero → drive fault; send `enable` to clear |
| `Cmd Position` | Increments on move | Stuck at 0 → RMP not generating trajectory |
| `Act Position` | Tracks `Cmd Position` | Stuck at 0 → PDO feedback not mapped |

### 13.3 Motion monitor (`mover`/`move` built-in)

After any move command, 25 log lines are printed over 5 seconds:
```
[MONITOR 01/25] pos=100   moved=+100  (0.0100 rev)  state=MOVING  done=False
```

| Pattern | Diagnosis |
|---|---|
| `pos` increments → closes in on target | Normal operation |
| `pos=0` all 25 ticks, `state=MOVING` | ActualPosition feedback not updating (PDO TxPDO issue) |
| `state=FAULT` on tick 1–3 | Following error or over-current; check drive fault code via `diagnose` |
| `pos` moves then stops early | Limit switch triggered or error limit hit |
| `done=True` immediately | Motor already at target; use `mover` for relative move |

---

## 14. Known Issues & Solutions

### 14.1 Motor does not move, `state=MOVING`, `pos=0` for 5 s

**Root cause:** DS402 operation mode is `0 (No mode)`. The drive ignores all target position PDO values when not in a valid mode.

**Solution:** The `enable` command now calls `axis.OperationModeSet(CSP)` before `AmpEnableSet`. If mode still shows `0` after enable, check:
- That `0x6060` (Modes-of-Op) is present in RxPDO `0x1600` in the ESI mapping
- That the drive firmware supports CSP (M56S-EC supports it per `0x6502 = 0x1DD`)

### 14.2 `Argument invalid :: {motion.c, line 9334}`

**Root cause:** Wrong `jerk` argument to `MoveSCurve`. Jerk must be a **percentage (0–100)**, not an absolute value.

**Solution:** Always pass `jerk_percent` in the range 0–100. The node defaults to `50`.

### 14.3 Node runs but uses old code after rebuild

**Root cause:** The running node process loaded the old `.pyc` bytecode. `source install/setup.bash` alone does not reload the running process.

**Solution:** Always `Ctrl+C` the running node, then re-source, then restart:
```bash
# Ctrl+C
source ~/ros2_ws/install/setup.bash
ros2 run gantry_bridge gantry_controller
```

### 14.4 `COUNTS_PER_REV` confusion (65536 vs 10000)

**Root cause:** The M56S-EC raw encoder (obj `0x2A0B`) may report `65536` or `131072` counts/rev, but the **commanded position unit** seen on `0x607A`/`0x6064` is always `10000` counts/rev due to internal electronic gearing.

**Rule:** Always use `COUNTS_PER_REV = 10000` in both `_config.py` and the node constants.

### 14.5 SDO write to `0x6060` overridden

**Root cause:** `0x6060` (Modes-of-Op) is mapped in RxPDO `0x1600`. The RMP writes this PDO frame every 1 ms, overwriting any SDO writes.

**Solution:** Use `axis.OperationModeSet()` which writes into the PDO output frame directly.

---

## 15. Extending the Bridge

### 15.1 Add velocity move

```python
elif cmd.startswith("movev "):
    parts = raw.split()
    vel = float(parts[1])
    self.axis.MoveVelocity(vel)
```

### 15.2 Add homing

```python
elif cmd == "home":
    self.axis.HomeMethodSet(RapidCode.RSIHomeMethod_RSIHomeMethodNEGATIVE_LIMIT)
    self.axis.HomeStart()
```

### 15.3 Publish velocity feedback

```python
vel_pub = self.create_publisher(Float64, "/gantry/velocity", 10)
# in _publish_feedback:
vel_msg = Float64()
vel_msg.data = self.axis.ActualVelocityGet()
vel_pub.publish(vel_msg)
```

### 15.4 Use custom ROS 2 message

Create `gantry_msgs/msg/GantryCommand.msg`:
```
string command        # enable / disable / move / mover / stop
float64 position      # counts
float64 velocity      # counts/s
float64 acceleration  # counts/s²
float64 deceleration  # counts/s²
float64 jerk_percent  # 0-100 %
```

### 15.5 Add action server for synchronous moves

Replace the topic-based command with a `rclpy.action` server so the caller can wait for `MotionDoneGet() == True` before receiving a result.

---

## Appendix A — Encoder / Speed Quick Reference

| Quantity | Formula | Example |
|---|---|---|
| 1 revolution | `10000` counts | `mover 10000` |
| N revolutions | `N × 10000` counts | `mover 50000` (5 rev) |
| Speed in RPM → counts/s | `RPM × 10000 / 60` | 60 RPM → `10000` cts/s |
| Speed in counts/s → RPM | `cts_s × 60 / 10000` | 5000 cts/s → 30 RPM |
| Angle in degrees → counts | `deg × 10000 / 360` | 90° → `2500` counts |

## Appendix B — RapidCode API Quick Reference

| Task | API Call |
|---|---|
| Create controller | `RapidCode.MotionController.Create(params)` |
| Get axis | `controller.AxisGet(index)` |
| Clear faults | `axis.ClearFaults()` |
| Set operation mode | `axis.OperationModeSet(RSIOperationMode_...)` |
| Get operation mode | `axis.OperationModeGet()` |
| Enable amplifier | `axis.AmpEnableSet(True, timeout_ms)` |
| Absolute S-curve move | `axis.MoveSCurve(pos, vel, accel, decel, jerk%)` |
| Relative S-curve move | `axis.MoveRelative(delta, vel, accel, decel, jerk%)` |
| Stop motion | `axis.Stop()` |
| Get actual position | `axis.ActualPositionGet()` |
| Get command position | `axis.CommandPositionGet()` |
| Check motion done | `axis.MotionDoneGet()` |
| Get axis state | `axis.StateGet()` → compare to `RSIState_RSIStateIDLE` |
| Read SDO | `node.ServiceChannelRead(index, subindex, bytes)` |
| Destroy controller | `controller.Delete()` |

---

*Generated from live commissioning session — RSI RapidCode 11.0.0.0 + ROS 2 Jazzy, February 2026.*
