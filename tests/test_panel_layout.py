"""Check compact panel routing without creating a window or input device.

The real adapter needs Linux GTK to import. Reuse the existing keyboard test's
fake app setup through a module alias, without importing or inheriting its test
class into unittest discovery. No GTK loop, Steam connection or uinput runs.
"""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


IS_LINUX = sys.platform == "linux"
if IS_LINUX:
    import test_panel_keyboard as keyboard_fixture


@unittest.skipUnless(IS_LINUX, "Real PanelApp routing requires Linux GTK")
class CompactPanelLayoutTests(unittest.TestCase):
    def setUp(self):
        keyboard_fixture.PanelKeyboardTests.setUp(self)
        self.panel = keyboard_fixture.panel_app
        self.app.mode = "split"
        self.app.session_mode = "game"
        self.app.collapsed = False
        self.app._physical_sequences = set()
        self.app.show_debug_hud = False
        self.app.window = SimpleNamespace(get_mapped=Mock(return_value=True))
        self.app.keyboard_guard = Mock()
        self.app.position = Mock(active=False, armed=False, enable_label='启用触摸')
        self.app.touch_mode = 'position'
        self.app._touch_menu_open = False
        self.app._position_revision = self.app.position.revision
        self.app._position_draw_state = None
        self.app.touch = SimpleNamespace(release_all=Mock())
        self.app.gesture.touch_down = Mock()
        self.app.gesture.touch_move = Mock()
        self.app.gesture.touch_up = Mock()
        self.app.gesture.set_settings = Mock()
        self.app.burn_in = SimpleNamespace(notify_mode_change=Mock(), idle_floor=1.0)
        self.app.mirror_cfg = {"mirror_dim": False}
        self.app.gleipnir_cfg = {"gleipnir_ribbon": False}
        self.app.save_config = Mock()
        self.app.update_mode_bounds()
        # Tripwires make an accidental change to this fixture fail before it
        # can create a UI or a kernel input device.
        self.addCleanup(patch.stopall)
        patch.object(self.panel.upstream, "UInputBridge",
                     side_effect=AssertionError("No input devices in tests")).start()
        patch.object(self.panel.Gtk, "Window",
                     side_effect=AssertionError("No GTK windows in tests")).start()

    def test_header_exposes_three_modes_and_has_no_overlapping_buttons(self):
        buttons = self.panel.upstream.HEADER_BUTTONS
        names = [name for name, _, _ in buttons]
        self.assertEqual(names[:3], ["trackpad", "split", "position"])
        self.assertTrue({"keyboard", "settings", "hud"}.isdisjoint(names))
        self.assertEqual(len(names), len(set(names)))
        for (_, x, width), (_, next_x, _) in zip(buttons, buttons[1:]):
            # Hit tests include both edges, so a positive gap is required.
            self.assertLess(x + width, next_x)
        for name, x, width in buttons:
            self.assertGreaterEqual(x, 0)
            self.assertGreater(width, 0)
            self.assertLessEqual(x + width, self.panel.SCREEN_WIDTH)
        self.assertEqual(self.app._header_button_look("split")[0], "Keys+Pad")
        self.assertEqual(self.app._header_button_look("position")[0], "Touchscreen")

    def test_header_mode_buttons_route_to_the_three_visible_modes(self):
        with patch.object(self.app, "set_mode") as select:
            for mode in ("trackpad", "split", "position"):
                _, x, width = next(button for button in self.panel.upstream.HEADER_BUTTONS
                                   if button[0] == mode)
                self.app._handle_header_touch(1, x + width / 2, 30, True)
                select.assert_called_with(mode, restart_hint=False)
        self.assertFalse(self.bridge.events)

    def test_status_strip_is_inert_through_move_and_lift_in_both_modes(self):
        for mode in ("trackpad", "split", "position"):
            for y in (80.0, 102.0, 123.999):
                with self.subTest(mode=mode, y=y), patch.object(self.app, "set_mode") as select:
                    self.app.mode = mode
                    self.app._handle_touch_down(17, 620, y, 1.0)
                    self.assertEqual(self.app._touch_owner[17], "status")
                    # A status touch keeps its original ownership even when
                    # dragged over the keyboard or header.
                    self.app._handle_touch_move(17, 620, 700, 1.1)
                    self.app._handle_timed_touch_move(17, 620, 20, 1.2, 0.01)
                    self.app._handle_touch_up(17, 1.3)
                    self.assertNotIn(17, self.app._touch_owner)
                    self.assertEqual(self.app.mode, mode)
                    select.assert_not_called()
        self.app.gesture.touch_down.assert_not_called()
        self.app.gesture.touch_move.assert_not_called()
        self.app.gesture.touch_up.assert_not_called()
        self.app.keyboard_guard.update.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_compact_header_and_split_boundaries_match_touch_routing(self):
        upstream = self.panel.upstream
        self.assertEqual(upstream.HEADER_BUTTONS_H, 80)
        self.assertEqual(upstream.STATUS_RIBBON_H, 44)
        self.assertEqual(upstream.HEADER_HEIGHT, 124)
        self.assertEqual(upstream.SPLIT_Y, 500)
        for mode in ("trackpad", "split"):
            self.app.mode = mode
            for y, expected in ((79.999, "header"), (80, "ribbon"),
                                (123.999, "ribbon"), (124, "trackpad"),
                                (499.999, "trackpad"),
                                (500, "keyboard" if mode == "split" else "trackpad")):
                with self.subTest(mode=mode, y=y):
                    self.assertEqual(self.app._owner_at(620, y), expected)
        self.app.mode = "split"
        self.app.update_mode_bounds()
        self.assertEqual(self.app.kb_layout.y, 500)
        self.assertEqual(self.app.kb_layout.height, 580)
        self.assertEqual(self.app.kb_layout.rows[0][0].y, 510)
        # Default compact layout has wide, centered letter rows.
        key_q = self.app.kb_layout.rows[1][0]
        key_a = self.app.kb_layout.rows[2][0]
        key_z = self.app.kb_layout.rows[3][1]
        self.assertGreater(key_q.w, 105.0)
        self.assertLess(key_q.x, key_a.x)
        self.assertLess(key_a.x, key_z.x)
        # Full PC 60% layout preserves standard diagonal stagger.
        self.app._set_keyboard_layout("full", save=False)
        key_1 = self.app.kb_layout.rows[0][1]
        key_q = self.app.kb_layout.rows[1][1]
        key_a = self.app.kb_layout.rows[2][1]
        key_z = self.app.kb_layout.rows[3][1]
        self.assertLess(key_1.x, key_q.x)
        self.assertLess(key_q.x, key_a.x)
        self.assertLess(key_a.x, key_z.x)

    def test_saved_modes_load_and_removed_pages_fall_back_without_rewriting_config(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "config.json"
            with patch.object(self.panel.upstream, "CONFIG_PATH", str(config)):
                for old_mode in ("keyboard", "settings", "mirror", "split", "trackpad", "position"):
                    with self.subTest(mode=old_mode):
                        before = json.dumps({"mode": old_mode, "scroll_speed": 1,
                                             "scroll_scale": 0.25,
                                             "keyboard_repeat_interval_ms": 60}).encode()
                        config.write_bytes(before)
                        self.app.load_config()
                        self.assertEqual(self.app.mode,
                                         {"trackpad": "trackpad", "position": "position"}.get(old_mode, "split"))
                        self.assertEqual(self.app.scroll_scale, 0.25)
                        self.assertEqual(self.app.keyboard_cfg["keyboard_repeat_interval_ms"], 60)
                        self.assertEqual(config.read_bytes(), before)

    def test_saved_touch_submode_loads_without_rewriting_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'config.json'
            with patch.object(self.panel.upstream, 'CONFIG_PATH', str(config)):
                for requested, expected in (('direct','direct'), ('position','position'),
                                             ('unknown','position'), (None,'position')):
                    before = json.dumps({'mode':'position', 'touch_mode':requested,
                                         'scroll_scale':.1, 'keyboard_language':'zh_CN',
                                         'future_field':42}).encode()
                    config.write_bytes(before)
                    self.app.load_config()
                    self.assertEqual(self.app.touch_mode, expected)
                    self.assertEqual(self.app.input_cfg['scroll_scale'], .1)
                    self.assertEqual(self.app.input_cfg['keyboard_language'], 'zh_CN')
                    self.assertEqual(config.read_bytes(), before)

    def test_position_icon_changes_apply_only_after_successful_save(self):
        from armada_dual_screen_input.input_settings import SettingsDraft, marker_style_tiles
        legacy_colors = {'marker_idle_color': '#B494FF', 'marker_pressed_color': '#FFFFFF'}
        draft = SettingsDraft({'position_marker_style': 'ring', **legacy_colors})
        draft.section = 'position'
        self.app.preferences = draft
        self.app.input_cfg = dict(draft.saved)
        self.app.scroll_output = SimpleNamespace(scale=1., rest_x=0., rest_y=0.)
        self.app.languages = None
        self.app.position.position_style = 'ring'
        self.app.position.frame_rate = 'auto'
        tiles = {style: (left+width/2, top+height/2)
                 for style, left, top, width, height in marker_style_tiles()}
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'config.json'
            config.write_text(json.dumps({'touch_mode': 'direct', 'future_field': 42, **legacy_colors}))
            before = config.read_bytes()
            with patch.object(self.panel.upstream, 'CONFIG_PATH', str(config)), \
                    patch.object(self.panel, 'configure', return_value=False):
                for style in ('reticle', 'pixel_hand', 'glove', 'ring_white'):
                    self.app._preferences_down(10, *tiles[style])
                    self.assertEqual(draft.values['position_marker_style'], style)
                    self.assertEqual(self.app.position.position_style, 'ring')
                    self.assertEqual(config.read_bytes(), before)
                self.app._preferences_down(11, 750, 1020)
                self.assertEqual(draft.values['position_marker_style'], 'ring')
                self.assertFalse(draft.dirty)
                self.app._preferences_down(12, *tiles['reticle'])
                before_repeat = dict(draft.values)
                self.app._preferences_down(12, *tiles['reticle'])
                self.assertEqual(draft.values, before_repeat)
                self.app._preferences_down(13, 1000, 1020)
                self.assertEqual(self.app.position.position_style, 'reticle')
                saved = json.loads(config.read_text())
                self.assertEqual(saved['position_marker_style'], 'reticle')
                self.assertEqual(saved['touch_mode'], 'direct')
                self.assertEqual(saved['future_field'], 42)
                for key, value in legacy_colors.items():
                    self.assertEqual(saved[key], value)
                self.assertFalse(draft.dirty)
        self.app.position.start.assert_not_called()
        self.app.position.touch.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_failed_position_icon_save_preserves_running_choice_and_draft(self):
        from armada_dual_screen_input.input_settings import SettingsDraft
        draft = SettingsDraft({})
        draft.change('position_marker_style', 'glove')
        self.app.preferences = draft
        self.app.input_cfg = dict(draft.saved)
        self.app.position.position_style = 'ring'
        with patch.object(self.panel, 'write_settings', side_effect=OSError('full')):
            self.app._save_preferences()
        self.assertEqual(self.app.position.position_style, 'ring')
        self.assertEqual(self.app.input_cfg['position_marker_style'], 'ring')
        self.assertEqual(draft.values['position_marker_style'], 'glove')
        self.assertTrue(draft.error)
        self.assertTrue(draft.dirty)
        self.assertFalse(self.bridge.events)

    def test_legacy_mode_calls_normalize_and_guard_tracks_visible_keyboard(self):
        for requested, expected, suppress in (("mirror", "split", True),
                                               ("keyboard", "split", True),
                                               ("settings", "split", True),
                                               ("trackpad", "trackpad", False),
                                               ("split", "split", True)):
            with self.subTest(mode=requested):
                self.app.keyboard_guard.update.reset_mock()
                self.app.set_mode(requested, restart_hint=False)
                self.assertEqual(self.app.mode, expected)
                self.app.keyboard_guard.update.assert_called_once_with(suppress)
        self.assertFalse(self.bridge.events)

    def test_unknown_mode_calls_are_ignored_without_touch_or_guard_changes(self):
        self.app.mode = "trackpad"
        for requested in ("", "unknown", None):
            with self.subTest(mode=requested):
                self.app.set_mode(requested)
                self.assertEqual(self.app.mode, "trackpad")
        self.app.touch.release_all.assert_not_called()
        self.app.save_config.assert_not_called()
        self.app.keyboard_guard.update.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_position_header_contacts_and_stale_ids_do_not_move_upper_pointer(self):
        self.app.mode = "position"
        self.app._touch_owner[2] = 'header'
        for tid in (2, 999):
            self.app._handle_touch_move(tid, 620, 650, 1.0)
            self.app._handle_timed_touch_move(tid, 620, 660, 1.1, 0.01)
            self.app._handle_touch_up(tid, 1.2)
        self.app.position.touch.assert_not_called()
        self.app.gesture.touch_move.assert_not_called()
        self.app.gesture.touch_up.assert_not_called()

    def test_enter_position_releases_keyboard_guard_and_leave_stops_native_input(self):
        self.app.set_mode('position')
        self.assertEqual(self.app.mode, 'position')
        self.app.position.start.assert_called_once()
        self.app.keyboard_guard.update.assert_called_with(False)
        self.app.position.stop.reset_mock()
        self.app.set_mode('split')
        self.app.position.stop.assert_called_once()
        self.app.keyboard_guard.update.assert_called_with(True)
        self.assertFalse(self.bridge.events)

    def test_discard_pre_arm_contacts_does_not_pause_new_native_sender(self):
        self.app.touch.release_all.side_effect = lambda: self.app._cancel_contact(7, 1.0)
        self.app._clear_panel_contacts()
        self.app.position.pause.assert_not_called()
        self.app._cancel_contact(8, 2.0)
        self.app.position.pause.assert_called_once()

    def test_unmap_stops_position_and_restores_native_steam_keyboard(self):
        self.app.mode = 'position'
        self.app._on_unmap()
        self.app.position.stop.assert_called_once()
        self.app.touch.release_all.assert_called_once()
        self.app.keyboard_guard.update.assert_called_with(False)
        self.assertFalse(self.bridge.events)

    def test_logical_contact_reset_preserves_physical_down_gate_until_actual_end(self):
        self.app.mode = 'position'
        self.app.touch = Mock()
        self.app.burn_in.record_touch = Mock()
        sequence = object()
        event = SimpleNamespace(get_event_sequence=lambda: sequence,
                                get_time=lambda: 100, x=300, y=20,
                                touch=SimpleNamespace(emulating_pointer=False),
                                get_pointer_emulated=lambda:False,
                                type=self.panel.Gdk.EventType.TOUCH_BEGIN)
        self.app._on_touch(None, event)
        self.app._clear_panel_contacts()
        self.assertEqual(self.app._physical_sequences, {sequence})
        event.type = self.panel.Gdk.EventType.TOUCH_END
        self.app._on_touch(None, event)
        self.assertFalse(self.app._physical_sequences)

    def test_expanding_touch_stays_down_for_auto_enable_gate(self):
        self.app.collapsed = True
        sequence = object()
        event = SimpleNamespace(get_event_sequence=lambda: sequence,
                                touch=SimpleNamespace(emulating_pointer=True),
                                get_pointer_emulated=lambda:True,
                                type=self.panel.Gdk.EventType.TOUCH_BEGIN)
        with patch.object(self.app, '_set_collapsed') as expand:
            self.app._on_touch(None, event)
        expand.assert_called_once_with(False)
        self.assertEqual(self.app._physical_sequences, {sequence})

    def test_position_contacts_only_reach_capture_free_controller(self):
        self.app.mode = 'position'
        self.app._handle_touch_down(21, 620, 600, 1.)
        self.app._handle_touch_move(21, 640, 600, 1.1)
        self.app._handle_timed_touch_move(21, 660, 600, 1.2, .01)
        self.app._handle_touch_up(21, 1.3)
        self.assertEqual([c.args[0] for c in self.app.position.touch.call_args_list],
                         ['begin', 'move', 'move', 'end'])
        self.assertEqual(self.app.position.touch.call_args_list[2].kwargs,
                         {'motion_interval': .01})
        self.app.gesture.touch_down.assert_not_called()
        self.app.gesture.touch_move.assert_not_called()
        self.app.gesture.touch_up.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_position_controls_do_not_emit_mouse_buttons(self):
        self.app.mode = 'position'
        selector = self.panel.touchscreen_selector
        for mode in ('direct', 'position'):
            self.app._handle_touch_down(9, selector.BUTTON.x+20, 30, 1.)
            self.app._handle_touch_up(9, 1.1)
            _, _, rect = next(t for t in selector.OPTIONS if t[0] == mode)
            self.app._handle_touch_down(10, rect.x+rect.width/2, rect.y+rect.height/2, 1.)
            self.app._handle_touch_move(10, 620, 600, 1.1)
            self.app._handle_timed_touch_move(10, 620, 700, 1.2, .01)
            self.app._handle_touch_up(10, 1.3)
        for key in ('pen',):
            _, x, width = next(b for b in self.panel.upstream.HEADER_BUTTONS if b[0] == key)
            self.app._handle_header_touch(1, x+width/2, 30, True)
        self.assertEqual([c.args for c in self.app.position.set_touch_mode.call_args_list],
                         [('direct',), ('position',)])
        self.app.position.center.assert_called_once()
        self.app.position.toggle.assert_not_called()
        self.assertEqual(self.app.position.pause.call_count, 2)
        self.app.position.pause.assert_called_with(manual=False)
        self.app.position.touch.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_direct_mode_has_no_pause_or_release_control_and_no_center_action(self):
        self.app.mode = 'position'
        self.app.touch_mode = 'direct'
        with patch.object(self.panel.steam_style, 'draw_header') as draw, \
                patch.object(self.panel.touchscreen_selector, 'draw_button') as selector:
            self.app._draw_header(Mock())
        self.assertEqual(selector.call_args.args[1:], ('direct', False))
        self.assertTrue({'left', 'right', 'pen'}.isdisjoint(
            button[0] for button in draw.call_args.args[2]))
        _, x, width = next(b for b in self.panel.upstream.HEADER_BUTTONS if b[0] == 'pen')
        self.app._handle_header_touch(1, x+width/2, 30, True)
        self.app.position.center.assert_not_called()
        self.app.position.pause.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_dropdown_menu_draws_current_selection_with_shared_hit_geometry(self):
        selector = self.panel.touchscreen_selector
        for selected in ('position', 'direct'):
            with patch.object(self.panel.steam_style, 'button') as draw:
                selector.draw_menu(Mock(), selected)
            self.assertEqual(len(draw.call_args_list), 2)
            for call, (mode, label, rect) in zip(draw.call_args_list, selector.OPTIONS):
                self.assertEqual(call.args[1:],
                                 (rect.x, rect.y, rect.width, rect.height,
                                  label, mode == selected))
                self.assertEqual(call.kwargs, {})

    def test_dropdown_outside_dismiss_does_not_send_touch_or_drag(self):
        self.app.mode = 'position'
        selector = self.panel.touchscreen_selector
        for x, y in ((620, 152), (300, 124), (300, 220), (620, 660)):
            self.app._handle_touch_down(9, selector.BUTTON.x+20, 30, 1.)
            self.app._handle_touch_up(9, 1.1)
            self.app._handle_touch_down(10, x, y, 1.)
            self.assertFalse(self.app._touch_menu_open)
            self.assertEqual(self.app._touch_owner[10], 'touch_selector')
            self.app._handle_touch_move(10, 620, 700, 1.1)
            self.app._handle_timed_touch_move(10, 620, 700, 1.2, .01)
            self.app._handle_touch_up(10, 1.3)
        self.app.position.set_touch_mode.assert_not_called()
        self.app.position.touch.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_reselecting_current_dropdown_option_preserves_submode_and_config(self):
        self.app.mode = 'position'
        selector = self.panel.touchscreen_selector
        self.app._handle_touch_down(9, selector.BUTTON.x+20, 30, 1.)
        self.app._handle_touch_up(9, 1.1)
        _, _, rect = selector.OPTIONS[0]
        self.app._handle_touch_down(10, rect.x+20, rect.y+20, 1.)
        self.assertEqual(self.app._touch_owner[10], 'touch_selector')
        self.app._handle_touch_up(10, 1.1)
        self.app.position.set_touch_mode.assert_not_called()
        self.app.save_config.assert_not_called()
        self.app.position.touch.assert_not_called()

    def test_open_menu_blocks_auto_rearm_after_all_fingers_lift(self):
        self.app.mode = 'position'
        self.app._physical_sequences.clear()
        self.app._touch_menu_open = True
        self.app._on_position_tick()
        self.app.position.tick.assert_called_with(contacts_down=True)
        self.app._touch_menu_open = False
        self.app._on_position_tick()
        self.app.position.tick.assert_called_with(contacts_down=False)

        # Internal contact cleanup must not dismiss the visible dropdown.
        self.app._touch_menu_open = True
        self.app._discarding_contacts = True
        self.app._cancel_contact(10, 1.)
        self.assertTrue(self.app._touch_menu_open)
        self.app._discarding_contacts = False
        self.app._cancel_contact(10, 1.1)
        self.assertFalse(self.app._touch_menu_open)

    def test_closed_dropdown_restores_original_input_top_without_blank_control_row(self):
        self.app.mode = 'position'
        for y in (124, 160, 220, 239.999):
            self.app._handle_touch_down(10, 300, y, 1.)
            self.assertEqual(self.app._touch_owner[10], 'position')
            self.app._handle_touch_up(10, 1.1)
        self.assertEqual([c.args[0] for c in self.app.position.touch.call_args_list],
                         ['begin', 'end']*4)

    def test_leaving_touch_page_closes_dropdown_and_old_contact_stays_inert(self):
        self.app.mode = 'position'
        selector = self.panel.touchscreen_selector
        self.app._handle_touch_down(10, selector.BUTTON.x+20, 30, 1.)
        self.app.set_mode('split')
        self.assertFalse(self.app._touch_menu_open)
        self.app._touch_owner[10] = 'touch_selector'
        self.app._handle_touch_move(10, 620, 700, 1.1)
        self.app._handle_timed_touch_move(10, 620, 700, 1.2, .01)
        self.app._handle_touch_up(10, 1.3)
        self.app.gesture.touch_move.assert_not_called()
        self.app.gesture.touch_up.assert_not_called()
        self.assertFalse(self.bridge.events)

    def test_position_collapse_unmap_release_and_expand_waits_for_new_group(self):
        self.app.mode = 'position'
        with patch.object(self.app, '_apply_anchors'):
            self.app._set_collapsed(True)
            self.app.position.stop.assert_called_once()
            self.app.position.start.assert_not_called()
            self.app._set_collapsed(False)
        self.app.position.start.assert_called_once()
        self.app.position.toggle.assert_not_called()
        self.app.position.stop.reset_mock()
        self.app._on_unmap()
        self.app.position.stop.assert_called_once()

    def test_position_draw_has_no_image_or_capture_path(self):
        self.app.mode = 'position'
        widget = SimpleNamespace(get_allocation=lambda:SimpleNamespace(width=689,height=542))
        self.assertFalse(hasattr(self.app, 'mirror'))
        self.assertFalse(hasattr(self.app, '_draw_mirror'))
        with patch.object(self.app, '_draw_ui'), patch.object(self.app, '_draw_position') as draw:
            self.app.on_draw(widget, Mock())
            draw.assert_called_once()

    def test_position_is_not_opened_on_desktop(self):
        self.app.session_mode = 'desktop'
        self.app.set_mode('position')
        self.assertEqual(self.app.mode, 'split')
        self.app.position.start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
