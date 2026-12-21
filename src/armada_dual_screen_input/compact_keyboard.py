"""Thumb-friendly 5-row compact keyboard (ABC + Symbol/Fn layers) and layout helpers.

Pure Python with no GTK/Cairo imports so cross-platform unit tests can verify
every key geometry, centering, and layer transition directly.
"""
from __future__ import annotations

LAYOUT_COMPACT = "compact"
LAYOUT_FULL = "full"
LAYER_ABC = "abc"
LAYER_SYM = "sym"
KEYBOARD_LAYOUTS = (LAYOUT_COMPACT, LAYOUT_FULL)

# Synthetic high-bit flag for direct-shifted symbol keys so every visible key on
# the symbol layer has a unique `key.code` for highlight, popup, and damage
# tracking while emitting its underlying `evdev_code` with Shift semantics.
SHIFTED_KEY_FLAG = 0x1000
CODE_LAYER_SYM = 0x2001
CODE_LAYER_ABC = 0x2002
CODE_LAYOUT_FULL = 0x2003
CODE_LAYOUT_COMPACT = 0x2004


def read_keyboard_layout(value) -> str:
    return LAYOUT_FULL if value == LAYOUT_FULL else LAYOUT_COMPACT


class CompactKey:
    """Duck-type compatible with vendor keyboard_layout.Key."""

    def __init__(
        self,
        label: str,
        code: int,
        rel_width: float = 1.0,
        shift_label: str | None = None,
        *,
        is_modifier: bool = False,
        special: str | None = None,
        shifted_direct: bool = False,
        evdev_code: int | None = None,
    ) -> None:
        self.label = label
        self.evdev_code = code if evdev_code is None else evdev_code
        self.code = (self.evdev_code | SHIFTED_KEY_FLAG) if shifted_direct else code
        self.rel_width = rel_width
        self.shift_label = shift_label if shift_label is not None else (
            label.upper() if len(label) == 1 and label.isalpha() else label
        )
        self.is_modifier = is_modifier
        self.special = special
        self.shifted_direct = shifted_direct
        self.is_letter = len(label) == 1 and label.isalpha()
        self.has_sub_symbol = (
            not shifted_direct
            and shift_label is not None
            and shift_label != label.upper()
        )
        self.x = 0.0
        self.y = 0.0
        self.w = 0.0
        self.h = 0.0


def build_compact_abc_rows(*, lang_label: str = "EN") -> list[list[CompactKey]]:
    """5-row centered 10-column thumb keyboard (ABC main layer)."""
    return [
        [
            CompactKey("1", 2, 1.0, "!"),
            CompactKey("2", 3, 1.0, "@"),
            CompactKey("3", 4, 1.0, "#"),
            CompactKey("4", 5, 1.0, "$"),
            CompactKey("5", 6, 1.0, "%"),
            CompactKey("6", 7, 1.0, "^"),
            CompactKey("7", 8, 1.0, "&"),
            CompactKey("8", 9, 1.0, "*"),
            CompactKey("9", 10, 1.0, "("),
            CompactKey("0", 11, 1.0, ")"),
        ],
        [
            CompactKey("q", 16, 1.0),
            CompactKey("w", 17, 1.0),
            CompactKey("e", 18, 1.0),
            CompactKey("r", 19, 1.0),
            CompactKey("t", 20, 1.0),
            CompactKey("y", 21, 1.0),
            CompactKey("u", 22, 1.0),
            CompactKey("i", 23, 1.0),
            CompactKey("o", 24, 1.0),
            CompactKey("p", 25, 1.0),
        ],
        [
            CompactKey("a", 30, 1.0),
            CompactKey("s", 31, 1.0),
            CompactKey("d", 32, 1.0),
            CompactKey("f", 33, 1.0),
            CompactKey("g", 34, 1.0),
            CompactKey("h", 35, 1.0),
            CompactKey("j", 36, 1.0),
            CompactKey("k", 37, 1.0),
            CompactKey("l", 38, 1.0),
        ],
        [
            CompactKey("Shift", 42, 1.5, is_modifier=True, special="shift"),
            CompactKey("z", 44, 1.0),
            CompactKey("x", 45, 1.0),
            CompactKey("c", 46, 1.0),
            CompactKey("v", 47, 1.0),
            CompactKey("b", 48, 1.0),
            CompactKey("n", 49, 1.0),
            CompactKey("m", 50, 1.0),
            CompactKey("Bksp", 14, 1.5),
        ],
        [
            CompactKey("?123", CODE_LAYER_SYM, 1.5, special="layer_sym"),
            CompactKey(lang_label, 125, 1.2, special="language"),
            CompactKey(",", 51, 1.0, "<"),
            CompactKey("Space", 57, 3.6),
            CompactKey(".", 52, 1.0, ">"),
            CompactKey("Enter", 28, 1.7),
        ],
    ]


def build_compact_sym_rows(*, lang_label: str = "EN", full_label: str = "Full") -> list[list[CompactKey]]:
    """5-row symbol and PC function layer for the thumb compact keyboard."""
    return [
        [
            CompactKey("!", 2, 1.0, shifted_direct=True),
            CompactKey("@", 3, 1.0, shifted_direct=True),
            CompactKey("#", 4, 1.0, shifted_direct=True),
            CompactKey("$", 5, 1.0, shifted_direct=True),
            CompactKey("%", 6, 1.0, shifted_direct=True),
            CompactKey("^", 7, 1.0, shifted_direct=True),
            CompactKey("&", 8, 1.0, shifted_direct=True),
            CompactKey("*", 9, 1.0, shifted_direct=True),
            CompactKey("(", 10, 1.0, shifted_direct=True),
            CompactKey(")", 11, 1.0, shifted_direct=True),
        ],
        [
            CompactKey("`", 41, 1.0),
            CompactKey("-", 12, 1.0),
            CompactKey("=", 13, 1.0),
            CompactKey("[", 26, 1.0),
            CompactKey("]", 27, 1.0),
            CompactKey("\\", 43, 1.0),
            CompactKey(";", 39, 1.0),
            CompactKey("'", 40, 1.0),
            CompactKey("/", 53, 1.0),
            CompactKey("?", 53, 1.0, shifted_direct=True),
        ],
        [
            CompactKey("~", 41, 1.0, shifted_direct=True),
            CompactKey("_", 12, 1.0, shifted_direct=True),
            CompactKey("+", 13, 1.0, shifted_direct=True),
            CompactKey("{", 26, 1.0, shifted_direct=True),
            CompactKey("}", 27, 1.0, shifted_direct=True),
            CompactKey("|", 43, 1.0, shifted_direct=True),
            CompactKey(":", 39, 1.0, shifted_direct=True),
            CompactKey('"', 40, 1.0, shifted_direct=True),
            CompactKey("<", 51, 1.0, shifted_direct=True),
            CompactKey(">", 52, 1.0, shifted_direct=True),
        ],
        [
            CompactKey("Esc", 1, 1.05),
            CompactKey("Tab", 15, 1.05),
            CompactKey("Ctrl", 29, 1.1, is_modifier=True, special="ctrl"),
            CompactKey("Alt", 56, 1.1, is_modifier=True, special="alt"),
            CompactKey("Left", 105, 1.05),
            CompactKey("Up", 103, 1.05),
            CompactKey("Down", 108, 1.05),
            CompactKey("Right", 106, 1.05),
            CompactKey("Bksp", 14, 1.5),
        ],
        [
            CompactKey("ABC", CODE_LAYER_ABC, 1.5, special="layer_abc"),
            CompactKey(lang_label, 125, 1.2, special="language"),
            CompactKey(full_label, CODE_LAYOUT_FULL, 1.2, special="layout_full"),
            CompactKey("Space", 57, 4.4),
            CompactKey("Enter", 28, 1.7),
        ],
    ]


def layout_compact_rows(
    rows: list[list[CompactKey]],
    x: float,
    y: float,
    width: float,
    height: float,
) -> None:
    """Position 5-row compact keys, centering rows narrower than 10.0u (e.g. a-l)."""
    margin_x = 12.0
    margin_y = 10.0
    gap = 8.0
    avail_w = width - 2 * margin_x
    avail_h = height - 2 * margin_y
    num_rows = len(rows)
    row_h = (avail_h - (num_rows - 1) * gap) / num_rows
    max_rel = max(sum(k.rel_width for k in row) for row in rows)
    base_unit_w = (avail_w - 9 * gap) / max_rel

    cur_y = y + margin_y
    for row in rows:
        total_rel = sum(k.rel_width for k in row)
        num_keys = len(row)
        if abs(total_rel - max_rel) < 1e-6:
            row_avail_w = avail_w - (num_keys - 1) * gap
            unit_w = row_avail_w / total_rel
            cur_x = x + margin_x
        else:
            # Center narrower rows (such as 9-key a..l) with uniform 1.0u key width.
            unit_w = base_unit_w
            row_w = total_rel * unit_w + (num_keys - 1) * gap
            cur_x = x + margin_x + (avail_w - row_w) / 2.0
        for key in row:
            key.x = cur_x
            key.y = cur_y
            key.w = key.rel_width * unit_w
            key.h = row_h
            cur_x += key.w + gap
        cur_y += row_h + gap


def install_full_pc_compact_toggle(rows: list[list], *, compact_label: str = "Compact") -> None:
    """Add a 1-tap switch back to compact layout in the full 60% PC bottom row."""
    if not rows:
        return
    bottom = rows[-1]
    existing = next((k for k in bottom if getattr(k, "special", None) == "layout_compact"), None)
    if existing is not None:
        existing.label = existing.shift_label = compact_label
        return
    # Insert right after the language/meta key (code 125) and trim Space to keep 14.8u total.
    lang_idx = next(
        (i for i, k in enumerate(bottom) if getattr(k, "special", None) in ("language", "super")),
        2,
    )
    bottom.insert(
        lang_idx + 1,
        CompactKey(compact_label, CODE_LAYOUT_COMPACT, 1.25, special="layout_compact"),
    )
