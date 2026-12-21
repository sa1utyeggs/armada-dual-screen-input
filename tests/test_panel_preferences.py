"""Real panel routing with simulated GTK/input objects; never opens a window."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from armada_dual_screen_input.input_settings import DEFAULTS, SettingsDraft, marker_style_tiles
from armada_dual_screen_input.scroll_output import ScaledScroll

IS_LINUX = sys.platform == "linux"
if IS_LINUX:
    import test_panel_keyboard as fixture


@unittest.skipUnless(IS_LINUX, "Real PanelApp preferences require Linux GTK")
class PanelPreferencesTests(unittest.TestCase):
    def setUp(self):
        fixture.PanelKeyboardTests.setUp(self)
        self.panel = fixture.panel_app
        self.app.mode = "split"
        self.app.session_mode = "game"
        self.app.collapsed = False
        self.app.preferences = None
        self.app.input_cfg = dict(DEFAULTS)
        self.app.scroll_scale = .25
        self.app._last_input_mode = "split"
        self.app.gesture = self.panel.upstream.TouchGestureProcessor(self.bridge, Mock())
        self.app.scroll_output = ScaledScroll(Mock(), self.app.scroll_scale)
        self.app.keyboard_guard = Mock()
        self.app.window = SimpleNamespace(get_mapped=lambda: True, set_title=Mock())
        self.app.touch = SimpleNamespace(release_all=Mock())
        self.app.drawing_area.queue_draw = Mock()
        self.app.show_debug_hud = False
        self.app.mirror_cfg = {"mirror_dim": False}
        self.app.gleipnir_cfg = {"gleipnir_ribbon": False}
        self.app.pen_mode = "off"
        self.app.burn_in = SimpleNamespace(notify_mode_change=Mock())
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "config.json"
        patch.object(self.panel.upstream, "CONFIG_PATH", str(self.config)).start()
        patch.object(self.panel.upstream, "UInputBridge", side_effect=AssertionError("No uinput in tests")).start()
        patch.object(self.panel.Gtk, "Window", side_effect=AssertionError("No window in tests")).start()

    def enter(self):
        self.app.set_mode("preferences")

    def test_enter_settings_releases_held_keys_and_native_steam_guard(self):
        self.app._keyboard_down(1, self.app.kb_layout.rows[1][1].x + 1,
                                 self.app.kb_layout.rows[1][1].y + 1)
        self.enter()
        self.assertEqual(self.app.mode, "preferences")
        self.assertFalse(self.bridge.held_keys)
        self.assertFalse(self.scheduler.pending)
        self.app.keyboard_guard.update.assert_called_with(False)
        self.assertFalse(self.config.exists())

    def test_settings_header_never_sends_or_holds_game_mouse_buttons(self):
        self.enter()
        for key in ("left", "right"):
            _, x, width = next(b for b in self.panel.upstream.HEADER_BUTTONS if b[0] == key)
            self.app._handle_touch_down(10, x + width / 2, 30, 1.)
            self.app._handle_touch_up(10, 1.1)
        self.assertIsNone(self.app.held_ui_button)
        self.assertFalse(self.bridge.events)

    def test_header_settings_button_opens_the_preferences_page(self):
        _, x, width = next(b for b in self.panel.upstream.HEADER_BUTTONS if b[0] == "preferences")
        self.app._handle_touch_down(10, x + width / 2, 30, 1.)
        self.app._handle_touch_up(10, 1.1)
        self.assertEqual(self.app.mode, "preferences")
        self.assertFalse(self.bridge.events)

    def test_setting_drag_has_one_owner_and_cannot_move_the_upper_pointer(self):
        self.enter()
        with patch.object(self.app.gesture, "touch_move") as move:
            self.app._handle_touch_down(1, 800, 350, 1.)
            self.app._handle_touch_down(2, 1000, 350, 1.1)
            value = self.app.preferences.values["sensitivity"]
            self.app._handle_timed_touch_move(2, 640, 350, 1.2, .01)
            self.assertEqual(self.app.preferences.values["sensitivity"], value)
            self.app._handle_timed_touch_move(1, 968, 350, 1.3, .01)
            self.assertEqual(self.app.preferences.values["sensitivity"], 5.)
            self.app._handle_touch_up(2, 1.4)
            self.assertEqual(self.app.preferences.drag[0], 1)
            self.app._handle_touch_up(1, 1.5)
            self.assertIsNone(self.app.preferences.drag)
            move.assert_not_called()
        self.assertFalse(self.bridge.events)
        self.assertFalse(self.config.exists())

    def test_save_changes_runtime_and_survives_reload_and_later_mode_save(self):
        self.config.write_text(json.dumps({"mode": "position", "future": 42, "scroll_scale": .25}))
        self.enter()
        draft = self.app.preferences
        for key, value in (("sensitivity", 2.3), ("position_sensitivity", 3.),
                           ("marker_frame_rate", "30"),
                           ('marker_idle_color','#FFFFFF'), ('marker_pressed_color','#58E38B'),
                           ("scroll_scale", .1), ("keyboard_repeat_enabled", False),
                           ("keyboard_repeat_delay_ms", 500)):
            draft.change(key, value)
        self.app.position = SimpleNamespace(position_gesture=SimpleNamespace(sensitivity=2.), stop=Mock())
        self.app._save_preferences()
        self.assertEqual(self.app.gesture.sensitivity, 2.3)
        self.assertEqual(self.app.position.position_gesture.sensitivity, 3.)
        self.assertEqual(self.app.position.frame_rate, '30')
        self.assertEqual(self.app.position.marker_colors.idle,'#FFFFFF')
        self.assertEqual(self.app.position.marker_colors.pressed,'#58E38B')
        self.assertEqual(self.app.scroll_output.scale, .1)
        self.assertFalse(draft.dirty)
        self.app.set_mode("trackpad")
        self.app.load_config()
        self.assertEqual(self.app.input_cfg["position_sensitivity"], 3.)
        self.assertEqual(self.app.input_cfg["marker_frame_rate"], '30')
        self.assertEqual(self.app.input_cfg['marker_idle_color'],'#FFFFFF')
        self.assertEqual(self.app.input_cfg['marker_pressed_color'],'#58E38B')
        self.assertEqual(self.app.scroll_scale, .1)
        self.assertFalse(self.app.input_cfg["keyboard_repeat_enabled"])
        self.assertEqual(self.app.keyboard_cfg["keyboard_repeat_delay_ms"], 500)
        self.assertEqual(json.loads(self.config.read_text())["future"], 42)
        self.assertEqual(json.loads(self.config.read_text())["mode"], "trackpad")

    def test_save_failure_keeps_runtime_and_draft_for_retry(self):
        self.enter()
        self.app.preferences.change("sensitivity", 3.)
        with patch.object(self.panel, "write_settings", side_effect=PermissionError):
            self.app._save_preferences()
        self.assertEqual(self.app.gesture.sensitivity, 1.5)
        self.assertTrue(self.app.preferences.error)
        self.assertTrue(self.app.preferences.dirty)
        self.app._save_preferences()
        self.assertFalse(self.app.preferences.error)

    def test_ui_language_changes_only_after_successful_save_and_survives_reload(self):
        from armada_dual_screen_input.i18n import configure, active_language
        from armada_dual_screen_input.keyboard_redraw import KeyboardRedraw
        previous = active_language()
        self.addCleanup(configure, previous)
        configure('en_US')
        self.app.keyboard_redraw = KeyboardRedraw()
        self.config.write_text(json.dumps({'keyboard_language': 'zh_CN', 'future': 42}))
        self.app.load_config()
        self.enter()
        self.app.preferences.change('ui_language', 'zh_CN')
        self.assertEqual(active_language(), 'en_US')
        with patch.object(self.panel, 'write_settings', side_effect=PermissionError):
            self.app._save_preferences()
        self.assertEqual(active_language(), 'en_US')
        self.assertTrue(self.app.preferences.error)
        self.app._save_preferences()
        self.assertEqual(active_language(), 'zh_CN')
        self.app.window.set_title.assert_called_with('虚拟键鼠')
        self.assertIn('已保存', self.app.preferences.message)
        self.assertEqual(self.app.input_cfg['keyboard_language'], 'zh_CN')
        self.assertEqual(json.loads(self.config.read_text())['future'], 42)
        configure('en_US')
        self.app.load_config()
        self.assertEqual(active_language(), 'zh_CN')
        self.assertFalse(self.bridge.events)

    def test_icon_presets_edit_only_the_draft_until_save_and_preserve_legacy_colors(self):
        self.enter()
        draft = self.app.preferences
        draft.section = 'position'
        tiles = {style: (left+width/2, top+height/2)
                 for style, left, top, width, height in marker_style_tiles()}
        colors = {key: self.app.input_cfg[key] for key in ('marker_idle_color', 'marker_pressed_color')}
        for style in ('reticle', 'pixel_hand', 'glove', 'ring_white', 'ring'):
            self.app._preferences_down(10, *tiles[style])
            self.assertEqual(draft.values['position_marker_style'], style)
            self.assertEqual(self.app.input_cfg['position_marker_style'], 'ring')
            self.assertFalse(self.config.exists())
            self.assertTrue(set(colors).isdisjoint(dict(draft.rows())))
            for key, value in colors.items():
                self.assertEqual(draft.values[key], value)
        # Headers, card gaps and explanatory copy are not a cycling control.
        before = dict(draft.values)
        for x, y in ((1000, 420), (270, 494), (502, 494), (734, 494), (966, 494),
                     (1000, 541), (680, 736)):
            self.app._preferences_down(11, x, y)
        self.assertEqual(draft.values, before)
        self.assertFalse(self.config.exists())
        self.app._preferences_down(13, *tiles['ring_white'])
        self.assertEqual(draft.values['position_marker_style'], 'ring_white')
        draft.discard()
        self.assertEqual(draft.values['position_marker_style'], 'ring')
        self.assertFalse(draft.dirty)
        self.app._preferences_down(14, *tiles['ring_white'])
        self.app._preferences_down(15, 1000, 1020)
        self.assertEqual(self.app.input_cfg['position_marker_style'], 'ring_white')
        saved = json.loads(self.config.read_text())
        self.assertEqual(saved['position_marker_style'], 'ring_white')
        for key, value in colors.items():
            self.assertEqual(saved[key], value)
        self.assertFalse(self.bridge.events)

    def test_any_style_card_selects_directly_and_reselecting_it_does_not_cycle_or_emit_input(self):
        self.enter()
        draft = self.app.preferences
        draft.section = 'position'
        tiles = {style: (left+width/2, top+height/2)
                 for style, left, top, width, height in marker_style_tiles()}
        for style in ('ring', 'reticle', 'pixel_hand', 'glove', 'ring_white', 'ring', 'reticle'):
            for repeat in range(2):
                self.app._handle_touch_down(40, *tiles[style], 1.+repeat)
                self.app._handle_touch_up(40, 1.1+repeat)
                self.assertEqual(draft.values['position_marker_style'], style)
                self.assertEqual(self.app.input_cfg['position_marker_style'], 'ring')
                self.assertEqual(draft.dirty, style != 'ring')
                self.assertFalse(self.config.exists())
                self.assertFalse(self.bridge.events)
        self.assertIsNone(draft.drag)
        self.app._preferences_down(41, 100, 1020)
        self.assertEqual(draft.values['position_marker_style'], 'ring')
        self.assertFalse(draft.dirty)
        self.assertFalse(self.bridge.events)

    def test_frame_rate_and_keyboard_language_keep_their_existing_cycle_controls(self):
        self.enter()
        draft = self.app.preferences
        for section, key, expected in (('position', 'marker_frame_rate', '120'),
                                       ('keyboard', 'keyboard_language', 'zh_CN')):
            draft.section = section
            top = dict(draft.rows())[key]
            self.assertEqual(draft.hit(1000, top+44), ('choice', key))
            self.app._preferences_down(50, 1000, top+44)
            self.assertEqual(draft.values[key], expected)
        self.assertEqual(draft.values['position_marker_style'], 'ring')
        self.assertEqual(self.app.input_cfg['marker_frame_rate'], 'auto')
        self.assertEqual(self.app.input_cfg['keyboard_language'], 'en_US')
        self.assertFalse(self.config.exists())
        self.assertFalse(self.bridge.events)

    def test_leaving_preferences_discards_draft_and_releases_slider(self):
        self.enter()
        self.app.preferences.change("sensitivity", 4.)
        self.app.set_mode("split")
        self.assertIsNone(self.app.preferences)
        self.assertEqual(self.app.gesture.sensitivity, 1.5)
        self.enter()
        self.assertEqual(self.app.preferences.values["sensitivity"], 1.5)
        self.assertEqual(json.loads(self.config.read_text())["mode"], "split")

    def test_repeat_can_be_disabled_without_losing_the_initial_key_tap(self):
        self.app.input_cfg["keyboard_repeat_enabled"] = False
        key = self.app.kb_layout.rows[0][-1]  # Backspace (repeatable function key)
        self.app._keyboard_down(1, key.x + 1, key.y + 1)
        self.scheduler.advance(1000)
        self.assertEqual(self.bridge.events, [(0, key.code, True), (20, key.code, False)])
        self.assertFalse(self.bridge.held_keys)

    def test_opening_settings_twice_keeps_unsaved_draft(self):
        self.enter()
        self.app.preferences.change("sensitivity", 3.)
        self.enter()
        self.assertTrue(self.app.preferences.dirty)
        self.assertEqual(self.app.preferences.values["sensitivity"], 3.)

    def test_update_buttons_need_confirmation_and_never_send_game_input(self):
        from armada_dual_screen_input.input_settings import GENERAL_UPDATE_BUTTON_TOP
        uy = GENERAL_UPDATE_BUTTON_TOP + 20
        self.enter()
        self.app.updates = SimpleNamespace(available=True, confirming=False,
            refresh=Mock(), check=Mock(), install=Mock())
        self.app._watch_updates = Mock()
        self.app._preferences_down(1, 900, 250)
        self.assertEqual(self.app.preferences.section, 'general')
        self.app._preferences_down(1, 200, uy)
        self.app.updates.check.assert_called_once()
        self.app._preferences_down(1, 900, uy)
        self.app.updates.install.assert_not_called()
        self.assertTrue(self.app.updates.confirming)
        self.app._preferences_down(1, 200, uy)
        self.assertFalse(self.app.updates.confirming)
        self.app._preferences_down(1, 900, uy)
        self.app._preferences_down(1, 900, uy)
        self.app.updates.install.assert_called_once()
        self.assertFalse(self.bridge.events)
        self.assertFalse(self.config.exists())

    def test_unsaved_settings_block_install_without_saving_or_discarding(self):
        from armada_dual_screen_input.input_settings import GENERAL_UPDATE_BUTTON_TOP
        self.enter()
        self.app.preferences.change('sensitivity', 3.)
        self.app.preferences.section = 'general'
        self.app.updates = SimpleNamespace(available=True, confirming=True, install=Mock())
        self.app._preferences_down(1, 900, GENERAL_UPDATE_BUTTON_TOP + 20)
        self.app.updates.install.assert_not_called()
        self.assertTrue(self.app.preferences.dirty)
        self.assertFalse(self.config.exists())

    def uninstall_model(self):
        from armada_dual_screen_input.uninstall_controller import UninstallController
        self.work = []
        self.launch = Mock()
        self.app.uninstall = UninstallController(self.config.parent, dispatch=lambda fn: fn(),
            changed=Mock(), launch=self.launch, background=self.work.append)
        self.app.uninstall.managed = True
        self.addCleanup(self.app.uninstall.close)
        self.app.updates = SimpleNamespace(busy=False, confirming=False, refresh=Mock(), check=Mock())
        self.app._watch_updates = Mock()
        self.app.preferences.section = 'general'

    def test_uninstall_requires_separate_confirmation_and_never_sends_game_input(self):
        from armada_dual_screen_input.input_settings import GENERAL_UNINSTALL_BUTTON_TOP
        dy = GENERAL_UNINSTALL_BUTTON_TOP + 20
        self.enter(); self.uninstall_model()
        self.app._preferences_down(1, 900, dy)
        self.assertFalse(self.work)
        self.app._preferences_down(1, 200, dy)
        self.assertTrue(self.app.uninstall.confirming)
        self.app._preferences_down(1, 200, dy)
        self.assertFalse(self.app.uninstall.confirming)
        self.app._preferences_down(1, 200, dy)
        self.app._preferences_down(1, 900, dy)
        self.assertEqual(len(self.work), 1)
        self.launch.assert_not_called()
        self.assertFalse(self.bridge.events)
        self.assertFalse(self.config.exists())

    def test_uninstall_blocked_by_unsaved_settings_or_update_and_confirmation_clears_on_navigation(self):
        from armada_dual_screen_input.input_settings import GENERAL_UNINSTALL_BUTTON_TOP
        dy = GENERAL_UNINSTALL_BUTTON_TOP + 20
        self.enter(); self.uninstall_model()
        self.app.preferences.change('sensitivity', 3.)
        self.app._preferences_down(1, 200, dy)
        self.assertFalse(self.app.uninstall.confirming)
        self.app.preferences.discard()
        self.app.updates.busy = True
        self.app._preferences_down(1, 200, dy)
        self.assertFalse(self.app.uninstall.confirming)
        self.app.updates.busy = False
        self.app._preferences_down(1, 200, dy)
        self.assertTrue(self.app.uninstall.confirming)
        self.app._preferences_down(1, 100, 250)
        self.assertFalse(self.app.uninstall.confirming)
        self.assertFalse(self.work)

    def test_update_actions_are_blocked_while_uninstall_is_starting(self):
        from armada_dual_screen_input.input_settings import GENERAL_UPDATE_BUTTON_TOP
        self.enter(); self.uninstall_model()
        self.app.uninstall.request(); self.app.uninstall.run()
        self.app.preferences.section = 'general'
        self.app._preferences_down(1, 200, GENERAL_UPDATE_BUTTON_TOP + 20)
        self.app.updates.check.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_general_page_does_not_leave_update_and_uninstall_armed_together(self):
        from armada_dual_screen_input.input_settings import (
            GENERAL_UPDATE_BUTTON_TOP, GENERAL_UNINSTALL_BUTTON_TOP,
        )
        uy = GENERAL_UPDATE_BUTTON_TOP + 20
        dy = GENERAL_UNINSTALL_BUTTON_TOP + 20
        self.enter(); self.uninstall_model()
        self.app.updates.available = True
        self.app.updates.install = Mock()
        self.app.uninstall.request()
        self.app._preferences_down(1, 900, uy)  # Request update confirmation.
        self.assertFalse(self.app.uninstall.confirming)
        self.assertTrue(self.app.updates.confirming)
        self.app._preferences_down(1, 200, dy)  # Request uninstall confirmation.
        self.assertFalse(self.app.updates.confirming)
        self.assertTrue(self.app.uninstall.confirming)
        self.app._preferences_down(1, 200, uy)  # Checking cancels uninstall intent.
        self.assertFalse(self.app.uninstall.confirming)
        self.app.updates.check.assert_called_once()
        self.app._preferences_down(1, 900, uy)
        self.assertTrue(self.app.updates.confirming)
        self.app._preferences_down(1, 1000, 340)  # Editing language cancels intent.
        self.assertFalse(self.app.updates.confirming)
        self.assertTrue(self.app.preferences.dirty)
        self.assertFalse(self.work)
        self.app.updates.install.assert_not_called()
        self.assertFalse(self.bridge.events)
        self.assertFalse(self.config.exists())


if __name__ == "__main__":
    unittest.main()
