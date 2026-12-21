<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <img src="assets/icons/armada-dual-screen-input.svg" width="120" height="120" alt="Application icon with the Armada sail, keyboard, touchpad and touch contacts">
</p>

<h1 align="center">Armada Dual Screen Input</h1>

<p align="center">
  <strong>Turn your lower screen into a keyboard, touchpad and touchscreen.</strong><br>
  Virtual keyboard, touchpad and multi-touch for ArmadaOS handhelds.
</p>

<p align="center">
  <a href="https://github.com/sa1utyeggs/armada-dual-screen-input/releases/latest"><img src="https://img.shields.io/github/v/release/sa1utyeggs/armada-dual-screen-input?label=release&amp;color=1a9fff" alt="Latest stable release"></a>
  <a href="https://github.com/sa1utyeggs/armada-dual-screen-input/actions/workflows/checks.yml"><img src="https://github.com/sa1utyeggs/armada-dual-screen-input/actions/workflows/checks.yml/badge.svg" alt="Automated checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-52677e" alt="Project code license: MIT"></a>
</p>

<p align="center">
  <a href="https://github.com/sa1utyeggs/armada-dual-screen-input/raw/refs/heads/main/Install-Armada-Dual-Screen-Input.desktop"><strong>Download click installer</strong></a> ·
  <a href="https://github.com/sa1utyeggs/armada-dual-screen-input/releases/latest"><strong>Offline package</strong></a> ·
  <a href="docs/installation.md">Installation</a> ·
  <a href="docs/usage.md">Usage</a> ·
  <a href="docs/compatibility.md">Compatibility</a> ·
  <a href="https://github.com/sa1utyeggs/armada-dual-screen-input/issues">Report an issue</a>
</p>

A standalone Linux application for dual-screen ArmadaOS handhelds. Type, move the pointer and control touch input on the upper screen from the lower screen, without mirroring or continuously streaming the upper display.

> **Currently tested: AYN Thor · ArmadaOS · Steam Game Mode & Desktop Mode (English keyboard and touchpad).** Desktop Mode is enabled by default and can be toggled in General settings; Chinese IME and upper-screen touch modes remain Game Mode only. Other devices have not been tested. [System versions and validation scope](docs/compatibility.md)

The interface supports English / Simplified Chinese selection, defaulting to English when no preference exists; input language is independent. The demo below has bilingual captions; recorded app screens use Chinese. [Language settings and validation scope](docs/i18n.md). General settings also provide a [confirmed uninstall action](docs/installation.md#卸载) that keeps personal configuration.

<a id="界面预览"></a>

## Interface previews

**Keyboard and mouse**

![Recorded keyboard input and mouse operation](.github/assets/interface-keyboard-mouse-v10-lite.gif)

**Slay the Spire 2 and gesture demonstration**

![Recorded Slay the Spire 2 gameplay and a cartoon glove lifting and releasing an apple](.github/assets/interface-gameplay-gesture-v10-lite.gif)

The second preview combines recorded gameplay with an illustrated positioning-touch demonstration: the index finger moves the pointer, while the middle finger maintains contact until it curls into the palm to release the apple. Actual multi-touch reception depends on the lower-screen hardware, Steam's touch policy and the receiving application. [Multilingual keyboard](docs/multilingual-keyboard.md) · [Touch controls](docs/usage.md)

[Download the full demo (46 seconds, 720p MP4)](https://raw.githubusercontent.com/sa1utyeggs/armada-dual-screen-input/main/.github/assets/interface-demo.mp4).

<a id="能做什么"></a>

## Features

| Feature | What it does |
| --- | --- |
| Keyboard and touchpad | Steam-style dark controls for moving, clicking and typing on the lower screen; English US layout and Chinese full-pinyin candidates |
| Two-finger scrolling | One-finger movement, tap to click and two-finger scrolling; pointer speed and scrolling scale can be adjusted independently |
| Two touch modes | Choose Positioning (定位) or Direct touch (直接触屏) from a dropdown; upper-screen rings follow smoothly through an independent visual filter and can coexist with Steam's performance overlay; switching pages or closing the panel releases previous contacts |
| Input settings | Adjust sensitivity, inertia and key repeat; five Icon style tiles preview blue/orange rings (default), white/green rings, the glove, a pixel hand and a sci-fi reticle without name labels; tap the desired tile, save and return to the touch page; marker caps are 30 / 60 / 120 FPS / follow screen, and preferences survive upgrades |
| Steam keyboard integration | Temporarily suppresses Steam's keyboard on the keyboard/touchpad page; restores it when switching pages, collapsing or exiting, with timeout recovery after an unexpected exit |
| In-app updates | Manually check stable releases under Settings → General → Update (设置 → 通用 → 更新), then confirm a verified installation; retry failures or roll back to the previous version |
| Optional Thor touch-driver fix | Settings → Experimental checks compatibility and offers confirmed enable-until-reboot / stock restore, using a separately installed driver component and administrator authentication |

The existing one-line status row also shows signed **net battery power** from cached voltage × current: e.g. `Bat. 96% −5.0W` means discharge; `+` means charging. No extra polling is added. While plugged in, this is battery flow, not total device or charger power. See [telemetry limits](docs/usage.md#battery-power).

<a id="快速开始"></a>

## Quick start

**[Get the click installer (.desktop)](https://github.com/sa1utyeggs/armada-dual-screen-input/raw/refs/heads/main/Install-Armada-Dual-Screen-Input.desktop) in Armada Desktop Mode.**

1. Right-click the installer link (or press and hold on the touchscreen), choose **Save Link As** and save `Install-Armada-Dual-Screen-Input.desktop`. If the link opens as text, save it with that filename.
2. Open the file in **Dolphin**, confirm the system's run prompt and select **Install**. If Firefox added `.download`, remove only that extra suffix first. The window shows the latest stable version and downloads, verifies and installs it for your user.
3. Open **Virtual Keyboard & Mouse / 虚拟键鼠** from the desktop or application menu, then enter Steam Game Mode.

No terminal commands are needed. The window defaults to English; choose 简体中文 if preferred. Fresh installs do not open the app or enable autostart; upgrades keep personal settings and the existing autostart choice. [Full steps and troubleshooting](docs/installation.md#click-install)

For an existing installation, use **Settings → General → Update → Check for updates** (设置 → 通用 → 更新 → 检查更新). [Offline installation, source/development builds, rollback and removal](docs/installation.md) are covered in the guide. GitHub's generated **Source code** archives are not the installer bundle. Experimental kernel drivers are installed separately.

## Thor lower-screen touch fix (experimental)

**A driver-level fix helped with stuck touches and missed second-finger taps on the tested Thor.** On 2026-10-22, keeping the app and settings unchanged while switching back to the compatible lower-screen module restored normal operation, confirmed by the user. Changing pointer sensitivity cannot clear a physical touch contact retained by the stock driver.

v0.1.5 adds **Settings → Experimental** for read-only status, device checks, explicit enable and stock restore. The optional component is installed separately; the normal app bundle includes no kernel module and never enables one automatically. Actions require confirmation and administrator authentication, briefly restart this panel only, and last until reboot. **v0.1.8 removes system-version/fingerprint gates so users can attempt manual activation after upgrades; the kernel may still reject an incompatible module.** Device evidence remains limited to Thor / Armada 20261010 / Linux 7.2.6; new builds, long sessions and suspend/resume need validation. [Evidence](docs/thor-ft5452-contact-lifecycle.md) · [Optional setup and rollback](extras/thor-touch-driver/README.md#settings-controls)

<a id="文档导航"></a>

## Documentation

All first-party guides have English and Simplified Chinese editions. Each guide links to its translation. [Full documentation index](docs/README.md) · [中文文档](docs/zh-CN/README.md).

| Looking for | Document |
| --- | --- |
| Installation, dependencies, upgrades or removal | [Installation guide](docs/installation.md) |
| Gestures, Chinese input, settings and updates | [Usage guide](docs/usage.md) · [Multilingual keyboard](docs/multilingual-keyboard.md) |
| Device support and known limitations | [Compatibility](docs/compatibility.md) |
| Development, packaging and releases | [Development guide](docs/development.md) |
| Version changes and original test results | [Changelog](CHANGELOG.md) · [中文更新日志](CHANGELOG.zh-CN.md) · [History](docs/history.md) |
| Stuck physical touch contacts on the Thor lower screen | [Driver investigation and validation](docs/thor-ft5452-contact-lifecycle.md) · [Separate experiment and rollback](extras/thor-touch-driver/README.md) |

Isolated checks and real interaction acceptance are recorded separately for the touch modes. Direct multi-touch gestures, long sessions and suspend/resume still need further validation. Marker rendering was found to cause focus-query timeouts in the *Slay the Spire 2* card viewer; the GL fix passed a short user test. The earlier timeline issue and long-term stability still need observation. Ring/FPS coexistence, touch input and Steam menu round trips passed a short user test on this device and depend on passive decoration-window support in the current Thor Gamescope build. Stuck physical contacts in the Thor's stock FT5452 driver cannot be fixed by changing app sensitivity. [Full limitations and evidence](docs/compatibility.md)

v0.1.3 includes visual ring smoothing installed on the Thor, with the user reporting smoother motion. Eight actual-renderer trials support more even movement and document the additional CPU/GPU cost. [Methods, results and limits](docs/position-touch.md#真实窗口安装用户反馈与八轮资源对比). Color settings also passed temporary-configuration save/reload and real marker-window pixel checks; user acceptance of each palette control is still pending.

<a id="开发与致谢"></a>

## Development and credits

```bash
python3 -B tools/run_tests.py --with-node
python3 -B tools/build_release.py
```

Application code lives in `src/armada_dual_screen_input/`, checks in `tests/`, and installation/packaging tools in `tools/`. Linux GTK checks are skipped on Mac; CI runs the full checks on Linux. Pushing a tag that matches `VERSION` triggers CI to build, verify and publish an ARM64 offline bundle. [Release workflow](docs/development.md#发布)

This project adapts a pinned [Ratatoskr snapshot](vendor/ratatoskr/UPSTREAM) and uses a private gtk-layer-shell runtime. Project code is [MIT licensed](LICENSE); third-party components and the Armada mark retain their own provenance and rights. See [THIRD_PARTY.md](THIRD_PARTY.md). Steam-style controls are independently drawn.
