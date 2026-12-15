"""Settings-only asynchronous user-local libpinyin installer."""
from pathlib import Path
import subprocess
import sys
import threading

from .i18n import LocalizedState, msg
from .pinyin_engine import is_available


def run_installer(root):
    result = subprocess.run(
        [sys.executable, "-B", str(Path(root) / "tools/install_pinyin.py")],
        capture_output=True, text=True, timeout=180,
    )
    if result.returncode:
        raise RuntimeError("Pinyin download failed")


class PinyinController(LocalizedState):
    def __init__(self, root, *, dispatch, changed, probe=is_available,
                 installer=run_installer, background=None):
        self.root = Path(root)
        self.dispatch = dispatch
        self.changed = changed
        self.probe = probe
        self.installer = installer
        self.background = background or (lambda fn: threading.Thread(target=fn, daemon=True).start())
        self.installed = False
        self.phase = "idle"
        self.message = msg("pinyin.missing")
        self._closed = False
        self.refresh()

    @property
    def busy(self):
        return self.phase == "downloading"

    def refresh(self):
        if self.busy or self._closed:
            return
        self.installed = bool(self.probe())
        self.phase = "idle"
        self.message = msg("pinyin.ready" if self.installed else "pinyin.missing")

    def install(self):
        if self.busy or self._closed:
            return
        self.phase = "downloading"
        self.message = msg("pinyin.downloading")

        def work():
            try:
                self.installer(self.root)
                installed = bool(self.probe())
                error = not installed
            except Exception:
                installed = bool(self.probe())
                error = True

            def deliver():
                if not self._closed:
                    self.installed = installed
                    self.phase = "error" if error else "idle"
                    self.message = msg(
                        "pinyin.failed" if error else
                        "pinyin.installed" if installed else "pinyin.missing"
                    )
                    self.changed()
                return False

            self.dispatch(deliver)

        self.background(work)
        self.changed()

    def close(self):
        self._closed = True
