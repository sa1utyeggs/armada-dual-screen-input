import unittest
from armada_dual_screen_input.i18n import configure, active_language

from armada_dual_screen_input.keyboard_languages import KeyboardLanguages, read_language
from armada_dual_screen_input.keyboard_language_view import hit, visible, HEIGHT


class FakeWorker:
    def __init__(self, runtime, deliver, dispatch):
        self.deliver, self.closed, self.requests = deliver, False, []

    def submit(self, request):
        self.requests.append(request)
        return not self.closed

    def close(self):
        self.closed = True


class FakeXkb:
    def __init__(self):
        self.closed = False

    def character(self, code, **kwargs):
        return "a"

    def close(self):
        self.closed = True


class KeyboardLanguageTests(unittest.TestCase):
    def setUp(self):
        previous = active_language()
        configure("zh_CN")
        self.addCleanup(configure, previous)
        self.changed, self.forwarded = [], []
        self.state = KeyboardLanguages("en_US", mode="game", runtime="/own/runtime",
                                       changed=lambda: self.changed.append(True),
                                       dispatch=lambda cb: cb(), forward_key=self.forwarded.append,
                                       worker_factory=FakeWorker, xkb_factory=FakeXkb)
        self.addCleanup(self.state.close)

    def ready(self):
        self.state.sync(True)
        self.state.set_language("zh_CN")
        self.state.worker.deliver({"status": "ready", "preedit": "", "candidates": [], "revision": 0})

    def test_english_and_hidden_chinese_never_start_a_native_worker(self):
        self.state.sync(True)
        self.assertIsNone(self.state.worker)
        self.assertFalse(self.state.key(30))
        self.state.sync(False)
        self.state.set_language("zh_CN")
        self.assertIsNone(self.state.worker)

    def test_chinese_initialization_is_async_and_never_falls_back_to_raw_pinyin(self):
        self.state.set_language("zh_CN")
        self.state.sync(True)
        self.assertEqual(self.state.worker.requests, [{"kind": "init"}])
        self.assertTrue(self.state.key(30))
        self.assertEqual(len(self.state.worker.requests), 1)

    def test_language_or_page_changes_terminate_old_worker_and_ignore_late_replies(self):
        self.ready()
        old = self.state.worker
        self.state.sync(False)
        old.deliver({"status": "ready", "preedit": "must-not-return", "candidates": ["旧"]})
        self.assertTrue(old.closed)
        self.assertFalse(self.state.ready)
        self.assertEqual(self.state.preedit, "")

    def test_keys_are_ordered_commands_and_shortcuts_stay_on_raw_route(self):
        self.ready()
        self.assertTrue(self.state.key(30))
        self.assertEqual(self.state.worker.requests[-1], {"kind": "key", "code": 30, "text": "a", "page": 0})
        self.assertFalse(self.state.key(30, shortcut=True))

    def test_candidate_tap_has_a_revision_and_paging_is_bounded(self):
        self.ready()
        self.state.worker.deliver({"status": "ready", "preedit": "ni", "candidates": [str(x) for x in range(8)], "revision": 7})
        self.state.turn_page(10)
        self.assertEqual(self.state.page, 1)
        self.state.choose(6)
        self.assertEqual(self.state.worker.requests[-1], {"kind": "choose", "index": 6, "revision": 7})
        self.state.turn_page(-10)
        self.assertEqual(self.state.page, 0)

    def test_failure_stops_native_backend_and_does_not_retry_from_stats_tick(self):
        self.ready()
        worker = self.state.worker
        worker.deliver({"status": "unavailable"})
        self.assertTrue(worker.closed)
        self.assertIsNone(self.state.worker)
        self.state.sync(True)
        self.assertIsNone(self.state.worker)
        self.assertIn("不可用", self.state.message)

    def test_desktop_does_not_bind_private_gamescope_protocol(self):
        self.state.mode = "desktop"
        self.state.set_language("zh_CN")
        self.state.sync(True)
        self.assertIsNone(self.state.worker)
        self.assertIn("Game Mode", self.state.message)

    def test_invalid_config_never_selects_an_arbitrary_library_or_module(self):
        for value in (None, {}, [], "xx", "/tmp/module", True):
            self.assertEqual(read_language({"keyboard_language": value}), "en_US")

    def test_language_bar_hit_areas_are_separate_from_keys(self):
        top = 500
        self.assertEqual(hit(1170, top + 25, top), ("cancel", None))
        self.assertEqual(hit(200, top + 75, top), ("candidate", 1))
        self.assertEqual(hit(1170, top + 75, top), ("page", 1))
        self.assertEqual(hit(100, top + HEIGHT, top), (None, None))

    def test_idle_language_does_not_take_any_trackpad_area(self):
        self.state.sync(True)
        self.assertFalse(visible(self.state))
        self.ready()
        self.assertFalse(visible(self.state))
        self.state.preedit = "ni"
        self.assertTrue(visible(self.state))
        self.state.reset()
        self.assertFalse(visible(self.state))

    def test_user_pinyin_dir_fallback_loads_local_lib_and_dictionary(self):
        import ctypes as c
        from pathlib import Path
        import tempfile
        from unittest.mock import MagicMock, patch
        from armada_dual_screen_input.pinyin_engine import PinyinEngine, PinyinUnavailable

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch("ctypes.util.find_library", return_value=None), \
                    patch("armada_dual_screen_input.pinyin_engine._SYSTEM_DATA_DIRS", ()):
                with self.assertRaises(PinyinUnavailable):
                    PinyinEngine(user_dirs=[root])
                (root / "libpinyin.so.15").write_bytes(b"")
                (root / "libkyotocabinet.so.16").write_bytes(b"")
                (root / "data").mkdir()
                (root / "data/table.conf").write_text("dummy\n")
                fake_lib = MagicMock()
                fake_lib.pinyin_init.return_value = 1
                fake_lib.pinyin_alloc_instance.return_value = 2
                with patch("ctypes.CDLL", side_effect=[MagicMock(), fake_lib]) as cdll:
                    engine = PinyinEngine(user_dirs=[root])
                self.assertEqual(cdll.call_args_list[0].args, (str(root / "libkyotocabinet.so.16"),))
                self.assertEqual(cdll.call_args_list[0].kwargs, {"mode": c.RTLD_GLOBAL})
                self.assertEqual(cdll.call_args_list[1].args, (str(root / "libpinyin.so.15"),))
                self.assertEqual(fake_lib.pinyin_init.call_args.args[0], bytes(root / "data"))
                engine.close()

    def test_pinyin_controller_and_settings_hit_button(self):
        from armada_dual_screen_input.input_settings import SettingsDraft, KEYBOARD_PINYIN_BUTTON_TOP
        from armada_dual_screen_input.pinyin_controller import PinyinController

        draft = SettingsDraft({})
        draft.section = "keyboard"
        self.assertEqual(draft.hit(900, KEYBOARD_PINYIN_BUTTON_TOP + 20), ("pinyin_install", None))
        self.assertEqual(draft.hit(200, KEYBOARD_PINYIN_BUTTON_TOP + 20), (None, None))

        installed = [False]
        changed = []
        controller = PinyinController(
            "/tmp",
            dispatch=lambda fn: fn(),
            changed=lambda: changed.append(True),
            probe=lambda: installed[0],
            installer=lambda _root: installed.__setitem__(0, True),
            background=lambda fn: fn(),
        )
        self.assertFalse(controller.installed)
        controller.install()
        self.assertTrue(controller.installed)
        self.assertEqual(controller.phase, "idle")
        self.assertGreaterEqual(len(changed), 2)
        controller.close()


if __name__ == "__main__":
    unittest.main()
