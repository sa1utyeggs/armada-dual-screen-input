"""Focus-free settings surface using the same logical hit rectangles as input."""
from .i18n import msg
from . import steam_style as s
from functools import lru_cache
import math
from .input_settings import (BOOLEANS, CHOICES, NUMBERS, settings_tabs, choice_caption,
                             row_height, marker_style_tiles,
                             GENERAL_UPDATE_BUTTON_TOP, GENERAL_UNINSTALL_BUTTON_TOP,
                             GENERAL_ACTION_HEIGHT, KEYBOARD_PINYIN_TOP,
                             KEYBOARD_PINYIN_BUTTON_TOP, KEYBOARD_PINYIN_BUTTON_HEIGHT)
from .marker_colors import MarkerColors

_TRACK_OFF = s.color("#3d4450")
_KNOB_OFF = s.color("#c6cbd1")
_KNOB_ON = s.color("#ffffff")

TITLES = {"mouse": msg('settings.mouse'), "position": msg('common.touch'), "keyboard": msg('settings.keyboard'),
          "general": msg("settings.general"), 'driver': msg('driver.tab')}
TOGGLES = {
    "tap_to_click": (msg('settings.tap'), msg('settings.tap_note')),
    "glide": (msg('settings.glide'), msg('settings.glide_note')),
    "keyboard_repeat_enabled": (msg('settings.repeat'), msg('settings.repeat_note')),
    "keyboard_key_popup": (msg('settings.key_popup'), msg('settings.key_popup_note')),
    "suppress_steam_keyboard": (msg('settings.suppress_steam_keyboard'), msg('settings.suppress_steam_keyboard_note')),
    "touch_display_mode": (msg('settings.touch_display'), msg('settings.touch_display_note')),
    "desktop_mode": (msg('settings.desktop_mode'), msg('settings.desktop_mode_note')),
}
CHOICE_LABELS = {
    "ui_language": (msg("settings.ui_language"), msg("settings.ui_language_note")),
    'keyboard_language': (msg('settings.input_language'), msg('settings.input_language_note')),
    'marker_frame_rate': (msg('settings.fps'), msg('settings.fps_note')),
    'position_marker_style': (msg('settings.position_marker_style'), msg('settings.position_marker_style_note')),
}


def _draw_toggle(cr, x, y, w, h, value):
    sw_w, sw_h = 74, 36
    sw_x = x + w - sw_w - 6
    sw_y = y + (h - sw_h) / 2
    s.rounded(cr, sw_x, sw_y, sw_w, sw_h, sw_h / 2, s.ACCENT if value else _TRACK_OFF)
    knob_x = (sw_x + sw_w - sw_h / 2) if value else (sw_x + sw_h / 2)
    cr.set_source_rgb(*(_KNOB_ON if value else _KNOB_OFF))
    cr.new_path()
    cr.arc(knob_x, sw_y + sw_h / 2, 13, 0, math.tau)
    cr.fill()


def _draw_slider(cr, top, value, spec, rh=88):
    btn_h = 44 if rh < 80 else 48
    btn_y = top + (rh - btn_h) / 2
    s.button(cr, 552, btn_y, 60, btn_h, "−")
    s.button(cr, 1000, btn_y, 60, btn_h, "+")
    ratio = max(0., min(1., (value - spec.low) / (spec.high - spec.low)))
    tx, ty, tw = 644, top + rh / 2, 324
    s.rounded(cr, tx, ty - 3, tw, 6, 3, _TRACK_OFF)
    if ratio > 0:
        s.rounded(cr, tx, ty - 3, max(6.0, tw * ratio), 6, 3, s.ACCENT)
    cr.set_source_rgb(*_KNOB_ON)
    cr.new_path()
    cr.arc(tx + tw * ratio, ty, 12, 0, math.tau)
    cr.fill()
    cr.set_source_rgb(*s.FG)
    s.label(cr, spec.display(value), 1134, ty, 23, bold=True, centered=True, max_width=126)


def _show_draft_status(draft):
    return bool(draft.dirty or draft.error or str(draft.message) != str(msg('settings.draft')))


def draw(cr, draft, updates=None, *, monitor_millihz=0, uninstall=None, driver=None, pinyin=None,
         session_mode='game'):
    cr.set_source_rgb(*s.FG)
    s.label(cr, msg('common.settings'), 28, 152, 34, bold=True)
    if draft.error or draft.dirty:
        cr.set_source_rgb(*(s.DANGER if draft.error else s.ACCENT))
        s.label(cr, draft.message, 28, 194, 20, max_width=1180)
    for section, left, width in settings_tabs():
        s.button(cr, left, 220, width, 56,
                 TITLES[section], draft.section == section, tab=True)
    s.line(cr, 24, 282, 1216, 282, s.SUBTLE)
    if draft.section == 'driver':
        draw_driver(cr, draft, driver, blocked=bool((updates and updates.busy) or
                                                   (uninstall and uninstall.busy)),
                    desktop_blocked=(session_mode != 'game'))
        return
    for key, top in draft.rows():
        rh = 74 if draft.section == 'keyboard' else row_height(key)
        s.line(cr, 28, top + rh + 2, 1212, top + rh + 2, s.SUBTLE)
        if key == 'position_marker_style':
            draw_marker_style_tiles(cr, draft, top)
            continue
        if key in CHOICES:
            title, _ = CHOICE_LABELS[key]
            cr.set_source_rgb(*s.FG)
            s.label(cr, title, 36, top + (rh - 26) / 2, 24 if rh < 80 else 25, bold=True, max_width=700)
            btn_h = 52 if rh < 80 else 58
            s.button(cr, 790, top + (rh - btn_h) / 2, 402, btn_h,
                     choice_caption(key, draft.values[key], monitor_millihz),
                     False, chevron=True)
            continue
        spec = NUMBERS.get(key)
        title = spec.label if spec else TOGGLES[key][0]
        cr.set_source_rgb(*s.FG)
        s.label(cr, title, 36, top + (rh - 26) / 2, 24 if rh < 80 else 25, bold=True, max_width=490)
        value = draft.values[key]
        if key in BOOLEANS:
            _draw_toggle(cr, 900, top + (rh - 56) / 2, 292, 56, value)
            continue
        _draw_slider(cr, top, value, spec, rh=rh)
    if draft.section == "keyboard":
        draw_pinyin(cr, pinyin)
    if draft.section == "general":
        draw_updates(cr, draft, updates, blocked=bool((uninstall and uninstall.busy) or
                                                    (driver and driver.busy)))
        draw_uninstall(cr, draft, uninstall, updates, blocked=bool(driver and driver.busy))
    if draft.section != 'general' and _show_draft_status(draft):
        cr.set_source_rgb(*(s.DANGER if draft.error else s.ACCENT if draft.dirty else s.MUTED))
        s.label(cr, draft.message, 28, 938, 22, max_width=1180)
    s.button(cr, 24, 996, 270, 62, msg('settings.defaults'))
    s.button(cr, 662, 996, 250, 62, msg('settings.discard'))
    s.button(cr, 936, 996, 280, 62, msg('settings.save'), True, primary=True)


@lru_cache(maxsize=16)
def _preview_appearance(style, idle, pressed):
    # Resolve bundled pixels only on this settings page. Repainting an
    # unchanged draft never decodes or rescales the source artwork again.
    from .marker_appearance import load_appearance
    try:
        appearance = load_appearance(style, colors=MarkerColors(idle, pressed))
        expected = 'ring' if style.startswith('ring') else style
        return appearance if appearance.style == expected else None
    except (OSError, ValueError, RuntimeError):
        return None


def marker_preview_transform(appearance, center_x, center_y, *, pressed=False):
    """Center visible artwork; runtime touch hotspots are irrelevant here."""
    left, top, right, bottom = appearance.preview_bounds(pressed)
    target = {'ring': 45, 'glove': 60, 'pixel_hand': 56, 'reticle': 44}[appearance.style]
    extent = max(max(x2-x1, y2-y1) for x1, y1, x2, y2 in
                 (appearance.preview_bounds(False), appearance.preview_bounds(True)))
    if extent <= 0:
        raise ValueError('invalid marker preview bounds')
    scale = target/extent
    return (center_x-(left+right)*scale/2,
            center_y-(top+bottom)*scale/2, scale)


def draw_marker_style_tiles(cr, draft, top):
    cr.set_source_rgb(*s.FG)
    s.label(cr, msg('settings.position_marker_style'), 36, top+12, 25, bold=True, max_width=310)
    for style, left, tile_top, width, height in marker_style_tiles():
        selected = draft.values['position_marker_style'] == style
        s.rounded(cr, left, tile_top, width, height, 4,
                  s.SURFACE_ALT if selected else s.SURFACE,
                  border=s.FG if selected else s.SUBTLE, border_width=2 if selected else 1)
        if selected:
            s.line(cr, left+16, tile_top+height-5, left+width-16, tile_top+height-5, s.ACCENT, 3)
        appearance = _preview_appearance(style, draft.values['marker_idle_color'],
                                         draft.values['marker_pressed_color'])
        failed = appearance is None
        if not failed:
            for pressed, center in ((False, left+width*.28), (True, left+width*.72)):
                cr.save()
                try:
                    sprite = appearance.sprite(pressed, 0, 0)
                    x, y, scale = marker_preview_transform(appearance, center, tile_top+height/2,
                                                           pressed=pressed)
                    cr.translate(x, y)
                    cr.scale(scale, scale)
                    cr.set_source_surface(sprite, 0, 0)
                    if appearance.style == 'pixel_hand':
                        import cairo
                        cr.get_source().set_filter(cairo.FILTER_NEAREST)
                    cr.paint()
                except (OSError, ValueError, RuntimeError):
                    failed = True
                finally:
                    cr.restore()
                if failed:
                    break
        if failed:
            cr.set_source_rgb(*s.MUTED)
            s.label(cr, msg('settings.marker_preview_unavailable'), left+width/2,
                    tile_top+height/2, 20, centered=True, max_width=width-32)


def draw_pinyin(cr, pinyin):
    top = KEYBOARD_PINYIN_TOP
    s.line(cr, 28, top + 88, 1212, top + 88, s.SUBTLE)
    cr.set_source_rgb(*s.FG)
    s.label(cr, msg('pinyin.title'), 36, top + 16, 25, bold=True, max_width=490)
    installed = bool(pinyin and pinyin.installed)
    busy = bool(pinyin and pinyin.busy)
    error = bool(pinyin and pinyin.phase == 'error')
    status = pinyin.message if pinyin else msg('pinyin.missing')
    cr.set_source_rgb(*(s.DANGER if error else s.GOOD if installed else s.MUTED))
    s.label(cr, status, 36, top + 54, 19, max_width=490)
    caption = msg('pinyin.busy' if busy else 'pinyin.reinstall' if installed else 'pinyin.download')
    s.button(cr, 790, KEYBOARD_PINYIN_BUTTON_TOP, 402, KEYBOARD_PINYIN_BUTTON_HEIGHT,
             caption, not installed and not busy, primary=not installed)


def draw_updates(cr, draft, updates, *, blocked=False):
    s.rounded(cr, 24, 500, 1192, 186, 4, s.SURFACE)
    cr.set_source_rgb(*s.FG)
    s.label(cr, msg('settings.updates'), 44, 514, 23, bold=True)
    cr.set_source_rgb(*s.MUTED)
    current = updates.current if updates else msg('common.unknown')
    latest = updates.latest.tag if updates and updates.latest else msg('update.not_checked')
    s.label(cr, msg('update.current_version', current=current), 44, 544, 20, max_width=550)
    cr.set_source_rgb(*(s.ACCENT if updates and updates.available else s.MUTED))
    s.label(cr, msg('update.latest_version', latest=latest), 620, 544, 20,
            bold=bool(updates and updates.available), max_width=550)
    message = updates.message if updates else msg('update.unavailable')
    cr.set_source_rgb(*(s.DANGER if updates and updates.phase == 'error' else s.FG))
    s.label(cr, message, 44, 574, 19, max_width=1120)
    note = (msg('update.unsaved') if draft.dirty else
            msg('update.source_only') if updates and not updates.managed else
            msg('update.confirm_note') if updates and updates.confirming else None)
    if note is not None:
        cr.set_source_rgb(*s.MUTED)
        s.label(cr, note, 44, 602, 17, max_width=1140)
    can_check = bool(updates and not updates.busy and not blocked)
    can_install = bool(updates and updates.available and not draft.dirty and not blocked)
    s.button(cr, 44, GENERAL_UPDATE_BUTTON_TOP, 520, GENERAL_ACTION_HEIGHT,
             msg('common.cancel') if updates and updates.confirming else
             msg('update.check') if can_check else msg('update.busy'), False)
    caption = (msg('update.confirm') if updates and updates.confirming else msg('update.to', tag=updates.latest.tag)
               if updates and updates.latest and can_install else msg('common.update'))
    s.button(cr, 620, GENERAL_UPDATE_BUTTON_TOP, 572, GENERAL_ACTION_HEIGHT,
             caption, can_install, primary=True)


def draw_uninstall(cr, draft, uninstall, updates=None, *, blocked=False):
    s.rounded(cr, 24, 696, 1192, 174, 4, s.SURFACE)
    confirming = bool(uninstall and uninstall.confirming)
    busy = bool(uninstall and uninstall.busy)
    managed = bool(uninstall and uninstall.managed)
    blocked = bool(blocked or draft.dirty or (updates and updates.busy))
    enabled = managed and not busy and not blocked and uninstall.phase != 'success'
    cr.set_source_rgb(*s.DANGER)
    s.label(cr, msg('uninstall.confirm_title' if confirming else 'uninstall.title'),
            44, 710, 23, bold=True, max_width=1120)
    cr.set_source_rgb(*s.MUTED)
    s.label(cr, msg('uninstall.keep'), 44, 740, 19, max_width=1120)
    message = (msg('uninstall.managed_only') if not managed else
               msg('uninstall.unsaved') if draft.dirty else
               msg('uninstall.update_busy') if updates and updates.busy else uninstall.message)
    cr.set_source_rgb(*(s.DANGER if uninstall and uninstall.phase == 'error' else s.MUTED))
    s.label(cr, message, 44, 770, 19, max_width=1120)
    if confirming:
        s.button(cr, 44, GENERAL_UNINSTALL_BUTTON_TOP, 520, GENERAL_ACTION_HEIGHT, msg('common.cancel'))
        s.button(cr, 620, GENERAL_UNINSTALL_BUTTON_TOP, 572, GENERAL_ACTION_HEIGHT, msg('uninstall.confirm'), enabled, danger=True)
    else:
        s.button(cr, 44, GENERAL_UNINSTALL_BUTTON_TOP, 520, GENERAL_ACTION_HEIGHT, msg('update.busy') if busy else msg('uninstall.title'),
                 False, danger=True)


def draw_driver(cr, draft, driver, *, blocked=False, desktop_blocked=False):
    s.rounded(cr, 24, 310, 1192, 380, 4, s.SURFACE)
    cr.set_source_rgb(*s.FG)
    s.label(cr, msg('driver.title'), 44, 342, 30, bold=True, max_width=1120)
    info = driver.info if driver else {'kernel': '', 'active': False}
    message = driver.message if driver else msg('driver.not_checked')
    cr.set_source_rgb(*s.ACCENT)
    s.label(cr, message, 44, 404, 25, max_width=1120)
    cr.set_source_rgb(*s.MUTED)
    for text, y in ((msg('driver.kernel', value=info.get('kernel') or msg('common.unknown')), 468),
                    (msg('driver.lifetime'), 522),
                    (msg('driver.caution'), 576)):
        s.label(cr, text, 44, y, 22, max_width=1120)
    blocked = blocked or draft.dirty or desktop_blocked
    confirming = None if desktop_blocked else (driver.confirming if driver else None)
    if desktop_blocked or draft.dirty or confirming:
        cr.set_source_rgb(*(s.ACCENT if (desktop_blocked or draft.dirty) else s.MUTED))
        note = (msg('driver.game_only') if desktop_blocked else
                msg('driver.unsaved') if draft.dirty else msg('driver.confirm_note'))
        s.label(cr, note, 44, 718, 21, max_width=1140)
    if confirming:
        s.button(cr, 44, 760, 520, 76, msg('common.cancel'))
        s.button(cr, 620, 760, 572, 76, msg('driver.confirm_apply' if confirming == 'apply'
            else 'driver.confirm_revert'), bool(driver and driver.can(confirming) and not blocked), danger=True)
    else:
        s.button(cr, 44, 760, 520, 76, msg('driver.enable'),
                 bool(driver and driver.can('apply') and not blocked), primary=True)
        s.button(cr, 620, 760, 572, 76, msg('driver.revert'),
                 bool(driver and driver.can('revert') and not blocked))
    s.button(cr, 44, 850, 520, 64, msg('driver.refresh'), False)
