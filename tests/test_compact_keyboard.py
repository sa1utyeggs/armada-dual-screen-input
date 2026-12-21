"""Unit tests for the 5-row thumb compact keyboard layout and symbol layer."""
from types import SimpleNamespace
import unittest

from armada_dual_screen_input.compact_keyboard import (
    LAYOUT_COMPACT,
    LAYOUT_FULL,
    build_compact_abc_rows,
    build_compact_sym_rows,
    install_full_pc_compact_toggle,
    layout_compact_rows,
    read_keyboard_layout,
)
from armada_dual_screen_input.input_settings import DEFAULTS, read_settings
from armada_dual_screen_input.keyboard_redraw import hit_test_key, is_popup_key


class CompactKeyboardTests(unittest.TestCase):
    def test_abc_layout_has_wide_centered_rows_and_unique_codes(self):
        rows = build_compact_abc_rows()
        layout_compact_rows(rows, 0.0, 500.0, 1240.0, 580.0)
        codes = [k.code for row in rows for k in row]
        self.assertEqual(len(codes), len(set(codes)))

        # q..p spans the full 10-key width (~114px per letter key).
        q_row = rows[1]
        self.assertEqual([k.label for k in q_row], list("qwertyuiop"))
        self.assertGreater(q_row[0].w, 110.0)
        q_center = (q_row[0].x + q_row[-1].x + q_row[-1].w) / 2.0
        self.assertAlmostEqual(q_center, 620.0, delta=1.0)

        # a..l (9 keys) is centered symmetrically with equal left/right margins.
        a_row = rows[2]
        self.assertEqual([k.label for k in a_row], list("asdfghjkl"))
        a_center = (a_row[0].x + a_row[-1].x + a_row[-1].w) / 2.0
        self.assertAlmostEqual(a_center, 620.0, delta=1.0)

        # z..m is centered between equal Shift and Bksp keys.
        z_row = rows[3]
        self.assertEqual(z_row[0].label, "Shift")
        self.assertEqual(z_row[-1].label, "Bksp")
        z_center = (z_row[1].x + z_row[-2].x + z_row[-2].w) / 2.0
        self.assertAlmostEqual(z_center, 620.0, delta=1.0)

    def test_sym_layout_has_unique_codes_and_direct_shifted_symbols(self):
        rows = build_compact_sym_rows()
        layout_compact_rows(rows, 0.0, 500.0, 1240.0, 580.0)
        codes = [k.code for row in rows for k in row]
        self.assertEqual(len(codes), len(set(codes)))

        # Every symbol in rows 0-2 is a printable popup key; row 3 has Esc/Tab/Ctrl/Alt/Arrows/Bksp.
        for row in rows[:3]:
            for key in row:
                self.assertTrue(is_popup_key(key), f"Expected popup key for {key.label}")
        by_label = {k.label: k for row in rows for k in row}
        self.assertTrue(by_label["!"].shifted_direct)
        self.assertEqual(by_label["!"].evdev_code, 2)
        self.assertFalse(by_label["`"].shifted_direct)
        self.assertTrue(by_label["~"].shifted_direct)
        self.assertEqual(by_label["`"].evdev_code, by_label["~"].evdev_code)
        self.assertNotEqual(by_label["`"].code, by_label["~"].code)
        self.assertEqual(by_label["ABC"].special, "layer_abc")
        self.assertEqual(by_label["Full"].special, "layout_full")

    def test_centered_a_row_side_margins_snap_to_a_and_l(self):
        rows = build_compact_abc_rows()
        layout_compact_rows(rows, 0.0, 500.0, 1240.0, 580.0)
        layout = SimpleNamespace(x=0.0, y=500.0, width=1240.0, height=580.0, rows=rows)
        a_key = rows[2][0]
        l_key = rows[2][-1]
        mid_y = a_key.y + a_key.h / 2.0
        # Tapping in the 0.5u margin to the left of 'a' or right of 'l' snaps cleanly.
        self.assertIs(hit_test_key(layout, 20.0, mid_y), a_key)
        self.assertIs(hit_test_key(layout, 1220.0, mid_y), l_key)

    def test_settings_default_and_full_pc_toggle_insertion(self):
        self.assertEqual(DEFAULTS["keyboard_layout"], LAYOUT_COMPACT)
        self.assertEqual(read_keyboard_layout("full"), LAYOUT_FULL)
        self.assertEqual(read_keyboard_layout("invalid"), LAYOUT_COMPACT)
        self.assertEqual(read_settings({"keyboard_layout": "full"})["keyboard_layout"], LAYOUT_FULL)

        bottom = [
            SimpleNamespace(label="Ctrl", code=29, special="ctrl"),
            SimpleNamespace(label="Alt", code=56, special="alt"),
            SimpleNamespace(label="中/EN", code=125, special="language"),
            SimpleNamespace(label="Space", code=57, special=None),
        ]
        install_full_pc_compact_toggle([bottom], compact_label="精简")
        self.assertEqual(bottom[3].special, "layout_compact")
        self.assertEqual(bottom[3].label, "精简")
        # Calling again updates label in place without duplicating.
        install_full_pc_compact_toggle([bottom], compact_label="Compact")
        self.assertEqual(len(bottom), 5)
        self.assertEqual(bottom[3].label, "Compact")


if __name__ == "__main__":
    unittest.main()
