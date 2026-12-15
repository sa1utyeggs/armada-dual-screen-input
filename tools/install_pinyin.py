#!/usr/bin/env python3
"""Install user-local libpinyin and dictionary files without sudo or reboot."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


PACKAGES = ("libpinyin", "libpinyin-data", "kyotocabinet-libs")


def target_dir() -> Path:
    data_home = os.environ.get("XDG_DATA_HOME")
    base = Path(data_home) if data_home and Path(data_home).is_absolute() else Path.home() / ".local/share"
    return base / "thor-panel/libpinyin"


def install_from_rpms(rpm_dir: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ads-pinyin-ext-") as work:
        work_path = Path(work)
        for rpm in sorted(rpm_dir.glob("*.rpm")):
            p1 = subprocess.Popen(["rpm2cpio", str(rpm)], stdout=subprocess.PIPE)
            p2 = subprocess.Popen(["cpio", "-idm", "--quiet"], cwd=work_path, stdin=p1.stdout)
            p1.stdout.close()
            if p2.wait() != 0 or p1.wait() != 0:
                raise RuntimeError(f"Failed to extract {rpm.name}")
        lib64 = work_path / "usr/lib64"
        if not lib64.is_dir():
            lib64 = work_path / "usr/lib"
        data_src = lib64 / "libpinyin/data"
        if not (data_src / "table.conf").is_file():
            raise RuntimeError("Extracted RPMs do not contain libpinyin data/table.conf")
        for item in dest.iterdir():
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()
        for pattern in ("libpinyin.so*", "libkyotocabinet.so*"):
            for src in lib64.glob(pattern):
                dst = dest / src.name
                if src.is_symlink():
                    os.symlink(os.readlink(src), dst)
                elif src.is_file():
                    shutil.copy2(src, dst)
        shutil.copytree(data_src, dest / "data")
    return dest


def main() -> int:
    dest = target_dir()
    with tempfile.TemporaryDirectory(prefix="ads-pinyin-rpm-") as rpm_tmp:
        rpm_dir = Path(rpm_tmp)
        print(f"Downloading {', '.join(PACKAGES)}...")
        subprocess.run(["dnf", "download", "--destdir", str(rpm_dir), *PACKAGES], check=True)
        install_from_rpms(rpm_dir, dest)
    print(f"Installed user-local libpinyin to {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
