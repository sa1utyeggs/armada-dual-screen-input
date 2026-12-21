"""Safe single-finger tap-and-drag state machine for touchpad mode.

Protocol:
  1. A clean single-finger tap arms a short window (300 ms).
  2. If a single finger lands again within that window and near the tap point,
     it enters PENDING without pressing BTN_LEFT yet (preserving normal double-clicks).
  3. Once that finger moves past the deadzone AND past the first tap's 20 ms
     async release window (35 ms safety margin), BTN_LEFT is pressed (DRAGGING).
  4. Lifting the dragging finger, or any cancel/collapse/unmap/mode-change,
     unconditionally releases BTN_LEFT exactly once.
"""
from __future__ import annotations

import math
from typing import Callable


ARM_WINDOW_S = 0.30
ARM_MAX_DIST_PX = 120.0
TAP_MAX_DURATION_S = 0.25
TAP_MAX_EXCURSION_PX = 22.0
DRAG_START_DIST_PX = 12.0
FIRST_TAP_GUARD_S = 0.035


class TapAndDrag:
    """Tracks single-finger tap-and-drag without risking stuck buttons or broken double-clicks."""

    def __init__(
        self,
        *,
        press_left: Callable[[], None],
        release_left: Callable[[], None],
    ) -> None:
        self._press_left = press_left
        self._release_left = release_left
        self._active_tids: set[int] = set()
        self._candidate: tuple[int, float, float, float] | None = None  # (tid, x, y, t)
        self._candidate_max_dist = 0.0
        self._armed_until = 0.0
        self._armed_at = 0.0
        self._armed_pos = (0.0, 0.0)
        self._pending: tuple[int, float, float] | None = None  # (tid, start_x, start_y)
        self._dragging_tid: int | None = None
        self._button_held = False

    @property
    def dragging(self) -> bool:
        return self._button_held

    def on_down(
        self,
        tid: int,
        x: float,
        y: float,
        now: float,
        *,
        enabled: bool,
        external_button_held: bool = False,
    ) -> None:
        self._active_tids.add(tid)
        if not enabled or external_button_held:
            self._clear_non_dragging()
            return
        if self._button_held:
            # Already dragging: ignore additional fingers until the dragging finger lifts.
            return
        if len(self._active_tids) > 1:
            # Multi-touch (scroll / two-finger right-click): abort any pending tap-drag.
            self._clear_non_dragging()
            return
        if (
            self._armed_until > 0.0
            and now <= self._armed_until
            and math.hypot(x - self._armed_pos[0], y - self._armed_pos[1]) <= ARM_MAX_DIST_PX
        ):
            self._pending = (tid, x, y)
            self._armed_until = 0.0
            self._candidate = None
            return
        self._armed_until = 0.0
        self._pending = None
        self._candidate = (tid, x, y, now)
        self._candidate_max_dist = 0.0

    def on_move(self, tid: int, x: float, y: float, now: float) -> bool:
        """Return True on the exact transition into DRAGGING (so caller can suppress taps)."""
        if self._button_held:
            return False
        if self._pending is not None and self._pending[0] == tid:
            _, sx, sy = self._pending
            dist = math.hypot(x - sx, y - sy)
            if dist >= DRAG_START_DIST_PX and (now - self._armed_at) >= FIRST_TAP_GUARD_S:
                self._pending = None
                self._dragging_tid = tid
                self._button_held = True
                self._press_left()
                return True
            return False
        if self._candidate is not None and self._candidate[0] == tid:
            _, sx, sy, _ = self._candidate
            dist = math.hypot(x - sx, y - sy)
            if dist > self._candidate_max_dist:
                self._candidate_max_dist = dist
        return False

    def on_up(self, tid: int, now: float, *, enabled: bool) -> None:
        self._active_tids.discard(tid)
        if self._button_held and tid == self._dragging_tid:
            self._release()
            return
        if self._pending is not None and self._pending[0] == tid:
            # Second finger lifted before moving past deadzone: normal double-click.
            self._pending = None
            return
        if self._candidate is not None and self._candidate[0] == tid:
            _, sx, sy, st = self._candidate
            self._candidate = None
            if (
                enabled
                and not self._active_tids
                and (now - st) < TAP_MAX_DURATION_S
                and self._candidate_max_dist < TAP_MAX_EXCURSION_PX
            ):
                self._armed_at = now
                self._armed_until = now + ARM_WINDOW_S
                self._armed_pos = (sx, sy)

    def cancel(self) -> None:
        self._active_tids.clear()
        self._clear_non_dragging()
        if self._button_held:
            self._release()

    def _clear_non_dragging(self) -> None:
        self._candidate = None
        self._candidate_max_dist = 0.0
        self._armed_until = 0.0
        self._pending = None

    def _release(self) -> None:
        self._dragging_tid = None
        self._button_held = False
        self._clear_non_dragging()
        self._release_left()
