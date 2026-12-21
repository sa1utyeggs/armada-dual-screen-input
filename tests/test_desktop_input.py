"""Unit tests for Desktop Mode upper-fenced pointer and exclusive evdev touch parser."""
import unittest

from armada_dual_screen_input.desktop_pointer import ABS_MAX, UpperFence
from armada_dual_screen_input.desktop_touch import (
    ABS_MT_POSITION_X,
    ABS_MT_POSITION_Y,
    ABS_MT_SLOT,
    ABS_MT_TRACKING_ID,
    EV_ABS,
    EV_SYN,
    MultiTouchParser,
    SYN_DROPPED,
    SYN_REPORT,
    raw_to_logical,
)


class UpperFenceTests(unittest.TestCase):
    def test_clamps_pointer_strictly_within_upper_screen(self):
        fence = UpperFence(1422.0, 800.0)
        ax, ay = fence.move_rel(-9999, -9999)
        self.assertEqual((ax, ay), (0, 0))
        self.assertEqual((fence.x, fence.y), (0.0, 0.0))

        ax, ay = fence.move_rel(9999, 9999)
        self.assertEqual((ax, ay), (ABS_MAX, ABS_MAX))
        self.assertEqual((fence.x, fence.y), (1421.0, 799.0))

    def test_workspace_fraction_fallback_keeps_pointer_above_lower_display(self):
        # Upper DSI-2 is 800px out of 1186px total vertical desktop height.
        upper_frac = 800.0 / 1186.0
        fence = UpperFence(1422.0, 800.0, x_range=(0.0, 1.0), y_range=(0.0, upper_frac))
        _, ay = fence.move_rel(0, 5000)
        self.assertLessEqual(ay, round(upper_frac * ABS_MAX))
        self.assertGreater(ay, round(0.65 * ABS_MAX))

        # Switching to direct DSI-2 output binding expands Y range to full 0..65535.
        fence.set_output_bounds(1422.0, 800.0, x_range=(0.0, 1.0), y_range=(0.0, 1.0))
        _, ay_bound = fence.abs_coords()
        self.assertEqual(ay_bound, ABS_MAX)


class MultiTouchParserTests(unittest.TestCase):
    def test_raw_to_logical_rotates_and_clamps(self):
        self.assertEqual(raw_to_logical(0, 0), (0.0, 1079.0))
        self.assertEqual(raw_to_logical(1079, 1239), (1239.0, 0.0))
        self.assertEqual(raw_to_logical(-50, 2000), (1239.0, 1079.0))

    def test_type_b_down_move_up_and_multitouch(self):
        parser = MultiTouchParser()
        # Finger 1 down on slot 0
        self.assertEqual(parser.feed(EV_ABS, ABS_MT_SLOT, 0, 1.0), [])
        self.assertEqual(parser.feed(EV_ABS, ABS_MT_TRACKING_ID, 42, 1.0), [])
        self.assertEqual(parser.feed(EV_ABS, ABS_MT_POSITION_X, 500, 1.0), [])
        self.assertEqual(parser.feed(EV_ABS, ABS_MT_POSITION_Y, 600, 1.0), [])
        evs = parser.feed(EV_SYN, SYN_REPORT, 0, 1.0)
        self.assertEqual(evs, [("down", 42, 600.0, 579.0, 1.0)])

        # Finger 1 moves + Finger 2 joins on slot 1
        parser.feed(EV_ABS, ABS_MT_POSITION_Y, 620, 1.1)
        parser.feed(EV_ABS, ABS_MT_SLOT, 1, 1.1)
        parser.feed(EV_ABS, ABS_MT_TRACKING_ID, 43, 1.1)
        parser.feed(EV_ABS, ABS_MT_POSITION_X, 100, 1.1)
        parser.feed(EV_ABS, ABS_MT_POSITION_Y, 200, 1.1)
        evs = parser.feed(EV_SYN, SYN_REPORT, 0, 1.1)
        self.assertEqual(evs, [
            ("move", 42, 620.0, 579.0, 1.1),
            ("down", 43, 200.0, 979.0, 1.1),
        ])

        # SYN_DROPPED lifts all active fingers cleanly
        lifted = parser.feed(EV_SYN, SYN_DROPPED, 0, 1.2)
        self.assertEqual({e[0] for e in lifted}, {"up"})
        self.assertEqual({e[1] for e in lifted}, {42, 43})


if __name__ == "__main__":
    unittest.main()
