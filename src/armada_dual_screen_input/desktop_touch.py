"""Exclusive lower-touchscreen evdev reader for Desktop Mode (EVIOCGRAB).

While the Desktop Mode panel is expanded and mapped, grabbing the lower physical
touchscreen prevents its touch_down events from reaching KWin's hardcoded
TouchHideCursorSpy, keeping the upper-screen pointer visible during holds/drags.
Collapsing, unmapping, or exiting immediately releases EVIOCGRAB so normal
lower-screen touch resumes. The Linux kernel also auto-releases EVIOCGRAB if
the process terminates unexpectedly.
"""
from __future__ import annotations

import fcntl
import glob
import os
import select
import struct
import threading
import time
from typing import Callable


EVIOCGNAME_256 = 0x81004506
EVIOCGRAB = 0x40044590
EVENT_STRUCT = struct.Struct("llHHi")

EV_SYN = 0x00
EV_ABS = 0x03
SYN_REPORT = 0x00
SYN_DROPPED = 0x03

ABS_MT_SLOT = 0x2F
ABS_MT_POSITION_X = 0x35
ABS_MT_POSITION_Y = 0x36
ABS_MT_TRACKING_ID = 0x39

LOWER_TOUCH_NAME = "bottom_touchscreen"
SCREEN_WIDTH = 1240.0
SCREEN_HEIGHT = 1080.0


def raw_to_logical(raw_x: int, raw_y: int) -> tuple[float, float]:
    """Convert raw Thor 1080x1240 sensor coordinates (270 deg) to 1240x1080 panel space."""
    x = max(0.0, min(SCREEN_WIDTH - 1.0, float(raw_y)))
    y = max(0.0, min(SCREEN_HEIGHT - 1.0, float(SCREEN_HEIGHT - 1.0 - raw_x)))
    return x, y


def find_lower_touchscreen(
    target_name: str = LOWER_TOUCH_NAME, *, dev_glob: str = "/dev/input/event*"
) -> str | None:
    wanted = target_name.encode("utf-8")
    for path in sorted(glob.glob(dev_glob)):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            try:
                buf = bytearray(256)
                fcntl.ioctl(fd, EVIOCGNAME_256, buf)
            finally:
                os.close(fd)
            if buf.split(b"\0", 1)[0] == wanted:
                return path
        except OSError:
            continue
    return None


class MultiTouchParser:
    """Stateful Linux MT Type-B frame parser yielding (kind, tid, x, y, now) tuples."""

    def __init__(self, transform: Callable[[int, int], tuple[float, float]] = raw_to_logical) -> None:
        self._transform = transform
        self._slot = 0
        self._slots: dict[int, dict[str, int]] = {}
        self._active: dict[int, tuple[int, float, float]] = {}  # slot -> (tid, x, y)
        self._dirty_slots: set[int] = set()

    def reset(self) -> list[tuple[str, int, float, float, float]]:
        now = time.monotonic()
        lifted = [("up", tid, x, y, now) for tid, x, y in self._active.values()]
        self._slots.clear()
        self._active.clear()
        self._dirty_slots.clear()
        self._slot = 0
        return lifted

    def feed(self, ev_type: int, code: int, value: int, now: float) -> list[tuple[str, int, float, float, float]]:
        if ev_type == EV_ABS:
            if code == ABS_MT_SLOT:
                self._slot = value
                return []
            slot_state = self._slots.setdefault(self._slot, {"tid": -1, "x": 0, "y": 0})
            if code == ABS_MT_TRACKING_ID:
                slot_state["tid"] = value
                self._dirty_slots.add(self._slot)
            elif code == ABS_MT_POSITION_X:
                slot_state["x"] = value
                self._dirty_slots.add(self._slot)
            elif code == ABS_MT_POSITION_Y:
                slot_state["y"] = value
                self._dirty_slots.add(self._slot)
            return []

        if ev_type == EV_SYN and code == SYN_DROPPED:
            return self.reset()

        if ev_type == EV_SYN and code == SYN_REPORT:
            out: list[tuple[str, int, float, float, float]] = []
            for slot in sorted(self._dirty_slots):
                state = self._slots.get(slot)
                if state is None:
                    continue
                new_tid = state["tid"]
                prev = self._active.get(slot)
                if new_tid < 0:
                    if prev is not None:
                        old_tid, old_x, old_y = prev
                        del self._active[slot]
                        out.append(("up", old_tid, old_x, old_y, now))
                else:
                    lx, ly = self._transform(state["x"], state["y"])
                    if prev is None:
                        self._active[slot] = (new_tid, lx, ly)
                        out.append(("down", new_tid, lx, ly, now))
                    elif prev[0] != new_tid:
                        old_tid, old_x, old_y = prev
                        out.append(("up", old_tid, old_x, old_y, now))
                        self._active[slot] = (new_tid, lx, ly)
                        out.append(("down", new_tid, lx, ly, now))
                    else:
                        self._active[slot] = (new_tid, lx, ly)
                        out.append(("move", new_tid, lx, ly, now))
            self._dirty_slots.clear()
            return out
        return []


class DesktopTouchGrab:
    """Manages exclusive EVIOCGRAB on bottom_touchscreen with safe release on collapse/exit."""

    def __init__(
        self,
        *,
        on_events: Callable[[list[tuple[str, int, float, float, float]]], None],
        dispatch: Callable[[Callable[[], object]], object],
        finder: Callable[[], str | None] = find_lower_touchscreen,
    ) -> None:
        self._on_events = on_events
        self._dispatch = dispatch
        self._finder = finder
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._fd = -1
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    def set_grabbed(self, wanted: bool) -> bool:
        wanted = bool(wanted)
        with self._lock:
            if wanted == self._active:
                return self._active
            if wanted:
                return self._start_locked()
            self._stop_locked()
            return False

    def _start_locked(self) -> bool:
        path = self._finder()
        if not path:
            return False
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return False
        try:
            fcntl.ioctl(fd, EVIOCGRAB, 1)
        except OSError:
            try:
                os.close(fd)
            except OSError:
                pass
            return False
        self._fd = fd
        self._stop = threading.Event()
        self._active = True
        stop_ev = self._stop
        self._thread = threading.Thread(
            target=self._run, args=(fd, stop_ev), name="desktop-touch-grab", daemon=True
        )
        self._thread.start()
        return True

    def _stop_locked(self) -> None:
        self._active = False
        self._stop.set()
        fd = self._fd
        self._fd = -1
        thread = self._thread
        self._thread = None
        if fd >= 0:
            try:
                fcntl.ioctl(fd, EVIOCGRAB, 0)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=0.5)

    def _run(self, fd: int, stop_ev: threading.Event) -> None:
        parser = MultiTouchParser()
        size = EVENT_STRUCT.size
        try:
            while not stop_ev.is_set():
                try:
                    readable, _, _ = select.select([fd], [], [], 0.1)
                except (OSError, ValueError):
                    break
                if not readable or stop_ev.is_set():
                    continue
                try:
                    raw = os.read(fd, size * 64)
                except BlockingIOError:
                    continue
                except OSError:
                    break
                if not raw:
                    break
                batch: list[tuple[str, int, float, float, float]] = []
                now = time.monotonic()
                for offset in range(0, len(raw) - (len(raw) % size), size):
                    _sec, _usec, ev_type, code, value = EVENT_STRUCT.unpack_from(raw, offset)
                    batch.extend(parser.feed(ev_type, code, value, now))
                if batch and not stop_ev.is_set():
                    self._dispatch(lambda b=batch: (self._on_events(b), False)[1])
        finally:
            lifted = parser.reset()
            if lifted:
                self._dispatch(lambda b=lifted: (self._on_events(b), False)[1])

    def close(self) -> None:
        self.set_grabbed(False)
