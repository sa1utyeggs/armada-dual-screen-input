"""Desktop Mode upper-screen fenced virtual pointer via uinput EV_ABS + KWin output binding.

Keeps relative touchpad feel (acceleration, glide, scrolling) from the gesture engine
while clamping the resulting pointer position strictly within the upper display (DSI-2)
so neither movement nor window dragging can escape onto the lower panel display (DSI-1).
"""
from __future__ import annotations

import fcntl
import glob
import os
import struct
import subprocess
import threading
import time
from typing import Callable


UINPUT_PATH = "/dev/uinput"
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_SET_ABSBIT = 0x40045567
UI_DEV_SETUP = 0x405C5503
UI_ABS_SETUP = 0x401C5504
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
EVIOCGNAME_256 = 0x81004506

EV_SYN = 0x00
EV_KEY = 0x01
EV_REL = 0x02
EV_ABS = 0x03
SYN_REPORT = 0x00

BTN_LEFT = 0x110
BTN_RIGHT = 0x111
BTN_MIDDLE = 0x112
REL_HWHEEL = 0x06
REL_WHEEL = 0x08
REL_WHEEL_HI_RES = 0x0B
REL_HWHEEL_HI_RES = 0x0C
ABS_X = 0x00
ABS_Y = 0x01

ABS_MAX = 65535
HI_RES_NOTCH = 120
EVENT_STRUCT = struct.Struct("llHHi")
DEVICE_NAME = "Thor Desktop Pointer"
UPPER_OUTPUT = "DSI-2"


class UpperFence:
    """Clamps relative pointer deltas inside the upper display and maps to 0..65535."""

    def __init__(
        self,
        width: float = 1422.0,
        height: float = 800.0,
        *,
        x_range: tuple[float, float] = (0.0, 1.0),
        y_range: tuple[float, float] = (0.0, 1.0),
    ) -> None:
        self.width = max(1.0, float(width))
        self.height = max(1.0, float(height))
        self.x_min_frac, self.x_max_frac = x_range
        self.y_min_frac, self.y_max_frac = y_range
        self.x = self.width * 0.5
        self.y = self.height * 0.5

    def set_output_bounds(
        self,
        width: float,
        height: float,
        *,
        x_range: tuple[float, float] = (0.0, 1.0),
        y_range: tuple[float, float] = (0.0, 1.0),
    ) -> None:
        rx = self.x / self.width if self.width > 0 else 0.5
        ry = self.y / self.height if self.height > 0 else 0.5
        self.width = max(1.0, float(width))
        self.height = max(1.0, float(height))
        self.x_min_frac, self.x_max_frac = x_range
        self.y_min_frac, self.y_max_frac = y_range
        self.x = max(0.0, min(self.width - 1.0, rx * self.width))
        self.y = max(0.0, min(self.height - 1.0, ry * self.height))

    def move_rel(self, dx: float, dy: float) -> tuple[int, int]:
        self.x = max(0.0, min(self.width - 1.0, self.x + float(dx)))
        self.y = max(0.0, min(self.height - 1.0, self.y + float(dy)))
        return self.abs_coords()

    def abs_coords(self) -> tuple[int, int]:
        nx = self.x / max(1.0, self.width - 1.0)
        ny = self.y / max(1.0, self.height - 1.0)
        fx = self.x_min_frac + nx * (self.x_max_frac - self.x_min_frac)
        fy = self.y_min_frac + ny * (self.y_max_frac - self.y_min_frac)
        ax = max(0, min(ABS_MAX, int(round(fx * ABS_MAX))))
        ay = max(0, min(ABS_MAX, int(round(fy * ABS_MAX))))
        return ax, ay


def find_event_name_by_device_name(name: str, *, dev_glob: str = "/dev/input/event*") -> str | None:
    wanted = name.encode("utf-8")
    for path in sorted(glob.glob(dev_glob)):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            try:
                buf = bytearray(256)
                fcntl.ioctl(fd, EVIOCGNAME_256, buf)
            finally:
                os.close(fd)
            if buf.split(b"\0", 1)[0] == wanted:
                return os.path.basename(path)
        except OSError:
            continue
    return None


def bind_kwin_output(event_name: str, output_name: str = UPPER_OUTPUT) -> bool:
    """Bind a virtual input device to a specific KWin Wayland output via session D-Bus."""
    bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
    if not bus:
        runtime = os.environ.get("XDG_RUNTIME_DIR", "")
        if runtime:
            bus = f"unix:path={runtime}/bus"
    if not bus:
        return False
    env = {"DBUS_SESSION_BUS_ADDRESS": bus, "PATH": "/usr/bin:/bin", "LANG": "C"}
    obj_path = f"/org/kde/KWin/InputDevice/{event_name}"
    try:
        result = subprocess.run(
            ["/usr/bin/busctl", "--user", "set-property", "org.kde.KWin", obj_path,
             "org.kde.KWin.InputDevice", "outputName", "s", output_name],
            env=env, capture_output=True, text=True, timeout=2.0, check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class DesktopPointerBridge:
    """Drop-in bridge wrapper that routes pointer/scroll through an upper-fenced EV_ABS device.

    Keyboard methods are forwarded unchanged to the wrapped UInputBridge.
    """

    def __init__(
        self,
        base_bridge,
        *,
        upper_output: str = UPPER_OUTPUT,
        width: float = 1422.0,
        height: float = 800.0,
        workspace_x_range: tuple[float, float] = (0.0, 1.0),
        workspace_y_range: tuple[float, float] = (0.0, 1.0),
        binder: Callable[[str, str], bool] = bind_kwin_output,
        finder: Callable[[str], str | None] = find_event_name_by_device_name,
    ) -> None:
        self._base = base_bridge
        self.upper_output = upper_output
        self._binder = binder
        self._finder = finder
        self._workspace_x_range = workspace_x_range
        self._workspace_y_range = workspace_y_range
        self.lock = threading.RLock()
        self.held_buttons: set[int] = set()
        self.wake_pointer = False
        self.moved_at = 0.0
        self.count_mouse_moves = 0
        self.count_clicks_left = 0
        self.count_clicks_right = 0
        self.count_scrolls = 0
        self.scroll_accum_x = 0.0
        self.scroll_accum_y = 0.0
        self.bound_to_output = False
        self.fd = -1
        self._closed = False
        # Start with workspace-fraction fallback; switch to (0..1, 0..1) once KWin binds outputName.
        self.fence = UpperFence(
            width, height, x_range=workspace_x_range, y_range=workspace_y_range,
        )
        self._create_device()

    @property
    def held_keys(self):
        return self._base.held_keys

    @property
    def count_keystrokes(self):
        return self._base.count_keystrokes

    def _create_device(self) -> None:
        try:
            fd = os.open(UINPUT_PATH, os.O_WRONLY | os.O_NONBLOCK)
        except OSError:
            self.fd = -1
            return
        try:
            for ev in (EV_KEY, EV_REL, EV_ABS):
                fcntl.ioctl(fd, UI_SET_EVBIT, ev)
            for key in (BTN_LEFT, BTN_RIGHT, BTN_MIDDLE):
                fcntl.ioctl(fd, UI_SET_KEYBIT, key)
            for rel in (REL_WHEEL, REL_HWHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES):
                fcntl.ioctl(fd, UI_SET_RELBIT, rel)
            for axis in (ABS_X, ABS_Y):
                fcntl.ioctl(fd, UI_SET_ABSBIT, axis)
            fcntl.ioctl(fd, UI_ABS_SETUP, struct.pack("Hxxiiiiii", ABS_X, 0, 0, ABS_MAX, 0, 0, 0))
            fcntl.ioctl(fd, UI_ABS_SETUP, struct.pack("Hxxiiiiii", ABS_Y, 0, 0, ABS_MAX, 0, 0, 0))
            setup = struct.pack("HHHH80sI", 0x06, 0x1234, 0x5679, 1, DEVICE_NAME.encode("ascii"), 0)
            fcntl.ioctl(fd, UI_DEV_SETUP, setup)
            fcntl.ioctl(fd, UI_DEV_CREATE)
            self.fd = fd
        except OSError:
            try:
                os.close(fd)
            except OSError:
                pass
            self.fd = -1
            return
        threading.Thread(target=self._bind_output_async, name="desktop-pointer-bind", daemon=True).start()

    def _bind_output_async(self) -> None:
        # KWin 6 maps EV_ABS non-touch pointer devices across the full multi-monitor
        # workspace bounding box even when outputName is set, so keep the workspace
        # fraction fence intact instead of expanding y_range to (0.0, 1.0).
        return

    def _write_events(self, events: list[tuple[int, int, int]]) -> None:
        if self.fd < 0:
            return
        now = time.time()
        sec, usec = int(now), int((now % 1) * 1e6)
        payload = b"".join(
            EVENT_STRUCT.pack(sec, usec, ev_type, code, value)
            for ev_type, code, value in events
        ) + EVENT_STRUCT.pack(sec, usec, EV_SYN, SYN_REPORT, 0)
        try:
            os.write(self.fd, payload)
        except OSError:
            pass

    def emit_mouse_rel(self, dx: int, dy: int) -> None:
        if dx == 0 and dy == 0:
            return
        if self.fd < 0:
            self._base.emit_mouse_rel(dx, dy)
            return
        with self.lock:
            ax, ay = self.fence.move_rel(dx, dy)
            self._write_events([(EV_ABS, ABS_X, ax), (EV_ABS, ABS_Y, ay)])
            self.count_mouse_moves += 1
            self.moved_at = time.monotonic()

    def emit_scroll(self, dx_units: int, dy_units: int) -> None:
        if not dx_units and not dy_units:
            return
        if self.fd < 0:
            self._base.emit_scroll(dx_units, dy_units)
            return
        with self.lock:
            events: list[tuple[int, int, int]] = []
            if dy_units:
                events.append((EV_REL, REL_WHEEL_HI_RES, int(dy_units)))
                self.scroll_accum_y += dy_units
                notches = int(self.scroll_accum_y / HI_RES_NOTCH)
                if notches:
                    self.scroll_accum_y -= notches * HI_RES_NOTCH
                    events.append((EV_REL, REL_WHEEL, notches))
            if dx_units:
                events.append((EV_REL, REL_HWHEEL_HI_RES, int(dx_units)))
                self.scroll_accum_x += dx_units
                notches = int(self.scroll_accum_x / HI_RES_NOTCH)
                if notches:
                    self.scroll_accum_x -= notches * HI_RES_NOTCH
                    events.append((EV_REL, REL_HWHEEL, notches))
            if events:
                self._write_events(events)
                self.count_scrolls += 1

    def mouse_button(self, button_code: int, down: bool) -> None:
        if self.fd < 0:
            self._base.mouse_button(button_code, down)
            return
        with self.lock:
            if down:
                self.held_buttons.add(button_code)
                if button_code == BTN_LEFT:
                    self.count_clicks_left += 1
                elif button_code == BTN_RIGHT:
                    self.count_clicks_right += 1
                self._write_events([(EV_KEY, button_code, 1)])
            else:
                self._write_events([(EV_KEY, button_code, 0)])
                self.held_buttons.discard(button_code)

    def tap_button(self, button_code: int, delay_s: float = 0.02) -> None:
        def _do_click():
            self.mouse_button(button_code, True)
            time.sleep(delay_s)
            self.mouse_button(button_code, False)

        threading.Thread(target=_do_click, daemon=True).start()

    def key(self, key_code: int, down: bool) -> None:
        self._base.key(key_code, down)

    def tap_key(self, key_code: int, delay_s: float = 0.015) -> None:
        self._base.tap_key(key_code, delay_s)

    def release_all(self) -> None:
        with self.lock:
            for btn in list(self.held_buttons):
                self.mouse_button(btn, False)
        self._base.release_all()

    def close(self) -> None:
        self._closed = True
        self.release_all()
        with self.lock:
            if self.fd >= 0:
                try:
                    fcntl.ioctl(self.fd, UI_DEV_DESTROY)
                except OSError:
                    pass
                try:
                    os.close(self.fd)
                except OSError:
                    pass
                self.fd = -1
        self._base.close()
