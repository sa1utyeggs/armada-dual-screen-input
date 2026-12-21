"""Unit tests for key press popup selection, geometry, candidate avoidance, and damage."""
from types import SimpleNamespace
import unittest

from armada_dual_screen_input.input_settings import DEFAULTS, SettingsDraft, read_settings
from armada_dual_screen_input.keyboard_redraw import (
    KeyboardRedraw,
    active_popup_key,
    hit_test_key,
    is_popup_key,
    popup_damage_rect,
    popup_label,
    popup_rect,
)


def make_key(code, label, *, shift_label=None, x=100.0, y=600.0, w=72.0, h=84.0,
             is_letter=False, is_modifier=False, has_sub_symbol=False, special=None):
    return SimpleNamespace(
        code=code, label=label,
        shift_label=shift_label if shift_label is not None else label.upper(),
        x=x, y=y, w=w, h=h,
        is_letter=is_letter, is_modifier=is_modifier,
        has_sub_symbol=has_sub_symbol, special=special,
    )


class KeyPopupTests(unittest.TestCase):
    def setUp(self):
        self.key_1 = make_key(2, "1", shift_label="!", x=12.0, y=540.0, has_sub_symbol=True)
        self.key_a = make_key(30, "a", shift_label="A", x=200.0, y=710.0, is_letter=True)
        self.key_p = make_key(25, "p", shift_label="P", x=1160.0, y=625.0, is_letter=True)
        self.key_space = make_key(57, "Space", x=360.0, y=950.0, w=400.0)
        self.key_enter = make_key(28, "Enter", x=1060.0, y=710.0, w=160.0)
        self.key_shift = make_key(42, "Shift", x=12.0, y=795.0, w=140.0, is_modifier=True, special="shift")
        self.key_lang = make_key(125, "EN", x=160.0, y=950.0, w=80.0, special="language")
        self.layout = SimpleNamespace(
            shift_active=False, caps_lock=False,
            ctrl_active=False, alt_active=False, super_active=False,
            rows=[
                [self.key_1],
                [self.key_p],
                [self.key_a, self.key_enter],
                [self.key_shift],
                [self.key_lang, self.key_space],
            ],
        )

    def test_only_character_keys_show_popup(self):
        self.assertTrue(is_popup_key(self.key_1))
        self.assertTrue(is_popup_key(self.key_a))
        self.assertTrue(is_popup_key(self.key_p))
        for non_char in (self.key_space, self.key_enter, self.key_shift, self.key_lang):
            self.assertFalse(is_popup_key(non_char))

    def test_popup_label_tracks_shift_and_sub_symbols(self):
        self.assertEqual(popup_label(self.key_a, False), "a")
        self.assertEqual(popup_label(self.key_a, True), "A")
        self.assertEqual(popup_label(self.key_1, False), "1")
        self.assertEqual(popup_label(self.key_1, True), "!")

    def test_popup_rect_clamps_to_screen_edges_and_floats_above_key(self):
        x1, y1, w1, h1 = popup_rect(self.key_1)
        self.assertGreaterEqual(x1, 8.0)
        self.assertLess(y1 + h1, self.key_1.y)

        xp, yp, wp, hp = popup_rect(self.key_p)
        self.assertLessEqual(xp + wp, 1240.0 - 8.0)
        self.assertLess(yp + hp, self.key_p.y)

    def test_candidate_bar_skips_top_row_digits_but_keeps_letters(self):
        # Without candidates, top-row '1' pops up.
        self.assertIs(active_popup_key(self.layout, 2, enabled=True, candidate_visible=False), self.key_1)
        # With candidates visible, top-row '1' is skipped to avoid covering 1-6 candidates.
        self.assertIsNone(active_popup_key(self.layout, 2, enabled=True, candidate_visible=True))
        # Letter keys still pop up while candidates are visible.
        self.assertIs(active_popup_key(self.layout, 30, enabled=True, candidate_visible=True), self.key_a)
        # Releasing key or disabling setting hides popup immediately.
        self.assertIsNone(active_popup_key(self.layout, None, enabled=True, candidate_visible=False))
        self.assertIsNone(active_popup_key(self.layout, 30, enabled=False, candidate_visible=False))

    def test_redraw_regions_include_old_and_new_popup_damage(self):
        redraw = KeyboardRedraw()
        redraw.remember(self.layout, frozenset(), popup=None)
        regs = redraw.regions(self.layout, frozenset({30}), popup=30)
        self.assertIn(popup_damage_rect(self.key_a), regs)
        redraw.remember(self.layout, frozenset({30}), popup=30)
        # Release must still damage the old popup rect so no ghost remains.
        regs_up = redraw.regions(self.layout, frozenset(), popup=None)
        self.assertIn(popup_damage_rect(self.key_a), regs_up)

    def test_release_before_painted_still_erases_queued_popup(self):
        redraw = KeyboardRedraw()
        redraw.remember(self.layout, frozenset(), popup=None)
        # Key pressed: popup queued, but painted() has not yet updated drawn.
        regs_down = redraw.regions(self.layout, frozenset({30}), popup=30)
        self.assertIn(popup_damage_rect(self.key_a), regs_down)
        # Key released immediately before painted() ran: must still erase old popup.
        regs_up = redraw.regions(self.layout, frozenset(), popup=None)
        self.assertIn(popup_damage_rect(self.key_a), regs_up)

    def test_setting_default_and_hit_region(self):
        self.assertTrue(DEFAULTS["keyboard_key_popup"])
        self.assertFalse(read_settings({"keyboard_key_popup": False})["keyboard_key_popup"])
        self.assertTrue(read_settings({"keyboard_key_popup": "false"})["keyboard_key_popup"])
        draft = SettingsDraft({})
        draft.section = "keyboard"
        rows = dict(draft.rows())
        self.assertIn("keyboard_key_popup", rows)
        self.assertEqual(draft.hit(1000, rows["keyboard_key_popup"] + 30), ("toggle", "keyboard_key_popup"))

    def test_hit_test_key_eliminates_character_gaps_without_expanding_function_keys(self):
        key_a = make_key(30, "a", x=100.0, y=710.0, w=72.0, h=84.0, is_letter=True)
        key_s = make_key(31, "s", x=180.0, y=710.0, w=72.0, h=84.0, is_letter=True)
        key_shift = make_key(42, "Shift", x=12.0, y=795.0, w=140.0, h=84.0, is_modifier=True, special="shift")
        key_ctrl = make_key(29, "Ctrl", x=12.0, y=887.0, w=80.0, h=84.0, is_modifier=True, special="ctrl")
        key_alt = make_key(56, "Alt", x=100.0, y=887.0, w=80.0, h=84.0, is_modifier=True, special="alt")
        layout = SimpleNamespace(
            x=0.0, y=500.0, width=1240.0, height=580.0,
            rows=[[key_a, key_s], [key_shift], [key_ctrl, key_alt]],
        )
        # 8px gap between 'a' (right=172) and 's' (left=180) splits 50/50 at 176.
        self.assertIs(hit_test_key(layout, 174.0, 750.0), key_a)
        self.assertIs(hit_test_key(layout, 178.0, 750.0), key_s)
        # Gap between 'a' (bottom=794) and 'Shift' (top=795) snaps to character 'a', not Shift.
        self.assertIs(hit_test_key(layout, 120.0, 794.5), key_a)
        # Exact hit inside Shift still returns Shift.
        self.assertIs(hit_test_key(layout, 80.0, 820.0), key_shift)
        # Gap between Ctrl (right=92) and Alt (left=100) far from characters stays None.
        self.assertIsNone(hit_test_key(layout, 96.0, 930.0))
        # Outside keyboard bounds returns None.
        self.assertIsNone(hit_test_key(layout, 120.0, 490.0))


if __name__ == "__main__":
    unittest.main()
