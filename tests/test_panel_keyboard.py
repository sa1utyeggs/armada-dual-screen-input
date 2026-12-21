"""Exercise the real panel's touch-to-keyboard routing without a UI or uinput.

Run on Linux with the panel's GTK dependencies. macOS deliberately skips the
integration checks; the pure KeyboardPulses tests remain cross-platform.
"""
import os
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from armada_dual_screen_input.keyboard_pulses import KeyboardPulses
from test_keyboard_pulses import FakeScheduler


IS_LINUX = sys.platform == "linux"
if IS_LINUX:
    # Import the real adapter, but keep its import-time state directory and
    # socket path in a throwaway location, without touching the user's setup.
    with tempfile.TemporaryDirectory() as import_state, patch.dict(os.environ, {
        "XDG_RUNTIME_DIR": import_state,
        "XDG_STATE_HOME": import_state,
    }):
        from armada_dual_screen_input import panel_app
        from keyboard_layout import KeyboardLayout
        from modifiers import CODES, ModifierState


class FakeBridge:
    def __init__(self, scheduler):
        self.scheduler = scheduler
        self.events = []
        self.held_keys = set()

    def key(self, code, down):
        self.events.append((self.scheduler.now, code, down))
        if down:
            self.held_keys.add(code)
        else:
            self.held_keys.discard(code)

    def release_all(self):
        for code in sorted(self.held_keys):
            self.key(code, False)


@unittest.skipUnless(IS_LINUX, "Real PanelApp integration requires Linux GTK")
class PanelKeyboardTests(unittest.TestCase):
    def setUp(self):
        self.scheduler = FakeScheduler()
        self.bridge = FakeBridge(self.scheduler)
        # Never run PanelApp.__init__: it creates GTK and /dev/uinput objects.
        self.app = panel_app.PanelApp.__new__(panel_app.PanelApp)
        self.app.bridge = self.bridge
        self.app.key_pulses = KeyboardPulses(
            send_key=self.bridge.key,
            schedule=self.scheduler.schedule,
            cancel=self.scheduler.cancel,
        )
        self.bridge.tap_key = self.app.key_pulses.tap
        self.app.mode = "keyboard"
        self.app.ui_hidden = False
        self.app._cleaned = False
        self.app._physical_sequences = set()
        self.app.position = None
        self.app._touch_owner = {}
        self.app._slider_drag = None
        self.app.held_ui_button = None
        self.app.held_ui_button_tid = None
        self.app.held_key = None
        self.app.held_key_tid = None
        self.app.active_key_press = None
        self.app.active_key_tid = None
        self.app.last_key_label = ""
        self.app.last_event_time = 0
        self.app._repeat_stop = threading.Event()
        self.app._repeat_thread = None
        self.app.input_lock = threading.RLock()
        self.app.mods = ModifierState()
        self.app.keyboard_cfg = dict(panel_app.upstream.keyboard_settings.DEFAULTS)
        self.app.kb_layout = KeyboardLayout(
            0, panel_app.upstream.HEADER_HEIGHT,
            panel_app.SCREEN_WIDTH,
            panel_app.SCREEN_HEIGHT - panel_app.upstream.HEADER_HEIGHT,
        )
        self.app.drawing_area = SimpleNamespace(queue_draw=lambda: None)
        self.app.gesture = SimpleNamespace(
            glide_stop=threading.Event(), reset_all=lambda: None,
        )
        self.addCleanup(self.app.key_pulses.close)
        # Parent handlers schedule drawing with GLib, but no real main loop
        # should run during these input-order checks.
        self.addCleanup(patch.stopall)
        patch.object(panel_app.upstream.GLib, "idle_add", return_value=1).start()
        patch.object(panel_app.upstream.time, "monotonic", side_effect=(
            lambda: 1000 + self.scheduler.now / 1000
        )).start()

    def key(self, label):
        return next(key for row in self.app.kb_layout.rows for key in row if key.label == label)

    def down(self, label, tid):
        key = next(key for row in self.app.kb_layout.rows for key in row if key.label == label)
        self.app._handle_touch_down(
            tid, key.x + key.w / 2, key.y + key.h / 2,
            self.scheduler.now / 1000,
        )
        return key.code

    def up(self, tid):
        self.app._handle_touch_up(tid, self.scheduler.now / 1000)

    def move_to(self, label, tid):
        key = next(key for row in self.app.kb_layout.rows for key in row if key.label == label)
        self.app._handle_touch_move(
            tid, key.x + key.w / 2, key.y + key.h / 2,
            self.scheduler.now / 1000,
        )
        return key.code

    def test_ordinary_touch_input_never_sleeps_and_commits_on_release(self):
        with patch("time.sleep", side_effect=AssertionError("GTK callback blocked")):
            code = self.down("a", 1)
        # Character key previews while held and commits on release.
        self.assertEqual(self.bridge.events, [])
        self.assertEqual(self.app.active_key_press, code)
        self.scheduler.advance(500)
        # Character keys never auto-repeat while held.
        self.assertEqual(self.bridge.events, [])
        self.up(1)
        self.assertEqual(self.bridge.events, [(500, code, True)])
        self.scheduler.advance(20)
        self.assertEqual(self.bridge.events[-1], (520, code, False))
        self.assertFalse(self.bridge.held_keys)
        self.assertIsNone(self.app.held_key)
        self.assertIsNone(self.app.active_key_press)

    def test_slide_to_select_character_and_slide_out_to_cancel(self):
        self.down("a", 1)
        s_code = self.move_to("s", 1)
        self.assertEqual(self.app.active_key_press, s_code)
        self.assertEqual(self.bridge.events, [])
        # Slide onto a non-character key cancels preview without emitting anything.
        self.move_to("Bksp", 1)
        self.assertIsNone(self.app.active_key_press)
        self.up(1)
        self.assertEqual(self.bridge.events, [])

        # Slide onto non-character then back onto character commits the final character.
        self.down("a", 2)
        self.move_to("Bksp", 2)
        d_code = self.move_to("d", 2)
        self.assertEqual(self.app.active_key_press, d_code)
        self.up(2)
        self.assertEqual(self.bridge.events, [(0, d_code, True)])
        self.scheduler.advance(20)
        self.assertEqual(self.bridge.events[-1], (20, d_code, False))

    def test_two_finger_rollover_commits_previous_character_without_dropping(self):
        a_code = self.down("a", 1)
        self.scheduler.advance(10)
        s_code = self.down("s", 2)
        # Pressing 's' immediately commits 'a' and switches preview to 's'.
        self.assertEqual(self.bridge.events, [(10, a_code, True)])
        self.assertEqual(self.app.active_key_press, s_code)
        self.scheduler.advance(25)
        self.up(1)  # Lifting old finger must not affect 's'.
        self.assertEqual(self.app.active_key_press, s_code)
        self.up(2)
        self.assertEqual(self.bridge.events[-1], (35, s_code, True))
        self.scheduler.advance(20)
        self.assertFalse(self.bridge.held_keys)

    def test_visual_feedback_never_extends_logical_key_ownership(self):
        from armada_dual_screen_input.key_feedback import KeyFeedback
        feedback=KeyFeedback(self.scheduler.schedule,self.scheduler.cancel,lambda:None,
                             clock=lambda:self.scheduler.now/1000)
        self.app.key_feedback=feedback; self.addCleanup(feedback.close)
        code=self.down('a',1)
        self.scheduler.advance(3); self.up(1)
        self.scheduler.advance(20)
        self.assertEqual(self.bridge.events,[(3,code,True),(23,code,False)])
        self.assertIsNone(self.app.held_key)
        self.assertEqual(feedback.visible,{code})
        feedback.painted([code]); self.scheduler.advance(60)
        self.assertFalse(feedback.visible)
        self.down('s',2); self.app._reset_input()
        self.assertFalse(feedback.visible)
        self.assertFalse(self.bridge.held_keys)

    def test_fast_same_key_old_release_cannot_end_new_press(self):
        code = self.down("Bksp", 1)
        old_release = self.scheduler.callbacks[1]
        self.scheduler.advance(5)
        self.up(1)
        self.down("Bksp", 2)
        self.assertEqual(self.bridge.events, [
            (0, code, True), (5, code, False), (5, code, True),
        ])
        old_release()
        self.assertIn(code, self.bridge.held_keys)
        self.assertEqual(len(self.bridge.events), 3)
        self.scheduler.advance(20)
        self.assertEqual(self.bridge.events[-1], (25, code, False))
        self.up(2)

    def test_latched_shift_is_released_after_pending_character_and_preserved_on_cancel(self):
        self.down("Shift", 1)
        self.up(1)
        self.assertTrue(self.app.mods.latched("shift"))
        # Sliding off to cancel must keep latched Shift active.
        self.down("a", 2)
        self.move_to("Bksp", 2)
        self.up(2)
        self.assertTrue(self.app.mods.latched("shift"))
        # Normal release commits character then releases latched Shift.
        code = self.down("a", 3)
        self.scheduler.advance(5)
        self.up(3)
        self.assertEqual(self.bridge.events, [
            (0, CODES["shift"], True), (5, code, True),
            (5, code, False), (5, CODES["shift"], False),
        ])
        self.assertFalse(self.app.mods.active("shift"))
        self.assertFalse(self.bridge.held_keys)

    def test_held_shift_applies_to_multiple_characters(self):
        self.down("Shift", 1)
        a = self.down("a", 2)
        self.scheduler.advance(5)
        self.up(2)
        self.assertTrue(self.app.mods.active("shift"))
        self.scheduler.advance(25)
        s = self.down("s", 3)
        self.assertEqual(self.app.last_key_label, "S")
        self.scheduler.advance(5)
        self.up(3)
        self.assertTrue(self.app.mods.active("shift"))
        self.scheduler.advance(25)
        self.up(1)
        self.assertEqual(self.bridge.events, [
            (0, CODES["shift"], True), (5, a, True), (25, a, False),
            (35, s, True), (55, s, False), (60, CODES["shift"], False),
        ])
        self.assertFalse(self.bridge.held_keys)

    def test_modifier_release_flushes_pulse_without_stopping_function_key_repeat(self):
        self.down("Shift", 1)
        code = self.down("Bksp", 2)
        self.scheduler.advance(5)
        self.up(1)
        self.assertEqual(self.bridge.events[-2:], [
            (5, code, False), (5, CODES["shift"], False),
        ])
        self.assertEqual(self.app.held_key_tid, 2)
        self.scheduler.advance(345)
        self.assertEqual(self.bridge.events[-1], (350, code, True))
        self.scheduler.advance(60)
        self.assertEqual(self.bridge.events[-2:], [(370, code, False), (410, code, True)])
        self.up(2)
        self.assertFalse(self.bridge.held_keys)

    def test_reset_releases_function_key_then_modifier_and_cancels_future_input(self):
        self.down("Shift", 1)
        code = self.down("Bksp", 2)
        callbacks = list(self.scheduler.callbacks.values())
        self.scheduler.advance(5)
        self.app._reset_input()
        self.assertEqual(self.bridge.events[-2:], [
            (5, code, False), (5, CODES["shift"], False),
        ])
        self.assertFalse(self.bridge.held_keys)
        self.assertFalse(self.app.mods.active("shift"))
        self.assertFalse(self.app._touch_owner)
        self.assertIsNone(self.app.held_key)
        self.assertIsNone(self.app.active_key_press)
        before = list(self.bridge.events)
        for callback in callbacks:
            callback()
        self.scheduler.advance(1000)
        self.assertEqual(self.bridge.events, before)
        self.assertFalse(self.scheduler.pending)

    def test_panel_uses_configured_350ms_delay_and_60ms_repeat_interval(self):
        code = self.down("Bksp", 1)
        self.scheduler.advance(349)
        self.assertEqual(self.bridge.events, [(0, code, True), (20, code, False)])
        self.scheduler.advance(1)
        self.assertEqual(self.bridge.events[-1], (350, code, True))
        self.scheduler.advance(60)
        self.assertEqual(self.bridge.events[-2:], [(370, code, False), (410, code, True)])
        self.scheduler.advance(60)
        self.assertEqual(self.bridge.events[-2:], [(430, code, False), (470, code, True)])
        self.up(1)

    def test_popup_lingers_60ms_after_character_commit_and_freezes_shift(self):
        self.down("Shift", 1)
        self.up(1)
        self.assertTrue(self.app.mods.active("shift"))
        code_a = self.down("a", 2)
        self.assertEqual(self.app._active_popup_state(), (code_a, True))
        self.up(2)
        # One-shot Shift is released on commit, but lingering popup keeps uppercase 'A' for 60ms.
        self.assertFalse(self.app.mods.active("shift"))
        self.assertEqual(self.app._active_popup_state(), (code_a, True))
        self.scheduler.advance(59)
        self.assertEqual(self.app._active_popup_state(), (code_a, True))
        self.scheduler.advance(1)
        self.assertEqual(self.app._active_popup_state(), (None, False))

    def test_linger_popup_clears_immediately_on_next_key_or_slide_cancel(self):
        code_a = self.down("a", 1)
        self.up(1)
        self.assertEqual(self.app._active_popup_code(), code_a)
        # Pressing Space within 60ms immediately clears the lingering 'a' popup.
        self.scheduler.advance(20)
        self.down("Space", 2)
        self.assertIsNone(self.app._active_popup_code())
        self.up(2)
        self.scheduler.advance(60)
        # Slide-out cancel must NOT linger the popup.
        key_a = self.key("a")
        key_space = self.key("Space")
        self.app._handle_touch_down(3, key_a.x + key_a.w / 2, key_a.y + key_a.h / 2, 1.0)
        self.app._handle_touch_move(3, key_space.x + key_space.w / 2, key_space.y + key_space.h / 2, 1.02)
        self.app._handle_touch_up(3, 1.04)
        self.assertIsNone(self.app._active_popup_code())

    def test_tapping_and_sliding_across_character_gap_has_no_dead_zone(self):
        key_a = self.key("a")
        key_s = self.key("s")
        # Midpoint of the 8px gap between 'a' and 's' (slightly left of center -> 'a').
        gap_x_a = key_a.x + key_a.w + 2.0
        gap_x_s = key_s.x - 2.0
        mid_y = key_a.y + key_a.h / 2
        self.app._handle_touch_down(1, gap_x_a, mid_y, 1.0)
        self.assertEqual(self.app.active_key_press, key_a.code)
        # Sliding across the gap into 's' side switches smoothly without cancelling.
        self.app._handle_touch_move(1, gap_x_s, mid_y, 1.02)
        self.assertEqual(self.app.active_key_press, key_s.code)
        self.app._handle_touch_up(1, 1.04)
        self.scheduler.advance(20)
        self.assertEqual(self.bridge.events, [(0, key_s.code, True), (20, key_s.code, False)])

    def test_compact_sym_layer_direct_shift_and_layout_switching(self):
        self.app._language_consumed = set()
        self.app.key_pulses._send_key = self.app._send_key_pulse
        self.app._set_keyboard_layout("compact", save=False)
        self.assertEqual(self.app._keyboard_layout_mode, "compact")
        self.assertEqual(self.app._keyboard_layer, "abc")
        # Tap ?123 -> enters symbol layer.
        self.down("?123", 1)
        self.up(1)
        self.assertEqual(self.app._keyboard_layer, "sym")
        # Tap '!' -> emits Shift down, KEY_1 down, Shift up, then KEY_1 up 20ms later, staying in sym.
        self.down("!", 2)
        self.up(2)
        self.scheduler.advance(20)
        self.assertEqual(self.app._keyboard_layer, "sym")
        self.assertEqual(self.bridge.events, [
            (0, CODES["shift"], True),
            (0, 2, True),
            (0, CODES["shift"], False),
            (20, 2, False),
        ])
        # Latch Ctrl in sym layer, tap ABC -> Ctrl stays active for Ctrl+C.
        self.down("Ctrl", 3)
        self.up(3)
        self.down("ABC", 4)
        self.up(4)
        self.assertEqual(self.app._keyboard_layer, "abc")
        self.assertTrue(self.app.mods.active("ctrl"))
        # Enter sym again and press Space (without Ctrl/Alt) -> returns to abc.
        self.app._send_keys(self.app.mods.release_all())
        self.down("?123", 5)
        self.up(5)
        self.down("Space", 6)
        self.up(6)
        self.assertEqual(self.app._keyboard_layer, "abc")
        # Switch to Full PC via ?123 -> layout_full, then back to compact via bottom row toggle.
        self.down("?123", 7)
        self.up(7)
        full_toggle = next(k for k in self.app.kb_layout.rows[-1] if k.special == "layout_full")
        with patch.object(panel_app, "write_settings"):
            self.app._handle_touch_down(8, full_toggle.x + full_toggle.w / 2, full_toggle.y + full_toggle.h / 2, 1.0)
            self.app._handle_touch_up(8, 1.02)
        self.assertEqual(self.app._keyboard_layout_mode, "full")
        toggle = next(k for k in self.app.kb_layout.rows[-1] if k.special == "layout_compact")
        with patch.object(panel_app, "write_settings"):
            self.app._handle_touch_down(9, toggle.x + toggle.w / 2, toggle.y + toggle.h / 2, 1.0)
            self.app._handle_touch_up(9, 1.02)
        self.assertEqual(self.app._keyboard_layout_mode, "compact")


if __name__ == "__main__":
    unittest.main()
