#!/usr/bin/env python3
"""
GantrySequencer4G — motion-sequence layer for 4 gantries / 12 axes.

Owns ALL sequence logic for the 4-gantry system.  It is intentionally
decoupled from ROS2 infrastructure — it receives:

  gantries : list[list[Axis]]
      Outer list = 4 gantries.  Inner list = 3 axes per gantry [X, Y, Z].
      gantries[g][i] → Axis object for gantry g, axis index i.
  logger   : rclpy logger (or any object with .info / .warn / .error)
  cfg      : optional dict of motion parameters

Public API
----------
Per-gantry  (gantry_id = 0 … 3):
    svc_run_sequence(req, res, gantry_id)
    svc_run_full_sequence(req, res, gantry_id)
    svc_home(req, res, gantry_id)

Cross-gantry  (all 4 gantries at once):
    svc_home_all(req, res)
"""

import time as _time


class GantrySequencer4G:
    """
    Encapsulates all multi-step sequences for the 4-gantry / 12-axis system.

    Parameters
    ----------
    gantries : list[list[RapidCode.Axis]]
        4 groups of 3 axes.  gantries[g][0]=X  gantries[g][1]=Y  gantries[g][2]=Z
    logger : rclpy logger
        Shared with the parent node so all output appears in the same stream.
    cfg : dict, optional
        Motion parameter overrides.  Available keys::

            velocity      = 5000    # counts/s
            acceleration  = 5000    # counts/s²
            deceleration  = 5000    # counts/s²
            jerk_percent  = 50      # 0-100 %  (S-curve blend)
            home_position = 0.0     # absolute encoder counts for home
            seq_target    = 26.667  # default sequential move target (mm)
            full_pos      = 13.333  # default full-sequence positive target (mm)
            full_neg      =-13.333  # default full-sequence negative target (mm)
            timeout       = 30.0    # default motion timeout (seconds)
    """

    NUM_GANTRIES    = 4
    AXES_PER_GANTRY = 3
    AXIS_LABELS     = ["X", "Y", "Z"]
    COUNTS_PER_MM   = 750    # must match gantry_controller_node_4g.py

    def __init__(self, gantries, logger, cfg=None):
        if len(gantries) != self.NUM_GANTRIES:
            raise ValueError(
                f"GantrySequencer4G requires exactly {self.NUM_GANTRIES} "
                f"gantries, got {len(gantries)}"
            )
        for g, axes in enumerate(gantries):
            if len(axes) != self.AXES_PER_GANTRY:
                raise ValueError(
                    f"Gantry {g} must have exactly {self.AXES_PER_GANTRY} "
                    f"axes, got {len(axes)} "
                    f"(use None for unavailable axes)"
                )

        self.gantries = [list(axes) for axes in gantries]
        self.log      = logger

        _defaults = {
            "velocity":      5000,
            "acceleration":  5000,
            "deceleration":  5000,
            "jerk_percent":  50,
            "home_position": 0.0,
            "seq_target":    26.667,   # mm
            "full_pos":      13.333,   # mm
            "full_neg":     -13.333,   # mm
            "timeout":       30.0,
        }
        self.cfg = {**_defaults, **(cfg or {})}

    # ─────────────────────── Internal helpers ────────────────────────────────

    def _axes(self, gantry_id: int):
        """Return the 3-element axis list for *gantry_id*."""
        return self.gantries[gantry_id]

    def _label(self, gantry_id: int, axis_idx: int) -> str:
        return f"gantry{gantry_id}/{self.AXIS_LABELS[axis_idx]}"

    def _move_scurve(self, ax, target: float):
        """Non-blocking S-curve absolute move."""
        ax.MoveSCurve(
            target,
            self.cfg["velocity"],
            self.cfg["acceleration"],
            self.cfg["deceleration"],
            self.cfg["jerk_percent"],
        )

    def _wait_done(self, ax, label: str, timeout: float) -> float:
        """
        Poll MotionDoneGet() until done or timeout.
        Returns elapsed seconds.  Aborts axis and raises RuntimeError on timeout.
        """
        elapsed = 0.0
        while not ax.MotionDoneGet():
            _time.sleep(0.05)
            elapsed += 0.05
            if elapsed >= timeout:
                try:
                    ax.Abort()
                except Exception:
                    pass
                raise RuntimeError(
                    f"{label} motion timeout after {timeout:.0f}s"
                )
        return elapsed

    def _move_one(self, ax, label: str, target: float,
                  timeout: float, step_num=None):
        """
        Move *ax* to *target* and wait for completion.
        Returns (final_position, elapsed_seconds).
        """
        prefix = f"[SEQ step {step_num}]" if step_num is not None else "[MOVE]"
        self.log.info(f"{prefix} {label} → {target / self.COUNTS_PER_MM:.3f} mm")
        self._move_scurve(ax, target)
        elapsed = self._wait_done(ax, label, timeout)
        pos = ax.ActualPositionGet()
        self.log.info(f"{prefix} {label} DONE  pos={pos / self.COUNTS_PER_MM:.3f} mm  ({elapsed:.1f}s)")
        return pos, elapsed


        summary = "  ".join(
            "G{}=({})".format(
                g,
                ", ".join(f"{positions_per_gantry[g][i] / self.COUNTS_PER_MM:.3f} mm"
                          for i in range(self.AXES_PER_GANTRY))
            )
            for g in range(self.NUM_GANTRIES)
        )
        self.log.info(f"[{tag}] All done in {elapsed:.1f}s — {summary}")
        return positions_per_gantry, elapsed

    def _abort_gantry(self, gantry_id: int):
        """Best-effort abort on all 3 axes of one gantry."""
        for ax in self.gantries[gantry_id]:
            try:
                if ax is not None:
                    ax.Abort()
            except Exception:
                pass

    def _abort_all(self):
        """Best-effort abort on all 12 axes."""
        for g in range(self.NUM_GANTRIES):
            self._abort_gantry(g)

    def _gantry_ready(self, gantry_id: int, response) -> bool:
        """Return False and populate response if any axis of gantry_id is None."""
        if any(ax is None for ax in self.gantries[gantry_id]):
            response.success = False
            response.message = (
                f"gantry{gantry_id}: one or more axes not initialized"
            )
            return False
        return True

    def _all_ready(self, response) -> bool:
        """Return False and populate response if any of the 12 axes is None."""
        for g in range(self.NUM_GANTRIES):
            if not self._gantry_ready(g, response):
                return False
        return True

    # ─────────────────── Per-gantry sequence services ────────────────────────

    def svc_run_sequence(self, request, response, gantry_id: int):
        """
        /gantryN/run_sequence
        Move X → Y → Z sequentially to seq_target counts.
        Each axis waits for completion before the next starts.
        """
        if not self._gantry_ready(gantry_id, response):
            return response

        target  = self.cfg["seq_target"] * self.COUNTS_PER_MM
        timeout = self.cfg["timeout"]
        axes    = self._axes(gantry_id)

        try:
            results = []
            for step, (ax, lbl_idx) in enumerate(
                zip(axes, range(self.AXES_PER_GANTRY)), start=1
            ):
                label = self._label(gantry_id, lbl_idx)
                pos, t = self._move_one(ax, label, target, timeout, step_num=step)
                results.append(
                    f"{self.AXIS_LABELS[lbl_idx]}={pos / self.COUNTS_PER_MM:.3f} mm ({t:.1f}s)"
                )
            response.success = True
            response.message = (
                f"gantry{gantry_id} sequence complete — " + "  ".join(results)
            )
            self.log.info(f"[SEQ] {response.message}")
        except Exception as e:
            response.success = False
            response.message = f"gantry{gantry_id} sequence failed: {e}"
            self.log.error(f"[SEQ] {response.message}")
            self._abort_gantry(gantry_id)
        return response

    def svc_run_full_sequence(self, request, response, gantry_id: int):
        """
        /gantryN/run_full_sequence
        For each axis X → Y → Z:
            odd step  → +full_pos counts, wait done
            even step → full_neg counts, wait done
        Total 6 sequential steps per gantry.
        """
        if not self._gantry_ready(gantry_id, response):
            return response

        pos_mm  = self.cfg["full_pos"]
        neg_mm  = self.cfg["full_neg"]
        pos_t   = pos_mm * self.COUNTS_PER_MM
        neg_t   = neg_mm * self.COUNTS_PER_MM
        timeout = self.cfg["timeout"]
        axes    = self._axes(gantry_id)

        try:
            results = []
            step = 1
            for i, ax in enumerate(axes):
                label = self._label(gantry_id, i)
                pa, ta = self._move_one(ax, label, pos_t,  timeout, step_num=step)
                step  += 1
                pb, tb = self._move_one(ax, label, neg_t,  timeout, step_num=step)
                step  += 1
                results.append(
                    f"{self.AXIS_LABELS[i]}:{pos_mm:.3f} mm ({ta:.1f}s)→{neg_mm:.3f} mm ({tb:.1f}s)"
                )
            response.success = True
            response.message = (
                f"gantry{gantry_id} full sequence complete — "
                + "  ".join(results)
            )
            self.log.info(f"[FULL SEQ] {response.message}")
        except Exception as e:
            response.success = False
            response.message = f"gantry{gantry_id} full sequence failed: {e}"
            self.log.error(f"[FULL SEQ] {response.message}")
            self._abort_gantry(gantry_id)
        return response

    def svc_home(self, request, response, gantry_id: int):
        """
        /gantryN/home
        Home in safe order: Z → Y → X → home_position.
        Axes already at home (within 1 count) are skipped.
        Missing axes (None) are skipped automatically.
        """
        axes = self._axes(gantry_id)
        if all(ax is None for ax in axes):
            response.success = False
            response.message = f"gantry{gantry_id}: no axes available"
            return response

        home_mm     = self.cfg["home_position"]
        home_counts = home_mm * self.COUNTS_PER_MM
        timeout = self.cfg["timeout"]

        # Verify available axes are in IDLE or MOVING state before starting
        for i in [2, 1, 0]:
            ax    = axes[i]
            if ax is None:
                continue
            label = self._label(gantry_id, i)
            try:
                state_val  = ax.StateGet()
                state_name = str(state_val)
                try:
                    from _imports import helpers  # noqa
                    state_name = helpers.enum_to_name(state_val, "RSIState")
                except Exception:
                    pass
                # RSIState values: IDLE=4, MOVING=5  (numeric check as fallback)
                IDLE_STR   = "IDLE"
                MOVING_STR = "MOVING"
                if IDLE_STR not in state_name and MOVING_STR not in state_name:
                    response.success = False
                    response.message = (
                        f"{label} is not ready for homing "
                        f"(state={state_name}). "
                        f"Call /{gantry_id}/enable or clear_fault first."
                    )
                    self.log.warn(f"[HOME] {response.message}")
                    return response
            except Exception as e:
                self.log.warn(f"[HOME] {label} state check skipped: {e}")

        try:
            results = []
            # Retract Z first, then Y, then X
            for i in [2, 1, 0]:
                ax      = axes[i]
                if ax is None:
                    self.log.info(f"[HOME] {self._label(gantry_id, i)} not available — skipping")
                    results.insert(0, f"{self.AXIS_LABELS[i]}=skipped(N/A)")
                    continue
                label   = self._label(gantry_id, i)
                # Use command position so following error does not corrupt the check
                try:
                    current = ax.CommandPositionGet()
                except Exception:
                    current = ax.ActualPositionGet()
                if abs(current - home_counts) < 1.0:
                    self.log.info(f"[HOME] {label} already at home — skipping")
                    results.insert(0, f"{self.AXIS_LABELS[i]}=skipped")
                else:
                    self.log.info(
                        f"[HOME] {label} homing to {home_mm:.3f} mm  "
                        f"(current={current / self.COUNTS_PER_MM:.3f} mm)"
                    )
                    pos, t = self._move_one(ax, label, home_counts, timeout)
                    results.insert(0, f"{self.AXIS_LABELS[i]}={pos / self.COUNTS_PER_MM:.3f} mm ({t:.1f}s)")
            response.success = True
            response.message = (
                f"gantry{gantry_id} homed — " + "  ".join(results)
            )
            self.log.info(f"[HOME] {response.message}")
        except Exception as e:
            response.success = False
            response.message = f"gantry{gantry_id} home failed: {e}"
            self.log.error(f"[HOME] {response.message}")
            self._abort_gantry(gantry_id)
        return response

    def svc_home_axis(self, request, response, gantry_id: int, axis_idx: int):
        """
        /gantryN/axis{X|Y|Z}/home
        Home a single axis only — no sequence ordering applied.
        """
        axes = self._axes(gantry_id)
        ax = axes[axis_idx]
        label = self._label(gantry_id, axis_idx)

        if ax is None:
            response.success = False
            response.message = f"{label}: not available"
            return response

        home_mm = self.cfg["home_position"]
        home_counts = home_mm * self.COUNTS_PER_MM
        timeout = self.cfg["timeout"]

        # State check
        try:
            state_val = ax.StateGet()
            state_name = str(state_val)
            try:
                from _imports import helpers  # noqa
                state_name = helpers.enum_to_name(state_val, "RSIState")
            except Exception:
                pass
            if "IDLE" not in state_name and "MOVING" not in state_name:
                response.success = False
                response.message = (
                    f"{label} is not ready for homing (state={state_name}). "
                    f"Call enable or clear_fault first."
                )
                self.log.warn(f"[HOME AXIS] {response.message}")
                return response
        except Exception as e:
            self.log.warn(f"[HOME AXIS] {label} state check skipped: {e}")

        try:
            try:
                current = ax.CommandPositionGet()
            except Exception:
                current = ax.ActualPositionGet()

            if abs(current - home_counts) < 1.0:
                self.log.info(f"[HOME AXIS] {label} already at home — skipping")
                response.success = True
                response.message = f"{label} already at home"
                return response

            self.log.info(
                f"[HOME AXIS] {label} homing to {home_mm:.3f} mm  "
                f"(current={current / self.COUNTS_PER_MM:.3f} mm)"
            )
            pos, t = self._move_one(ax, label, home_counts, timeout)
            response.success = True
            response.message = (
                f"{label} homed — {pos / self.COUNTS_PER_MM:.3f} mm ({t:.1f}s)"
            )
            self.log.info(f"[HOME AXIS] {response.message}")
        except Exception as e:
            response.success = False
            response.message = f"{label} home failed: {e}"
            self.log.error(f"[HOME AXIS] {response.message}")
            try:
                ax.Abort()
            except Exception:
                pass
        return response

    # ─────────────────── Cross-gantry sequence services ──────────────────────

    def svc_home_all(self, request, response):
        """
        /all_gantries/home
        Home all gantries in reverse order: G3 → G2 → G1 → G0.
        Within each gantry: Z → Y → X.  Missing axes are skipped.
        """
        msgs, ok = [], True
        # Reverse order: retract the last gantry first
        for g in reversed(range(self.NUM_GANTRIES)):
            sub_res = self.svc_home(request.__class__(), response.__class__(), g)
            msgs.insert(0, f"gantry{g}: {'OK' if sub_res.success else 'FAIL'}")
            if not sub_res.success:
                ok = False
        response.success = ok
        response.message = "  |  ".join(msgs)
        self.log.info(f"[HOME ALL] {response.message}")
        return response
