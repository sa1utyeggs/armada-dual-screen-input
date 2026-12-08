"""SteamOS Gaming Mode matte dark visuals for the Thor panel; rendering only.

Follows SteamOS 3 / Steam Deck Gaming Mode's matte cool-graphite palette,
crisp 3-4px radii, hairline dividers, white focus highlights and disciplined
Steam Blue accents. No Valve assets are copied; input hit rectangles stay fixed.
"""
from __future__ import annotations

from .i18n import msg
from .power_status import battery_label

import math

from .text_render import draw_text


def color(value):
    return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))


BG = color("#0e141b")
PANEL = color("#171a21")
STATUS_BG = color("#12151b")
SURFACE = color("#1b1f26")
SURFACE_ALT = color("#242933")
BTN = color("#2c313a")
KEY = color("#3d4450")
KEY_MOD = color("#262b33")
KEY_PRESSED = color("#ffffff")
KEY_LATCHED = color("#235275")
BORDER = color("#2c323d")
FG = color("#eceff4")
FG_INVERT = color("#0e141b")
MUTED = color("#8b929a")
ACCENT = color("#1a9fff")
SUBTLE = color("#242933")
DANGER = color("#e85d68")
DANGER_BG = color("#332024")
GOOD = color("#88d47e")


def rounded(cr, x, y, w, h, r, fill, border=None, border_width=1.0):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
    cr.close_path()
    if fill is not None:
        cr.set_source_rgb(*fill)
        cr.fill_preserve()
    if border is not None:
        cr.set_source_rgb(*border)
        cr.set_line_width(border_width)
        cr.stroke()
    else:
        cr.new_path()


def label(cr, text, x, y, size, *, bold=False, max_width=None, centered=False):
    return draw_text(cr, text, x, y, size, bold=bold,
                     max_width=max_width, centered=centered)


def line(cr, x1, y1, x2, y2, tone=SUBTLE, width=1.0):
    cr.set_source_rgb(*tone)
    cr.set_line_width(width)
    cr.move_to(x1, y1)
    cr.line_to(x2, y2)
    cr.stroke()


def button(cr, x, y, w, h, text, active=False, *, tab=False, danger=False,
           primary=False, chevron=False):
    if tab:
        if active:
            rounded(cr, x + 10, y + h - 5, w - 20, 3.5, 1.5, ACCENT)
        cr.set_source_rgb(*(FG if active else MUTED))
        label(cr, text, x + w / 2, y + h / 2 - (1 if active else 0),
              23, bold=active, max_width=w - 14, centered=True)
        return
    if danger:
        fill = DANGER if active else DANGER_BG
        tone = FG if active else DANGER
        bold = True
    elif primary:
        fill = ACCENT if active else BTN
        tone = FG if active else MUTED
        bold = active
    elif active:
        fill = KEY_PRESSED
        tone = FG_INVERT
        bold = True
    else:
        fill = BTN
        tone = FG
        bold = False
    rounded(cr, x, y, w, h, 3, fill)
    cr.set_source_rgb(*tone)
    if chevron:
        label(cr, text, x + 18, y + h / 2 - 11, 22, bold=bold, max_width=w - 48)
        cx, cy = x + w - 20, y + h / 2
        cr.move_to(cx - 5, cy - 3)
        cr.line_to(cx + 5, cy - 3)
        cr.line_to(cx, cy + 4)
        cr.close_path()
        cr.fill()
        return
    label(cr, text, x + w / 2, y + h / 2,
          23, bold=bold, max_width=w - 16, centered=True)


def _chevron_down_icon(cr, cx, cy, tone):
    cr.save()
    cr.set_source_rgb(*tone)
    cr.set_line_width(2.4)
    cr.set_line_cap(1)
    cr.set_line_join(1)
    cr.move_to(cx - 8, cy - 4)
    cr.line_to(cx, cy + 5)
    cr.line_to(cx + 8, cy - 4)
    cr.stroke()
    cr.restore()


def _close_icon(cr, cx, cy, tone):
    cr.save()
    cr.set_source_rgb(*tone)
    cr.set_line_width(2.4)
    cr.set_line_cap(1)
    cr.move_to(cx - 7, cy - 7)
    cr.line_to(cx + 7, cy + 7)
    cr.move_to(cx + 7, cy - 7)
    cr.line_to(cx - 7, cy + 7)
    cr.stroke()
    cr.restore()


def draw_header(app, cr, buttons, y, h, width):
    cr.set_source_rgb(*PANEL)
    cr.rectangle(0, 0, width, 80)
    cr.fill()
    for key, x, w in buttons:
        if app.mode == "preferences" and key in ("left", "right"):
            continue
        if key == "hide":
            rounded(cr, x, y, w, h, 3, BTN)
            _chevron_down_icon(cr, x + w / 2, y + h / 2, FG)
            continue
        if key == "close":
            rounded(cr, x, y, w, h, 3, DANGER_BG)
            _close_icon(cr, x + w / 2, y + h / 2, DANGER)
            continue
        text, active, _ = app._header_button_look(key)
        button(cr, x, y, w, h, text, active,
               tab=key in ("trackpad", "split", "position", "preferences"))
    line(cr, 566, 22, 566, 58, SUBTLE, 1.5)
    line(cr, 0, 79.5, width, 79.5)


def _battery_icon(cr, x, y, tone, pct):
    ratio = max(0.0, min(1.0, pct / 100.0))
    rounded(cr, x, y - 8, 26, 16, 2, None, tone, 2.0)
    cr.set_source_rgb(*tone)
    cr.rectangle(x + 27, y - 4, 3, 8)
    cr.fill()
    if ratio > 0:
        cr.rectangle(x + 3.5, y - 4.5, 19.0 * ratio, 9)
        cr.fill()


def _speaker_icon(cr, x, y, tone, muted=False):
    cr.save()
    cr.set_source_rgb(*tone)
    cr.move_to(x, y - 4)
    cr.line_to(x + 5, y - 4)
    cr.line_to(x + 11, y - 9)
    cr.line_to(x + 11, y + 9)
    cr.line_to(x + 5, y + 4)
    cr.line_to(x, y + 4)
    cr.close_path()
    cr.fill()
    cr.set_line_width(1.8)
    if muted:
        cr.move_to(x + 15, y - 4)
        cr.line_to(x + 22, y + 4)
        cr.move_to(x + 22, y - 4)
        cr.line_to(x + 15, y + 4)
        cr.stroke()
    else:
        cr.arc(x + 13, y, 5, -0.7, 0.7)
        cr.stroke()
        cr.arc(x + 13, y, 9, -0.7, 0.7)
        cr.stroke()
    cr.restore()


def _sun_icon(cr, x, y, tone):
    cr.save()
    cr.set_source_rgb(*tone)
    cr.arc(x, y, 4.2, 0, math.tau)
    cr.fill()
    cr.set_line_width(1.8)
    for idx in range(8):
        angle = idx * math.pi / 4.0
        cr.move_to(x + math.cos(angle) * 6.8, y + math.sin(angle) * 6.8)
        cr.line_to(x + math.cos(angle) * 9.8, y + math.sin(angle) * 9.8)
        cr.stroke()
    cr.restore()


def _compact_battery(stats):
    from numbers import Real
    pct = stats.get('bat_cap', 0)
    watts = stats.get('bat_watts')
    if isinstance(watts, Real) and not isinstance(watts, bool) and math.isfinite(watts):
        rounded = round(watts, 1)
        power = '0.0' if rounded == 0 else f'{rounded:+.1f}'.replace('-', '−')
    else:
        power = '—'
    return f"{pct}%  {power}W"


def draw_status(app, cr, y, h, width):
    stats = app.stats.get_stats()
    cr.set_source_rgb(*STATUS_BG)
    cr.rectangle(0, y, width, h)
    cr.fill()
    cy = y + h / 2
    bat_pct = stats.get('bat_cap', 0)
    _battery_icon(cr, 24, cy, GOOD, bat_pct)
    cr.set_source_rgb(*FG)
    label(cr, _compact_battery(stats), 62, cy - 10, 19, bold=True, max_width=200)
    metrics = (
        ("CPU", f"{stats.get('cpu_load', 0)}%  {stats.get('cpu_temp', 0)}°C", 296, 178),
        ("GPU", f"{stats.get('gpu_mhz', 0)}MHz  {stats.get('gpu_temp', 0)}°C", 494, 206),
        ("RAM", f"{stats.get('ram_used_gb', 0)}/{stats.get('ram_total_gb', 0)}GB", 720, 180),
    )
    for title, value, mx, max_w in metrics:
        cr.set_source_rgb(*MUTED)
        label(cr, title, mx, cy - 9, 17, bold=True, max_width=44)
        cr.set_source_rgb(*FG)
        label(cr, value, mx + 46, cy - 10, 19, max_width=max_w - 46)
    muted = bool(stats.get('vol_muted'))
    _speaker_icon(cr, 932, cy, MUTED, muted=muted)
    cr.set_source_rgb(*FG)
    vol_text = msg('status.muted') if muted else f"{stats.get('vol_pct', 0)}%"
    label(cr, vol_text, 964, cy - 10, 19, max_width=88)
    _sun_icon(cr, 1072, cy, MUTED)
    cr.set_source_rgb(*FG)
    bright = f"{stats.get('top_bright_pct', 100)}/{stats.get('bot_bright_pct', 100)}%"
    label(cr, bright, 1092, cy - 10, 19, max_width=132)
    line(cr, 0, y + h - 0.5, width, y + h - 0.5)


def mouse_outline(cr, cx, cy, size):
    rounded(cr, cx - size * 0.34, cy - size * 0.5,
            size * 0.68, size, size * 0.28, SURFACE, SUBTLE, 2.2)
    line(cr, cx, cy - size * 0.5, cx, cy - size * 0.04, SUBTLE, 2)
    line(cr, cx - size * 0.32, cy - size * 0.04,
         cx + size * 0.32, cy - size * 0.04, SUBTLE, 2)
    rounded(cr, cx - 2, cy - size * 0.31, 4, size * 0.14, 2, MUTED)


def draw_trackpad(app, cr, y, h, width):
    x, top, w, height = 16, y + 16, width - 32, h - 32
    rounded(cr, x, top, w, height, 4, SURFACE)
    compact = height < 400
    mouse_outline(cr, width / 2, top + height / 2, 46 if compact else 64)


def draw_touch_diagram(cr, cx, cy, mode):
    """Minimal zero-text vector diagram for the lower touchscreen surface."""
    cr.save()
    cr.set_line_cap(1)
    cr.set_line_join(1)
    if mode == 'direct':
        for dx, dy, r, active in ((-44, 18, 22, False), (0, -24, 28, True), (48, 20, 20, False)):
            cr.set_source_rgb(*(ACCENT if active else SUBTLE))
            cr.set_line_width(2.6 if active else 2.2)
            cr.new_path()
            cr.arc(cx + dx, cy + dy, r, 0, math.tau)
            cr.stroke()
            cr.set_source_rgb(*(ACCENT if active else MUTED))
            cr.arc(cx + dx, cy + dy, 5.5 if active else 4.0, 0, math.tau)
            cr.fill()
    else:
        # Left: aiming ring + subtle crosshair ticks
        lx, rx = cx - 54, cx + 54
        cr.set_source_rgb(*MUTED)
        cr.set_line_width(2.4)
        cr.new_path()
        cr.arc(lx, cy, 24, 0, math.tau)
        cr.stroke()
        for dx, dy in ((0, -34), (0, 34), (-34, 0), (34, 0)):
            cr.move_to(lx + dx * 0.78, cy + dy * 0.78)
            cr.line_to(lx + dx, cy + dy)
        cr.stroke()
        # Center: minimal arrow
        cr.set_source_rgb(*SUBTLE)
        cr.set_line_width(2.2)
        cr.move_to(cx - 12, cy)
        cr.line_to(cx + 12, cy)
        cr.move_to(cx + 5, cy - 6)
        cr.line_to(cx + 12, cy)
        cr.line_to(cx + 5, cy + 6)
        cr.stroke()
        # Right: pressed touch ring
        cr.set_source_rgb(*ACCENT)
        cr.set_line_width(2.8)
        cr.new_path()
        cr.arc(rx, cy, 24, 0, math.tau)
        cr.stroke()
        cr.arc(rx, cy, 9.5, 0, math.tau)
        cr.fill()
    cr.restore()


def draw_monitor(app, cr, top, width, height):
    stats = app.stats.get_stats()
    cr.set_source_rgb(*FG)
    label(cr, msg('monitor.title'), 28, top + 30, 34, bold=True, max_width=400)
    cards = [
        ("CPU", f"{stats.get('cpu_load', 0)}%", msg('monitor.temp', value=stats.get('cpu_temp', 0))),
        ("GPU", f"{stats.get('gpu_mhz', 0)} MHz", msg('monitor.temp', value=stats.get('gpu_temp', 0))),
        (msg('monitor.memory'), f"{stats.get('ram_used_gb', 0)} GB", msg('monitor.total', value=stats.get('ram_total_gb', 0))),
        (msg('monitor.battery'), battery_label(stats), msg('monitor.charging') if stats.get('bat_status', '').lower() == "charging" else msg('monitor.charge')),
        (msg('monitor.volume'), msg('monitor.muted') if stats.get('vol_muted') else f"{stats.get('vol_pct', 0)}%", msg('monitor.system_volume')),
        (msg('monitor.brightness'), f"{stats.get('top_bright_pct', 100)} / {stats.get('bot_bright_pct', 100)}%", msg('monitor.screens')),
    ]
    gap, margin = 20, 24
    card_w = (width - margin * 2 - gap) / 2
    card_h = (height - top - 190) / 3
    for i, (title, value, note) in enumerate(cards):
        x = margin + i % 2 * (card_w + gap)
        y = top + 108 + i // 2 * (card_h + gap)
        rounded(cr, x, y, card_w, card_h, 4, SURFACE)
        cr.set_source_rgb(*MUTED)
        label(cr, title, x + 24, y + 20, 22, max_width=card_w - 48)
        cr.set_source_rgb(*FG)
        label(cr, value, x + 24, y + 63, 46, max_width=card_w - 48)
        cr.set_source_rgb(*MUTED)
        label(cr, note, x + 24, y + card_h - 47, 21, max_width=card_w - 48)


def draw_collapsed(cr, width, height):
    cr.set_source_rgb(*PANEL)
    cr.paint()
    line(cr, 0, 0.5, width, 0.5, SUBTLE)
    rounded(cr, 16, height / 2 - 12, 4, 24, 2, ACCENT)
    cr.set_source_rgb(*FG)
    label(cr, msg('app.name'), 34, height / 2 - 11, 22, max_width=width - 150)
    cr.set_source_rgb(*MUTED)
    label(cr, msg('header.expand'), width - 64, height / 2, 20, max_width=100, centered=True)
