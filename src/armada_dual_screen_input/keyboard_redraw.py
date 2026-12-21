"""Conservative keyboard damage regions; no input or toolkit side effects."""
from __future__ import annotations

import math


_SPACE_CODE = 57
_MODIFIER_CODES = {1, 14, 15, 28, 29, 42, 54, 56, 103, 105, 106, 108, 125}
# Non-character function keys allowed to auto-repeat when held:
# Backspace(14), Tab(15), Enter(28), Space(57), Up(103), Left(105), Right(106), Down(108).
REPEATABLE_FUNCTION_KEYS = frozenset({14, 15, 28, 57, 103, 105, 106, 108})
_POPUP_HEIGHT = 104.0
_POPUP_GAP = 36.0
_POPUP_PAD = 12.0


def is_popup_key(key) -> bool:
    """Only printable character keys (letters, digits, punctuation) show a popup."""
    if key is None:
        return False
    if key.is_modifier or key.code in _MODIFIER_CODES or key.code == _SPACE_CODE:
        return False
    if getattr(key, "special", None):
        return False
    return True


def popup_label(key, shift_on: bool) -> str:
    if key.has_sub_symbol:
        return key.shift_label if shift_on else key.label
    return key.shift_label if (shift_on and key.is_letter) else key.label


def popup_rect(key, *, screen_width: float = 1240.0) -> tuple[float, float, float, float]:
    w = max(key.w + 34.0, 114.0)
    h = _POPUP_HEIGHT
    cx = key.x + key.w / 2.0
    x = max(8.0, min(screen_width - w - 8.0, cx - w / 2.0))
    y = max(4.0, key.y - h - _POPUP_GAP)
    return (x, y, w, h)


def popup_damage_rect(key, *, screen_width: float = 1240.0) -> tuple[float, float, float, float]:
    x, y, w, h = popup_rect(key, screen_width=screen_width)
    left = float(math.floor(x - _POPUP_PAD))
    top = float(math.floor(y - _POPUP_PAD))
    right = float(math.ceil(x + w + _POPUP_PAD))
    bottom = float(math.ceil(y + h + _POPUP_PAD))
    return (left, top, right - left, bottom - top)


def active_popup_key(layout, active_code, *, enabled: bool = True,
                     candidate_visible: bool = False):
    if not enabled or active_code is None:
        return None
    for row_index, row in enumerate(layout.rows):
        for key in row:
            if key.code == active_code:
                if not is_popup_key(key):
                    return None
                if candidate_visible and row_index == 0:
                    return None
                return key
    return None


def hit_test_key(layout, px: float, py: float, *, expand_x: float = 12.0, expand_y: float = 10.0):
    """Hit-test the keyboard with zero dead zones around printable character keys.

    Function/modifier keys still require an exact hit inside their keycap bounds
    to avoid accidental Backspace/Enter/Shift/Space presses, while gaps and outer
    margins adjacent to character keys snap to the nearest character keycap.
    """
    if not (layout.x <= px <= layout.x + layout.width and layout.y <= py <= layout.y + layout.height):
        return None
    for row in layout.rows:
        for key in row:
            if key.x <= px <= key.x + key.w and key.y <= py <= key.y + key.h:
                return key
    best = None
    best_dist_sq = None
    for row in layout.rows:
        all_chars = bool(row) and all(is_popup_key(key) for key in row)
        for key in row:
            if not is_popup_key(key):
                continue
            dx = max(key.x - px, 0.0, px - (key.x + key.w))
            dy = max(key.y - py, 0.0, py - (key.y + key.h))
            # For rows composed solely of character keys (e.g. centered 9-key
            # a..l row), allow horizontal snapping across side margins too.
            if dy > expand_y or (not all_chars and dx > expand_x):
                continue
            dist_sq = dx * dx + dy * dy
            if best_dist_sq is None or dist_sq < best_dist_sq:
                best_dist_sq = dist_sq
                best = key
    return best


class KeyboardRedraw:
    def __init__(self):
        self.drawn = None
        self._queued_popup = None

    @staticmethod
    def state(layout, pressed, popup=None):
        codes = frozenset() if pressed is None else frozenset((pressed,)) if isinstance(pressed,int) else frozenset(pressed)
        return (layout.shift_active, layout.caps_lock,
                bool(getattr(layout, 'ctrl_active', False)),
                bool(getattr(layout, 'alt_active', False)),
                bool(getattr(layout, 'super_active', False)), codes, popup)

    def remember(self, layout, pressed, popup=None):
        self.drawn = self.state(layout, pressed, popup)
        self._queued_popup = popup

    def painted(self, layout, pressed, cr, popup=None):
        """A candidate-only draw must not claim that key highlights changed."""
        current = self.state(layout, pressed, popup)
        keys = [key for row in layout.rows for key in row]
        popup_rects = []
        if self.drawn is not None and self.drawn[:-2] == current[:-2]:
            codes = self.drawn[-2] | current[-2]
            popups = {c for c in (self.drawn[-1], current[-1]) if c is not None}
            all_keys = {key.code: key for key in keys}
            keys = [all_keys[c] for c in codes if c in all_keys]
            if len(keys) != len(codes):
                return
            for c in popups:
                if c not in all_keys:
                    return
                # Check the actual drawn popup bounds (inset 1px to avoid Cairo's
                # half-open right/bottom clip edge returning False on exact matches).
                rx, ry, rw, rh = popup_rect(all_keys[c])
                popup_rects.append((rx + 1.0, ry + 1.0, max(0.0, rw - 2.0), max(0.0, rh - 2.0)))
        if all(cr.in_clip(x,y) for key in keys
               for x in (key.x,key.x+key.w) for y in (key.y,key.y+key.h)) and all(
            cr.in_clip(x, y) for rx, ry, rw, rh in popup_rects
            for x in (rx, rx + rw) for y in (ry, ry + rh)
        ):
            self.drawn = current
            self._queued_popup = popup

    def regions(self, layout, pressed, popup=None):
        current = self.state(layout, pressed, popup)
        if self.drawn is None or self.drawn[:-2] != current[:-2]:
            self._queued_popup = popup
            return None  # Font/label/modifier changes need the full keyboard.
        codes = self.drawn[-2] | current[-2]
        popups = {c for c in (self.drawn[-1], self._queued_popup, current[-1]) if c is not None}
        all_keys = {key.code: key for row in layout.rows for key in row}
        if not (codes | popups).issubset(all_keys):
            self._queued_popup = popup
            return None
        self._queued_popup = popup
        # Include antialiasing, shadows and the +/-1.5px OLED orbital shift.
        rects = [(all_keys[c].x-5, all_keys[c].y-5, all_keys[c].w+10, all_keys[c].h+10) for c in codes]
        for c in popups:
            rects.append(popup_damage_rect(all_keys[c]))
        return rects


def widget_rect(rect, width, height, logical_width=1240, logical_height=1080):
    x,y,w,h = rect
    left,top = math.floor(x*width/logical_width), math.floor(y*height/logical_height)
    right,bottom = math.ceil((x+w)*width/logical_width), math.ceil((y+h)*height/logical_height)
    return left,top,right-left,bottom-top
