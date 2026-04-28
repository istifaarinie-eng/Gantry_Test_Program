"""
LinkHou FT Sensor – EtherCAT driver (Python / pysoem).

Device parameters (from ESI XML M16-IO-R5-OID-Int32-LinkHou.xml):
  Vendor ID   : 0x00000B05
  Product Code: 0x000C7011
  Revision    : 0x00000001

TxPDO 0x1A02  (SM=3, 24 bytes – sensor → master):
  0x6020:01  FloatFx  DINT  (IEEE 754 float packed in int32)
  0x6020:02  FloatFy  DINT
  0x6020:03  FloatFz  DINT
  0x6020:04  FloatMx  DINT
  0x6020:05  FloatMy  DINT
  0x6020:06  FloatMz  DINT

RxPDO 0x1601  (SM=2, 4 bytes – master → sensor):
  0x7010:01  LED      DINT

Dependencies:
  pip install pysoem
"""

from __future__ import annotations

import logging
import struct
import threading
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

try:
    import pysoem
except ImportError as exc:
    raise ImportError(
        "pysoem is not installed. Install it with:  pip install pysoem"
    ) from exc

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Device constants
# ─────────────────────────────────────────────────────────────────────────────
VENDOR_ID    = 0x00000B05
PRODUCT_CODE = 0x000C7011
REVISION     = 0x00000001

# PDO byte sizes
TXPDO_SIZE = 24   # 6 × int32
RXPDO_SIZE =  4   # 1 × int32 (LED)

# PDO struct formats (little-endian, packed)
_TXPDO_FMT = "<6i"   # 6 signed int32 → Fx Fy Fz Mx My Mz
_RXPDO_FMT = "<i"    # 1 signed int32 → LED


# ─────────────────────────────────────────────────────────────────────────────
# Data classes
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class FTData:
    """6-axis Force/Torque measurement (SI: N and N·m)."""
    fx: float = 0.0
    fy: float = 0.0
    fz: float = 0.0
    mx: float = 0.0
    my: float = 0.0
    mz: float = 0.0


class DriverState(Enum):
    UNINITIALIZED = auto()
    INITIALIZING  = auto()
    OPERATIONAL   = auto()
    ERROR         = auto()
    STOPPED       = auto()


# ─────────────────────────────────────────────────────────────────────────────
# Driver
# ─────────────────────────────────────────────────────────────────────────────
class LinkHouFTDriver:
    """
    EtherCAT driver for the LinkHou FT Sensor using pysoem.

    Usage::

        driver = LinkHouFTDriver(interface="eth0", slave_pos=1, cycle_us=1000)
        if driver.init():
            driver.start()
            data = driver.get_ft_data()   # FTData(fx=..., fy=..., ...)
            driver.stop()

    ``init()`` / ``start()`` require raw-socket privileges
    (run as root or grant ``CAP_NET_RAW`` to the executable).
    """

    def __init__(
        self,
        interface: str = "eth0",
        slave_pos: int = 1,
        cycle_us: int = 1000,
    ) -> None:
        if slave_pos < 1:
            raise ValueError("slave_pos must be >= 1 (1-based EtherCAT position)")

        self._interface  = interface
        self._slave_pos  = slave_pos      # 1-based (converted to 0-based on access)
        self._cycle_us   = cycle_us
        self._cycle_s    = cycle_us / 1_000_000.0

        self._master: Optional[pysoem.Master] = None
        self._slave = None                 # shortcut to master.slaves[slave_pos-1]

        self._state = DriverState.UNINITIALIZED
        self._running = False
        self._cyclic_thread: Optional[threading.Thread] = None

        self._data_lock  = threading.Lock()
        self._ft_data    = FTData()
        self._led_cmd: int = 0

        self._missed_frames: int = 0
        self._missed_lock = threading.Lock()

    # ── Properties ────────────────────────────────────────────────────────────

    @property
    def state(self) -> DriverState:
        return self._state

    def is_running(self) -> bool:
        return self._running

    # ── Initialisation ────────────────────────────────────────────────────────

    def init(self) -> bool:
        """
        Open the EtherCAT socket, scan slaves, configure PDOs, enter OP.

        Returns True on success.  Must be called before start().
        Requires CAP_NET_RAW or root.
        """
        self._state = DriverState.INITIALIZING
        self._master = pysoem.Master()

        try:
            self._master.open(self._interface)
        except (ConnectionError, OSError) as exc:
            logger.error(
                "ec_init failed on interface '%s': %s  "
                "(check permissions – root or CAP_NET_RAW required)",
                self._interface, exc,
            )
            self._state = DriverState.ERROR
            return False

        slave_count = self._master.config_init()
        if slave_count == 0:
            logger.error("No EtherCAT slaves found on '%s'.", self._interface)
            self._master.close()
            self._state = DriverState.ERROR
            return False

        logger.info("Found %d EtherCAT slave(s).", slave_count)

        if self._slave_pos > slave_count:
            logger.error(
                "slave_pos=%d requested but only %d slave(s) found.",
                self._slave_pos, slave_count,
            )
            self._master.close()
            self._state = DriverState.ERROR
            return False

        self._slave = self._master.slaves[self._slave_pos - 1]

        # Identity check (warn-only to allow testing with substitute hardware)
        man = self._slave.man
        pid = self._slave.id
        if man != VENDOR_ID or pid != PRODUCT_CODE:
            logger.warning(
                "Slave %d identity mismatch!\n"
                "  Expected  vendor=0x%08X  product=0x%08X\n"
                "  Found     vendor=0x%08X  product=0x%08X",
                self._slave_pos, VENDOR_ID, PRODUCT_CODE, man, pid,
            )
        else:
            logger.info(
                "Slave %d identified as LinkHou FT Sensor (vendor=0x%08X product=0x%08X).",
                self._slave_pos, man, pid,
            )

        # Build IOmap and configure distributed clocks
        self._master.config_map()
        self._master.config_dc()

        # INIT → SAFE-OP
        if not self._master.state_check(pysoem.SAFEOP_STATE, timeout=50_000):
            logger.error("Slaves did not reach SAFE-OP state.")
            self._master.close()
            self._state = DriverState.ERROR
            return False

        # Pump a few frames, then request OPERATIONAL
        self._master.send_processdata()
        self._master.receive_processdata(2000)
        self._master.state = pysoem.OP_STATE
        self._master.write_state()

        # Wait for OPERATIONAL
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            self._master.send_processdata()
            self._master.receive_processdata(2000)
            if self._master.state_check(pysoem.OP_STATE, timeout=50_000):
                break
        else:
            logger.error("Slave(s) did not reach OPERATIONAL state.")
            self._master.close()
            self._state = DriverState.ERROR
            return False

        # Validate PDO sizes
        ibytes = len(self._slave.input)
        obytes = len(self._slave.output)
        if ibytes < TXPDO_SIZE:
            logger.error(
                "TxPDO size mismatch: got %d B, expected %d B. "
                "Wrong slave_pos or slave not mapped correctly.",
                ibytes, TXPDO_SIZE,
            )
            self._master.close()
            self._state = DriverState.ERROR
            return False
        if obytes < RXPDO_SIZE:
            logger.error(
                "RxPDO size mismatch: got %d B, expected %d B. "
                "Wrong slave_pos or slave not mapped correctly.",
                obytes, RXPDO_SIZE,
            )
            self._master.close()
            self._state = DriverState.ERROR
            return False

        logger.info(
            "OPERATIONAL.  TxPDO=%dB  RxPDO=%dB  cycle=%dµs",
            ibytes, obytes, self._cycle_us,
        )
        self._state = DriverState.OPERATIONAL
        return True

    # ── Start / stop ──────────────────────────────────────────────────────────

    def start(self) -> None:
        """Spawn the cyclic PDO thread.  Call after init()."""
        if self._state != DriverState.OPERATIONAL:
            raise RuntimeError(
                "start() called before successful init()"
            )
        self._running = True
        self._cyclic_thread = threading.Thread(
            target=self._cyclic_task,
            name="linkhou_ft_cyclic",
            daemon=True,
        )
        self._cyclic_thread.start()

    def stop(self) -> None:
        """Stop the cyclic thread and gracefully bring the slave to Safe-OP."""
        if not self._running:
            return

        self._running = False
        if self._cyclic_thread is not None:
            self._cyclic_thread.join(timeout=2.0)

        if self._master is not None:
            try:
                self._master.state = pysoem.SAFEOP_STATE
                self._master.write_state()
                self._master.state_check(pysoem.SAFEOP_STATE, timeout=50_000)
                self._master.close()
            except Exception:
                pass

        self._state = DriverState.STOPPED
        logger.info("Driver stopped.")

    # ── Thread-safe data access ───────────────────────────────────────────────

    def get_ft_data(self) -> FTData:
        """Return a snapshot of the latest F/T reading (thread-safe)."""
        with self._data_lock:
            return FTData(
                fx=self._ft_data.fx,
                fy=self._ft_data.fy,
                fz=self._ft_data.fz,
                mx=self._ft_data.mx,
                my=self._ft_data.my,
                mz=self._ft_data.mz,
            )

    def set_led(self, value: int) -> None:
        """Queue an LED command (object 0x7010:01) to be written next cycle."""
        with self._data_lock:
            self._led_cmd = int(value)

    def missed_frames(self) -> int:
        with self._missed_lock:
            return self._missed_frames

    def reset_missed_frames(self) -> None:
        with self._missed_lock:
            self._missed_frames = 0

    # ── Cyclic thread ─────────────────────────────────────────────────────────

    def _cyclic_task(self) -> None:
        next_wakeup = time.monotonic() + self._cycle_s

        while self._running:
            # ── Write outputs (LED) ──────────────────────────────────────────
            try:
                with self._data_lock:
                    led_val = self._led_cmd
                self._slave.output = struct.pack(_RXPDO_FMT, led_val)
            except Exception as exc:
                logger.debug("Output write error: %s", exc)

            # ── Exchange PDO frame ───────────────────────────────────────────
            try:
                self._master.send_processdata()
                wkc = self._master.receive_processdata(2000)
            except Exception as exc:
                logger.warning("PDO exchange error: %s", exc)
                wkc = 0

            # ── Read inputs (F/T data) ───────────────────────────────────────
            try:
                raw_bytes = self._slave.input
                if len(raw_bytes) >= TXPDO_SIZE:
                    ix, iy, iz, imx, imy, imz = struct.unpack_from(_TXPDO_FMT, raw_bytes)
                    # Raw counts in [-10000, 10000]; divide to get normalised [-1, 1]
                    fx  = ix  / 10000.0
                    fy  = iy  / 10000.0
                    fz  = iz  / 10000.0
                    mx  = imx / 10000.0
                    my  = imy / 10000.0
                    mz  = imz / 10000.0
                    with self._data_lock:
                        self._ft_data.fx = fx
                        self._ft_data.fy = fy
                        self._ft_data.fz = fz
                        self._ft_data.mx = mx
                        self._ft_data.my = my
                        self._ft_data.mz = mz
            except Exception as exc:
                logger.debug("Input read error: %s", exc)

            # ── Working-counter / state watchdog ─────────────────────────────
            # Expected WKC = 3 (1 × RxPDO confirmed + 1 × TxPDO confirmed = 2
            # per slave in SOEM's default counting, but LinkHou uses SM2+SM3
            # so the master typically sees WKC = 3).
            if wkc < 3:
                with self._missed_lock:
                    self._missed_frames += 1

            if self._slave.state != pysoem.OP_STATE:
                logger.warning(
                    "Slave left OPERATIONAL (state=0x%02X). Attempting recovery…",
                    self._slave.state,
                )
                if not self._recover_to_operational():
                    logger.error("Recovery failed. Stopping driver.")
                    self._state = DriverState.ERROR
                    self._running = False
                    break

            # ── Rate limiter ─────────────────────────────────────────────────
            sleep_time = next_wakeup - time.monotonic()
            if sleep_time > 0:
                time.sleep(sleep_time)
            next_wakeup += self._cycle_s

    # ── Error recovery ────────────────────────────────────────────────────────

    def _recover_to_operational(self) -> bool:
        try:
            self._slave.state = pysoem.SAFEOP_STATE
            self._master.write_state()
            self._master.state_check(pysoem.SAFEOP_STATE, timeout=50_000)

            self._slave.state = pysoem.OP_STATE
            self._master.write_state()

            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                self._master.send_processdata()
                self._master.receive_processdata(2000)
                if self._master.state_check(pysoem.OP_STATE, timeout=50_000):
                    return True
            return self._slave.state == pysoem.OP_STATE
        except Exception as exc:
            logger.error("Recovery exception: %s", exc)
            return False


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

# _int_to_float removed: sensor sends raw counts, not IEEE 754 floats
