"""Steam Deck OSK matte keycaps drawn inside the existing keyboard hit rectangles.

This module is deliberately presentation-only: the layout, keycodes, modifier
state, and touch handling remain owned by the panel's existing input code.
"""
from __future__ import annotations

from math import pi

from . import steam_style as style
from .paint_damage import clip_regions, intersects
_RADIUS = 4.0
_ENTER_CODE = 28
_SPACE_CODE = 57
_MODIFIER_CODES = {1, 14, 15, 28, 29, 42, 54, 56, 103, 105, 106, 108, 125}
_MOD_FG = style.color("#c5ccd6")


def _source(cr, color) -> None:
    cr.set_source_rgb(*color)


def _modifier_latched(layout, key, shift_on: bool) -> bool:
    if key.special == "shift":
        return shift_on
    if key.special in ("ctrl", "alt", "super"):
        return bool(getattr(layout, f"{key.special}_active", False))
    return False


def _arrow(cr, cx: float, cy: float, size: float, code: int) -> None:
    """Use the same left-pointing stroke, rotated for the other directions."""
    rotation = {105: 0.0, 103: pi / 2.0, 106: pi, 108: -pi / 2.0}[code]
    cr.save()
    cr.translate(cx, cy)
    cr.rotate(rotation)
    cr.move_to(size, 0)
    cr.line_to(-size, 0)
    cr.move_to(-size * 0.2, -size * 0.8)
    cr.line_to(-size, 0)
    cr.line_to(-size * 0.2, size * 0.8)
    cr.stroke()
    cr.restore()


def _icon(cr, key, cx: float, cy: float, caps_lock: bool) -> bool:
    """Render font-independent editing icons; return False for text keys."""
    code = key.code
    if code not in (14, 28, 42, 54, 103, 105, 106, 108):
        return False
    size = min(16.0, key.w * 0.22, key.h * 0.19)
    cr.save()
    cr.set_line_width(2.2)
    cr.set_line_cap(1)  # cairo.LINE_CAP_ROUND
    cr.set_line_join(1)  # cairo.LINE_JOIN_ROUND
    cr.new_path()
    if code in (103, 105, 106, 108):
        _arrow(cr, cx, cy, size, code)
    elif code == 14:
        # Backspace: outlined key and a cross, readable at small output sizes.
        cr.move_to(cx - size * 1.15, cy)
        cr.line_to(cx - size * 0.45, cy - size * 0.72)
        cr.line_to(cx + size * 1.05, cy - size * 0.72)
        cr.line_to(cx + size * 1.05, cy + size * 0.72)
        cr.line_to(cx - size * 0.45, cy + size * 0.72)
        cr.close_path()
        cr.move_to(cx - size * 0.08, cy - size * 0.28)
        cr.line_to(cx + size * 0.48, cy + size * 0.28)
        cr.move_to(cx + size * 0.48, cy - size * 0.28)
        cr.line_to(cx - size * 0.08, cy + size * 0.28)
        cr.stroke()
    elif code == 28:
        # Enter: the familiar return stroke without depending on a glyph font.
        cr.move_to(cx + size, cy - size * 0.75)
        cr.line_to(cx + size, cy + size * 0.15)
        cr.line_to(cx - size, cy + size * 0.15)
        cr.move_to(cx - size * 0.25, cy - size * 0.55)
        cr.line_to(cx - size, cy + size * 0.15)
        cr.line_to(cx - size * 0.25, cy + size * 0.85)
        cr.stroke()
    else:
        # Shift remains the same key when locked; the underline denotes Caps.
        cr.move_to(cx, cy - size)
        cr.line_to(cx + size, cy)
        cr.line_to(cx + size * 0.45, cy)
        cr.line_to(cx + size * 0.45, cy + size * 0.8)
        cr.line_to(cx - size * 0.45, cy + size * 0.8)
        cr.line_to(cx - size * 0.45, cy)
        cr.line_to(cx - size, cy)
        cr.close_path()
        cr.stroke()
        if caps_lock:
            cr.move_to(cx - size * 0.45, cy + size * 1.15)
            cr.line_to(cx + size * 0.45, cy + size * 1.15)
            cr.stroke()
    cr.new_path()
    cr.restore()
    return True


def _labels(cr, key, shift_on: bool, pressed: bool, caps_lock: bool,
            *, modifier: bool = False, latched: bool = False) -> None:
    cx = key.x + key.w / 2.0
    cy = key.y + key.h / 2.0
    fg = (style.FG_INVERT if pressed else style.FG if key.code == _ENTER_CODE or latched
          else _MOD_FG if modifier else style.FG)
    _source(cr, fg)
    if _icon(cr, key, cx, cy, caps_lock):
        return
    if key.code == _SPACE_CODE:
        bar_w = min(60.0, key.w * 0.22)
        style.rounded(cr, cx - bar_w / 2.0, cy + 2.0, bar_w, 3.5, 1.5,
                      style.FG_INVERT if pressed else style.MUTED)
        return

    if key.has_sub_symbol:
        main, secondary = (key.shift_label, key.label) if shift_on else (key.label, key.shift_label)
        size = min(35.0, key.h * 0.35, key.w * 0.49)
        style.label(cr, main, cx, cy, size, bold=pressed, max_width=key.w - 14.0, centered=True)
        _source(cr, style.FG_INVERT if pressed else style.MUTED)
        style.label(cr, secondary, key.x + key.w - 14.0, key.y + 18.0,
                    min(17.0, key.h * 0.19), max_width=key.w * 0.3, centered=True)
        return

    text = key.shift_label if shift_on and key.is_letter else key.label
    size = min(35.0, key.h * 0.35, key.w * 0.49) if len(text) == 1 else min(23.0, key.h * 0.27)
    style.label(cr, text, cx, cy, size, bold=pressed, max_width=key.w - 14.0, centered=True)


from .keyboard_redraw import (
    active_popup_key,
    is_popup_key,
    popup_damage_rect,
    popup_label,
    popup_rect,
)


_POPUP_FILL = style.color("#4a5364")
_POPUP_BORDER = style.color("#7b879c")


def draw_key_popup(cr, key, shift_on: bool, *, screen_width: float = 1240.0) -> None:
    x, y, w, h = popup_rect(key, screen_width=screen_width)
    cr.save()
    # Subtle drop shadow matching SteamOS 3 flat matte surfaces.
    r = _RADIUS
    sx, sy = x, y + 3.0
    cr.new_sub_path()
    cr.arc(sx + w - r, sy + r, r, -pi / 2.0, 0.0)
    cr.arc(sx + w - r, sy + h - r, r, 0.0, pi / 2.0)
    cr.arc(sx + r, sy + h - r, r, pi / 2.0, pi)
    cr.arc(sx + r, sy + r, r, pi, pi * 1.5)
    cr.close_path()
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.36)
    cr.fill()
    style.rounded(cr, x, y, w, h, r, _POPUP_FILL, border=_POPUP_BORDER, border_width=1.8)
    bar_w = min(36.0, w * 0.36)
    style.rounded(cr, x + (w - bar_w) / 2.0, y + h - 6.5, bar_w, 3.0, 1.5, style.ACCENT)
    _source(cr, style.KEY_PRESSED)
    text = popup_label(key, shift_on)
    size = 58.0 if len(text) == 1 else 32.0
    style.label(cr, text, x + w / 2.0, y + (h - 5.0) / 2.0, size, bold=True,
                max_width=w - 16.0, centered=True)
    cr.restore()


def draw_keyboard(app, cr) -> None:
    """Paint every key using its unmodified input rectangle and current flags."""
    layout = app.kb_layout
    shift_on = bool(layout.shift_active or layout.caps_lock)
    caps_lock = bool(layout.caps_lock)
    feedback = getattr(app,'key_feedback',None)
    pressed_codes = feedback.visible if feedback is not None else {app.active_key_press}
    regions = clip_regions(cr)
    cr.save()
    for row in layout.rows:
        for key in row:
            if not intersects(regions, (key.x, key.y, key.w, key.h)):
                continue
            pressed = key.code in pressed_codes
            latched = _modifier_latched(layout, key, shift_on)
            if key.special == "language":
                latched = getattr(getattr(app, "languages", None), "language", "en_US") == "zh_CN"
            modifier = key.is_modifier or key.code in _MODIFIER_CODES or bool(getattr(key, "special", None))
            fill = (style.KEY_PRESSED if pressed else style.KEY_LATCHED if latched
                    else style.ACCENT if key.code == _ENTER_CODE
                    else style.KEY_MOD if modifier else style.KEY)

            x, y, w, h = key.x + 0.6, key.y + 0.6, key.w - 1.2, key.h - 1.2
            style.rounded(cr, x, y, w, h, _RADIUS, fill)
            _labels(cr, key, shift_on, pressed, caps_lock, modifier=modifier, latched=latched)

            if latched:
                bar_w = min(24.0, w * 0.4)
                style.rounded(cr, x + (w - bar_w) / 2.0, y + h - 7.0, bar_w, 3.0, 1.5,
                              style.FG_INVERT if pressed else style.ACCENT)
    popup_enabled = bool(getattr(app, "input_cfg", {}).get("keyboard_key_popup", True))
    langs = getattr(app, "languages", None)
    cand_visible = False
    if langs is not None:
        from . import keyboard_language_view
        cand_visible = keyboard_language_view.visible(langs)
    if hasattr(app, "_active_popup_state"):
        popup_code, popup_shift = app._active_popup_state()
    else:
        popup_code, popup_shift = getattr(app, "active_key_press", None), shift_on
    popup_key = active_popup_key(
        layout, popup_code,
        enabled=popup_enabled, candidate_visible=cand_visible,
    )
    if popup_key is not None and intersects(regions, popup_damage_rect(popup_key)):
        draw_key_popup(cr, popup_key, popup_shift)
    cr.restore()
