"""Unit tests for single-finger tap-and-drag state machine safety."""
import unittest

from armada_dual_screen_input.tap_drag import TapAndDrag


class TapAndDragTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.td = TapAndDrag(
            press_left=lambda: self.events.append("down"),
            release_left=lambda: self.events.append("up"),
        )

    def tap(self, tid, x, y, t0, t1, *, enabled=True):
        self.td.on_down(tid, x, y, t0, enabled=enabled)
        self.td.on_up(tid, t1, enabled=enabled)

    def test_double_tap_without_move_does_not_drag(self):
        self.tap(1, 500, 500, 1.00, 1.05)
        self.tap(2, 505, 505, 1.15, 1.20)
        self.assertEqual(self.events, [])
        self.assertFalse(self.td.dragging)

    def test_tap_then_hold_and_move_drags_and_releases_cleanly(self):
        self.tap(1, 500, 500, 1.00, 1.05)
        self.td.on_down(2, 505, 505, 1.15, enabled=True)
        # Small jitter below deadzone does not start drag.
        self.assertFalse(self.td.on_move(2, 510, 505, 1.16))
        self.assertEqual(self.events, [])
        # Moving past deadzone starts drag.
        self.assertTrue(self.td.on_move(2, 530, 505, 1.18))
        self.assertEqual(self.events, ["down"])
        self.assertTrue(self.td.dragging)
        # Lifting releases button exactly once.
        self.td.on_up(2, 1.40, enabled=True)
        self.assertEqual(self.events, ["down", "up"])
        self.assertFalse(self.td.dragging)

    def test_fast_second_finger_waits_past_first_tap_release_guard(self):
        self.tap(1, 500, 500, 1.00, 1.05)
        # Second finger lands 10 ms later and moves immediately (within 35 ms guard).
        self.td.on_down(2, 500, 500, 1.06, enabled=True)
        self.assertFalse(self.td.on_move(2, 530, 500, 1.07))
        self.assertEqual(self.events, [])
        # Next move after 35 ms guard starts drag cleanly.
        self.assertTrue(self.td.on_move(2, 540, 500, 1.09))
        self.assertEqual(self.events, ["down"])
        self.td.on_up(2, 1.20, enabled=True)
        self.assertEqual(self.events, ["down", "up"])

    def test_multitouch_aborts_pending_drag(self):
        self.tap(1, 500, 500, 1.00, 1.05)
        self.td.on_down(2, 505, 505, 1.15, enabled=True)
        self.td.on_down(3, 600, 505, 1.16, enabled=True)
        self.assertFalse(self.td.on_move(2, 550, 505, 1.20))
        self.assertEqual(self.events, [])

    def test_timeout_or_far_landing_does_not_arm_drag(self):
        self.tap(1, 500, 500, 1.00, 1.05)
        self.td.on_down(2, 500, 500, 1.50, enabled=True)
        self.assertFalse(self.td.on_move(2, 550, 500, 1.55))
        self.assertEqual(self.events, [])

        self.tap(3, 500, 500, 2.00, 2.05)
        self.td.on_down(4, 800, 500, 2.15, enabled=True)
        self.assertFalse(self.td.on_move(4, 850, 500, 2.20))
        self.assertEqual(self.events, [])

    def test_cancel_releases_held_button_once_and_is_idempotent(self):
        self.tap(1, 500, 500, 1.00, 1.05)
        self.td.on_down(2, 500, 500, 1.15, enabled=True)
        self.assertTrue(self.td.on_move(2, 530, 500, 1.18))
        self.td.cancel()
        self.td.cancel()
        self.assertEqual(self.events, ["down", "up"])
        self.assertFalse(self.td.dragging)

    def test_disabled_or_external_button_never_drags(self):
        self.tap(1, 500, 500, 1.00, 1.05, enabled=False)
        self.td.on_down(2, 500, 500, 1.15, enabled=False)
        self.assertFalse(self.td.on_move(2, 540, 500, 1.20))
        self.assertEqual(self.events, [])

        self.tap(3, 500, 500, 2.00, 2.05, enabled=True)
        self.td.on_down(4, 500, 500, 2.15, enabled=True, external_button_held=True)
        self.assertFalse(self.td.on_move(4, 540, 500, 2.20))
        self.assertEqual(self.events, [])


if __name__ == "__main__":
    unittest.main()
