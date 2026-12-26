#!/usr/bin/env python3
"""
UncannyScript Mono - 15 second motion graphics showcase.

Renders the 1080p / 30 fps film frame by frame with Pillow + NumPy. By default
it synthesises a soundtrack with NumPy + SciPy; pass --music PATH to use the
first 15 seconds of an external audio file instead. Muxes with FFmpeg.

Usage:
    python render_showcase.py --stills       # quick review stills
    python render_showcase.py --render       # full film + procedural audio
    python render_showcase.py --render --music track.mp3  # film + external music
    python render_showcase.py --poster       # README specimen sheet

Requires: Python 3.11+, pillow, numpy, scipy, ffmpeg on PATH.
Label fonts are loaded from the Windows font directory by default; override
with DSH_LABEL_FONT / DSH_DISPLAY_FONT if needed.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from scipy import signal

ROOT = Path(__file__).resolve().parents[1]
FONT_SCRIPT = ROOT / "fonts" / "UncannyScriptMono-Regular.ttf"
OUT_DIR = ROOT / "demo"
PREVIEW_DIR = ROOT / "motion" / "preview"
SPECIMEN_DIR = ROOT / "specimens"

W, H = 1920, 1080
FPS = 30
DURATION = 15.0
N_FRAMES = int(round(FPS * DURATION))

# Palette: near-black, bone white, one clinical acid-green.
BG = (5, 5, 5)
INK = (232, 229, 218)
INK_SOFT = (183, 180, 169)
DIM = (103, 102, 96)
FAINT = (38, 39, 35)
GRID = (13, 14, 12)
GREEN = (182, 255, 59)
GREEN_LOW = (72, 102, 27)

LABEL_FONT_CANDIDATES = [
    os.environ.get("DSH_LABEL_FONT", ""),
    r"C:\Windows\Fonts\CascadiaMono.ttf",
    r"C:\Windows\Fonts\consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/Library/Fonts/Menlo.ttc",
]
DISPLAY_FONT_CANDIDATES = [
    os.environ.get("DSH_DISPLAY_FONT", ""),
    r"C:\Windows\Fonts\bahnschrift.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _first_existing(candidates: list[str]) -> str:
    for p in candidates:
        if p and Path(p).exists():
            return p
    raise FileNotFoundError("No usable label/display font found")


LABEL_FONT = _first_existing(LABEL_FONT_CANDIDATES)
DISPLAY_FONT = _first_existing(DISPLAY_FONT_CANDIDATES)

_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(path: str | Path, size: int) -> ImageFont.FreeTypeFont:
    key = (str(path), size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(str(path), size)
    return _font_cache[key]


def f_script(size: int) -> ImageFont.FreeTypeFont:
    return font(FONT_SCRIPT, size)


def f_label(size: int) -> ImageFont.FreeTypeFont:
    return font(LABEL_FONT, size)


def f_display(size: int) -> ImageFont.FreeTypeFont:
    return font(DISPLAY_FONT, size)


# --------------------------------------------------------------------------- #
# Timing helpers
# --------------------------------------------------------------------------- #
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


def ramp(t: float, start: float, end: float) -> float:
    if end <= start:
        return 1.0 if t >= start else 0.0
    return clamp((t - start) / (end - start))


def ease_out_cubic(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_in_cubic(x: float) -> float:
    x = clamp(x)
    return x ** 3


def ease_in_out_cubic(x: float) -> float:
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out_expo(x: float) -> float:
    x = clamp(x)
    return 1.0 if x >= 1.0 else 1.0 - 2 ** (-10 * x)


def step_blink(t: float, period: float, duty: float = 0.5) -> float:
    return 1.0 if (t % period) < period * duty else 0.0


# --------------------------------------------------------------------------- #
# Drawing helpers
# --------------------------------------------------------------------------- #
def draw_tracked(
    d: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    tracking: float = 0.0,
    anchor: str = "ls",
) -> float:
    """Draw letter-spaced text on a baseline. anchor is l/c/r plus 's'."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + tracking * max(0, len(text) - 1)
    if anchor[0] == "c":
        x -= total / 2
    elif anchor[0] == "r":
        x -= total
    cx = x
    for ch, w in zip(text, widths):
        d.text((cx, y), ch, font=fnt, fill=fill, anchor="ls")
        cx += w + tracking
    return total


def text_width(d: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, tracking: float = 0.0) -> float:
    return sum(d.textlength(ch, font=fnt) for ch in text) + tracking * max(0, len(text) - 1)


def draw_label(
    d: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    size: int = 18,
    fill: tuple[int, int, int] = DIM,
    tracking: float = 2.2,
    anchor: str = "ls",
    bold: bool = False,
) -> float:
    del bold
    return draw_tracked(d, x, y, text, f_label(size), fill, tracking, anchor)


def hline(d: ImageDraw.ImageDraw, x0: int, y: int, x1: int, fill: tuple[int, int, int]) -> None:
    d.line([(x0, y), (x1, y)], fill=fill, width=1)


def vline(d: ImageDraw.ImageDraw, x: int, y0: int, y1: int, fill: tuple[int, int, int]) -> None:
    d.line([(x, y0), (x, y1)], fill=fill, width=1)


def corner_marks(d: ImageDraw.ImageDraw, x: int, y: int, size: int, fill: tuple[int, int, int]) -> None:
    """Thin L-shaped registration mark, anchored at (x, y)."""
    d.line([(x, y), (x + size, y)], fill=fill, width=1)
    d.line([(x, y), (x, y + size)], fill=fill, width=1)


def crop_text_layer(text: str, fnt: ImageFont.FreeTypeFont, fill: tuple[int, int, int], baseline: tuple[int, int], crop: tuple[int, int, int, int]) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.text(baseline, text, font=fnt, fill=fill + (255,), anchor="ls")
    return layer.crop(crop)


def paste_rgba(base: Image.Image, layer: Image.Image, xy: tuple[int, int]) -> None:
    base.paste(layer, xy, layer)


def find_char_x(start_x: float, text: str, ch: str, index: int | None, advance: float) -> float:
    """Return x of a glyph cell in a monospaced line. index overrides search."""
    idx = text.index(ch) if index is None else index
    return start_x + idx * advance


# --------------------------------------------------------------------------- #
# Base plate / HUD
# --------------------------------------------------------------------------- #
def new_frame() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # Faint measuring grid: present but almost below perception.
    for x in range(96, 1825, 144):
        vline(d, x, 0, H, GRID)
    for y in range(0, H, 144):
        hline(d, 0, y, W, GRID)
    return img, d


def scene_header(d: ImageDraw.ImageDraw, left: str, right: str, alpha: float = 1.0) -> None:
    if alpha <= 0:
        return
    c_left = tuple(int(BG[i] + (DIM[i] - BG[i]) * alpha) for i in range(3))
    c_line = tuple(int(BG[i] + (FAINT[i] - BG[i]) * alpha) for i in range(3))
    draw_label(d, 96, 82, left, 16, c_left, 2.6)
    draw_label(d, 1824, 82, right, 16, c_left, 2.6, anchor="rs")
    hline(d, 96, 110, 1824, c_line)
    corner_marks(d, 96, 110, 14, c_line)
    corner_marks(d, 1824, 110, -14, c_line)


def draw_global_hud(img: Image.Image, t: float, alpha: float = 1.0) -> None:
    d = ImageDraw.Draw(img)
    if alpha <= 0.02:
        return
    col = tuple(int(BG[i] + (DIM[i] - BG[i]) * alpha) for i in range(3))
    col2 = tuple(int(BG[i] + (FAINT[i] - BG[i]) * alpha) for i in range(3))
    # Bottom rail
    hline(d, 96, 1008, 1824, col2)
    draw_label(d, 96, 1038, "LINGUISTIC UNCANNY VALLEY FOUNDRY", 13, col, 2.0)
    draw_label(d, 960, 1038, "USV-001 / UNCANNYSCRIPT MONO / V1.000", 13, col, 2.0, anchor="cs")
    frames = int(round(t * FPS))
    tc = f"TC 00:00:{frames // FPS:02d}:{frames % FPS:02d}"
    draw_label(d, 1824, 1038, tc, 13, col, 2.0, anchor="rs")
    # Corner registration marks
    for (x, y) in ((48, 48), (1872, 48), (48, 1032), (1872, 1032)):
        corner_marks(d, x, y, 18, col2)


# --------------------------------------------------------------------------- #
# Scene 1 - cold open
# --------------------------------------------------------------------------- #
def scene_1(t: float) -> Image.Image:
    img, d = new_frame()
    # Giant, nearly invisible 'O': a compound eye floating in the dark.
    appear = ease_out_cubic(ramp(t, 0.12, 1.0))
    if appear > 0.01:
        pulse = 1.0 + 0.025 * math.sin(t * 4.2)
        size = int(860 * pulse)
        fill = (7 + int(17 * appear), 8 + int(18 * appear), 7 + int(14 * appear))
        d.text((1502, 878), "O", font=f_script(size), fill=fill, anchor="ms")
        # observation rings
        ring_col = (8 + int(10 * appear), 9 + int(11 * appear), 8 + int(8 * appear))
        for radius in (300, 346, 392):
            d.ellipse(
                [1502 - radius, 576 - radius, 1502 + radius, 576 + radius],
                outline=ring_col,
                width=1,
            )

    # Opening slate
    head_a = ramp(t, 0.05, 0.35)
    scene_header(d, "00 / COLD OPEN", "SIGNAL 001", head_a)

    # Kicker
    if t > 0.30:
        a = ramp(t, 0.30, 0.55)
        col = tuple(int(BG[k] + (DIM[k] - BG[k]) * a) for k in range(3))
        draw_label(d, 190, 452, "SUBJECT 001 / LEXICAL PATTERN", 18, col, 2.8)

    # Main phrase, revealed by a measured horizontal wipe.
    phrase = "DO NOT DECODE"
    size = 122
    adv = size * 0.6
    width = len(phrase) * adv
    rx = ramp(t, 0.38, 0.95)
    if rx > 0:
        y_base = 590
        fnt = f_script(size)
        reveal_w = max(1, int(width * ease_out_cubic(rx)))
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.text((190, y_base), phrase, font=fnt, fill=INK + (255,), anchor="ls")
        # Subtle horizontal slit: a dark band inside the glyphs at the wipe edge.
        crop = layer.crop((190, 440, 190 + reveal_w, 650))
        img.paste(crop, (190, 440), crop)
        if rx < 0.99:
            d = ImageDraw.Draw(img)
            vline(d, 190 + reveal_w, 455, 635, GREEN)

    # Caption enters only after the phrase has landed.
    cap_a = ease_out_cubic(ramp(t, 0.98, 1.3))
    if cap_a > 0.01:
        fill = tuple(int(BG[i] + (INK_SOFT[i] - BG[i]) * cap_a) for i in range(3))
        d = ImageDraw.Draw(img)
        draw_label(d, 192, 664, "VISUAL PATTERN RECOGNIZED.  SEMANTIC CHANNEL EMPTY.", 19, fill, 2.6)
        hline(d, 192, 688, 192 + int(560 * cap_a), tuple(int(BG[i] + (GREEN_LOW[i] - BG[i]) * cap_a) for i in range(3)))

    # A thin scanner crosses the scene just before the cut.
    scan = ramp(t, 1.45, 1.95)
    if 0 < scan < 1:
        d = ImageDraw.Draw(img)
        y = int(150 + 760 * ease_in_out_cubic(scan))
        for off, col in ((0, GREEN), (-2, (51, 75, 20)), (2, (51, 75, 20))):
            hline(d, 0, y + off, W, col)
        draw_label(d, 1844, y - 14, "SCANNING", 13, GREEN, 2.2, anchor="rs")
        # small tick noise behind it
        rng = random.Random(int(t * 1000) + 19)
        for _ in range(9):
            xx = rng.randrange(96, 1824)
            hline(d, xx, y + rng.randrange(-22, 22), xx + rng.randrange(4, 48), (80, 80, 72))

    # Opening tick marks / REC dot
    if t < 1.8:
        d = ImageDraw.Draw(img)
        if step_blink(t, 0.8, 0.56):
            d.rectangle([190, 337, 198, 345], fill=GREEN)
        draw_label(d, 212, 347, "REC", 13, GREEN, 2.6)

    draw_global_hud(img, t, ease_out_cubic(ramp(t, 0.08, 0.5)))
    return img


def alpha_a(a: float) -> float:
    return a


# --------------------------------------------------------------------------- #
# Scene 2 - title
# --------------------------------------------------------------------------- #
def scene_2(t: float) -> Image.Image:
    img, d = new_frame()
    scene_header(d, "01 / TYPEFACE", "SPECIMEN 001 / V1.000", ramp(t, 0.0, 0.2))

    size = 242
    adv = size * 0.6
    lines = [("UNCANNY", 493), ("SCRIPT", 727)]
    for i, (word, baseline) in enumerate(lines):
        start = 0.0 + i * 0.12
        rx = ease_out_cubic(ramp(t, start, start + 0.46))
        if rx <= 0:
            continue
        width = len(word) * adv
        x0 = (W - width) / 2
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.text((x0, baseline), word, font=f_script(size), fill=INK + (255,), anchor="ls")
        # reveal from both outer edges inward, like an archive shutter
        reveal_w = max(1, int(width * rx))
        y0, y1 = baseline - int(size * 0.82), baseline + int(size * 0.14)
        if rx < 0.999:
            left_w = reveal_w // 2
            right_w = reveal_w - left_w
            # Masks: left edge and right edge windows
            mask = Image.new("L", (W, H), 0)
            md = ImageDraw.Draw(mask)
            md.rectangle([int(x0), y0, int(x0) + left_w, y1], fill=255)
            if right_w > 0:
                md.rectangle([int(x0 + width - right_w), y0, int(x0 + width), y1], fill=255)
            layer.putalpha(mask)
            if left_w > 0:
                img.paste(layer, (0, 0), layer)
            # shutter edges
            d = ImageDraw.Draw(img)
            vline(d, int(x0 + left_w), y0, y1, GREEN)
            if right_w > 0:
                vline(d, int(x0 + width - right_w), y0, y1, GREEN)
        else:
            img.paste(layer, (0, 0), layer)

    # Confident, very quiet underline for the title block.
    rule_a = ease_out_cubic(ramp(t, 0.48, 0.9))
    if rule_a > 0:
        d = ImageDraw.Draw(img)
        hline(d, 610, 785, 610 + int(700 * rule_a), DIM)
        if rule_a > 0.5:
            d.rectangle([940, 783, 980, 787], fill=GREEN)

    # Thesis: 90 / 10
    thesis_a = ease_out_cubic(ramp(t, 0.62, 1.0))
    if thesis_a > 0.01:
        fill = tuple(int(BG[i] + (INK[i] - BG[i]) * thesis_a) for i in range(3))
        fill_dim = tuple(int(BG[i] + (DIM[i] - BG[i]) * thesis_a) for i in range(3))
        draw_label(d, 960, 842, "90% RATIONAL ORDER", 22, fill, 2.8, anchor="cs")
        draw_label(d, 960, 876, "10% ORGANIC ALIENATION", 22, GREEN if thesis_a > 0.4 else fill_dim, 2.8, anchor="cs")
        vline(d, 960, 800, 828, GREEN_LOW)

    # Spec line
    spec_a = ease_out_cubic(ramp(t, 0.88, 1.25))
    if spec_a > 0.01:
        fill = tuple(int(BG[i] + (INK_SOFT[i] - BG[i]) * spec_a) for i in range(3))
        draw_label(d, 960, 938, "A MONOSPACE ASCII TYPEFACE ENGINEERED FOR PREDICTIVE ERROR", 17, fill, 2.2, anchor="cs")

    # registration brackets around the title
    br_a = ramp(t, 0.35, 0.75)
    if br_a > 0:
        col = tuple(int(BG[i] + (FAINT[i] - BG[i]) * br_a) for i in range(3))
        corner_marks(ImageDraw.Draw(img), 290, 266, 30, col)
        d = ImageDraw.Draw(img)
        d.line([(1630, 266), (1600, 266)], fill=col, width=1)
        d.line([(1630, 266), (1630, 296)], fill=col, width=1)
        d.line([(290, 758), (290, 728)], fill=col, width=1)
        d.line([(290, 758), (320, 758)], fill=col, width=1)
        d.line([(1630, 758), (1630, 728)], fill=col, width=1)
        d.line([(1630, 758), (1600, 758)], fill=col, width=1)

    draw_global_hud(img, t + 2.0)
    return img


# --------------------------------------------------------------------------- #
# Scene 3 - glyph inventory
# --------------------------------------------------------------------------- #
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
SYMBOLS = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"


def scene_3(t: float) -> Image.Image:
    img, d = new_frame()
    scene_header(d, "02 / GLYPH INVENTORY", "ASCII 32-126 / 95", ramp(t, 0.0, 0.2))

    rows = [
        ("A-Z / 26", UPPER, 320, 252, 70),
        ("a-z / 26", LOWER, 320, 452, 70),
        ("0-9 + SYMBOLS / 42", DIGITS + SYMBOLS, 320, 652, 58),
    ]
    for i, (label, text, x, baseline, size) in enumerate(rows):
        # label
        la = ease_out_cubic(ramp(t, 0.08 + i * 0.14, 0.34 + i * 0.14))
        if la > 0:
            col = tuple(int(BG[k] + (DIM[k] - BG[k]) * la) for k in range(3))
            draw_label(d, 96, baseline - 4, label, 15, col, 2.2)
        # glyph row - wipe in from the left
        start = 0.15 + i * 0.23
        rx = ease_out_cubic(ramp(t, start, start + 0.45))
        if rx <= 0:
            continue
        adv = size * 0.6
        width = len(text) * adv
        reveal_w = max(1, int(width * rx))
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.text((x, baseline), text, font=f_script(size), fill=INK + (255,), anchor="ls")
        crop = layer.crop((x, baseline - int(size * 0.82), x + reveal_w, baseline + int(size * 0.16)))
        img.paste(crop, (x, baseline - int(size * 0.82)), crop)
        if rx < 0.999:
            vline(ImageDraw.Draw(img), x + reveal_w, baseline - int(size * 0.82), baseline + int(size * 0.16), GREEN)
            draw_label(ImageDraw.Draw(img), x + reveal_w + 12, baseline - 4, f"0{i + 1}", 13, GREEN, 2.0)

    # Bottom data strip - only after the inventory has been written.
    strip_a = ease_out_cubic(ramp(t, 0.90, 1.25))
    if strip_a > 0.01:
        d = ImageDraw.Draw(img)
        hline(d, 96, 800, 96 + int(1728 * strip_a), FAINT)
        stats = [
            ("95", "PRINTABLE ASCII", "94 VISIBLE + SPACE"),
            ("600", "ADVANCE UNITS", "UNIFORM MONOSPACE CELL"),
            ("1000", "UNITS PER EM", "CAP 740 / X-HEIGHT 600"),
        ]
        for i, (num, l1, l2) in enumerate(stats):
            x = 96 + i * 592
            a = clamp(strip_a * 1.25 - i * 0.1)
            if a <= 0:
                continue
            c_num = tuple(int(BG[k] + (INK[k] - BG[k]) * a) for k in range(3))
            c_l1 = tuple(int(BG[k] + (INK_SOFT[k] - BG[k]) * a) for k in range(3))
            c_l2 = tuple(int(BG[k] + ((128, 126, 118)[k] - BG[k]) * a) for k in range(3))
            d.text((x, 900), num, font=f_display(112), fill=c_num, anchor="ls")
            draw_label(d, x, 938, l1, 15, c_l1, 2.2)
            draw_label(d, x, 964, l2, 13, c_l2, 1.8)
            if i:
                vline(d, x - 34, 812, 966, FAINT)

    draw_global_hud(img, t + 4.8)
    return img


# --------------------------------------------------------------------------- #
# Scene 4 - anatomy
# --------------------------------------------------------------------------- #
def scene_4(t: float) -> Image.Image:
    img, d = new_frame()
    scene_header(d, "03 / ANATOMY OF A LETTER", "SUBJECT B / 760 PT", ramp(t, 0.0, 0.2))

    # Specimen field
    box = (194, 186, 846, 922)
    br = ease_out_cubic(ramp(t, 0.0, 0.35))
    if br > 0:
        col = tuple(int(BG[k] + (FAINT[k] - BG[k]) * br) for k in range(3))
        a, b, c, e = box
        for (x, y, dx, dy) in ((a, b, 1, 1), (c, b, -1, 1), (a, e, 1, -1), (c, e, -1, -1)):
            d.line([(x, y), (x + 26 * dx, y)], fill=col, width=1)
            d.line([(x, y), (x, y + 26 * dy)], fill=col, width=1)
        # centre cross and datum
        vline(d, 520, b, b + 28, col)
        vline(d, 520, e - 28, e, col)
        hline(d, a, 554, a + 28, col)
        hline(d, c - 28, 554, c, col)
        draw_label(d, 194, 158, "TABLE 01 / B", 14, DIM, 2.2)
        draw_label(d, 846, 158, "YMAX 730 / XMAX 600", 13, DIM, 2.0, anchor="rs")

    # The giant glyph, revealed with a dark shutter
    reveal = ease_out_cubic(ramp(t, 0.18, 0.75))
    if reveal > 0:
        size = 760
        x_c, baseline = 520, 862
        # gentle breathe, reset at cut
        scale_breath = 1.0 + 0.012 * math.sin(max(0.0, t - 0.7) * 1.8)
        size = int(size * scale_breath)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.text((x_c, baseline), "B", font=f_script(size), fill=INK + (255,), anchor="ms")
        # wipe from top to bottom
        y0, y1 = 120, 970
        y_cut = y0 + int((y1 - y0) * reveal)
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rectangle([0, y0, W, y_cut], fill=255)
        layer.putalpha(mask)
        img.paste(layer, (0, 0), layer)
        if reveal < 0.999:
            d = ImageDraw.Draw(img)
            hline(d, 170, y_cut, 870, GREEN)
            draw_label(d, 870, y_cut - 12, "LOADING SPECIMEN", 13, GREEN, 2.0, anchor="rs")
    d = ImageDraw.Draw(img)

    # Scanning green datum line, once the glyph is fully present.
    scan = ramp(t, 1.15, 1.72)
    if 0 < scan < 1:
        y = int(200 + 720 * ease_in_out_cubic(scan))
        for off, col in ((0, GREEN), (-2, (45, 67, 18)), (2, (45, 67, 18))):
            hline(d, 194, y + off, 846, col)
        draw_label(d, 856, y - 2, "SCAN", 13, GREEN, 2.2)

    # Feature column
    features = [
        ("01", "TOP-LOADED STROKE", "WEIGHT GATHERS ABOVE THE READING LINE."),
        ("02", "NESTED OCULI", "CONCENTRIC OVALS FIRE FACE-DETECTION BIAS."),
        ("03", "FILIFORM LIMBS", "HAIRLINE APPENDAGES READ AS CILIA."),
        ("04", "FAMILIAR CONTAMINATION", "STANDARD E AND 4 HIDE IN THE SET."),
    ]
    for i, (num, title, desc) in enumerate(features):
        start = 0.48 + i * 0.27
        a = ease_out_cubic(ramp(t, start, start + 0.34))
        if a <= 0.01:
            continue
        y = 250 + i * 170
        col_line = tuple(int(BG[k] + (FAINT[k] - BG[k]) * a) for k in range(3))
        col_num = tuple(int(BG[k] + (GREEN[k] - BG[k]) * a) for k in range(3))
        col_title = tuple(int(BG[k] + (INK[k] - BG[k]) * a) for k in range(3))
        col_desc = tuple(int(BG[k] + (DIM[k] - BG[k]) * a) for k in range(3))
        hline(d, 1010, y - 46, 1010 + int(770 * a), col_line)
        draw_label(d, 1010, y, num, 22, col_num, 2.6)
        draw_label(d, 1062, y, title, 27, col_title, 2.6)
        draw_label(d, 1062, y + 34, desc, 16, col_desc, 2.0)

    # Tiny specimen legend at the base of the field.
    leg_a = ease_out_cubic(ramp(t, 0.75, 1.1))
    if leg_a > 0.01:
        col = tuple(int(BG[k] + (DIM[k] - BG[k]) * leg_a) for k in range(3))
        draw_label(d, 194, 962, "PLATE 01 / CAP HEIGHT 740 / X-HEIGHT 600", 13, col, 2.0)

    draw_global_hud(img, t + 7.2)
    return img


# --------------------------------------------------------------------------- #
# Scene 5 - familiar contamination
# --------------------------------------------------------------------------- #
def scene_5(t: float) -> Image.Image:
    img, d = new_frame()
    scene_header(d, "04 / FAMILIAR CONTAMINATION", "DETECTED 02", ramp(t, 0.0, 0.2))

    # Paragraph in the typeface itself.
    lines = [
        "THE SYMBOLS ARE ORDERED.",
        "THE SYMBOLS ARE UNREADABLE.",
        "FIND THE 4. TRUST THE E.",
    ]
    size = 62
    advance = size * 0.6
    x_text = 140
    baselines = [326, 478, 630]
    for i, (line, baseline) in enumerate(zip(lines, baselines)):
        start = 0.06 + i * 0.17
        rx = ease_out_cubic(ramp(t, start, start + 0.38))
        if rx <= 0:
            continue
        width = len(line) * advance
        reveal_w = max(1, int(width * rx))
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.text((x_text, baseline), line, font=f_script(size), fill=INK + (255,), anchor="ls")
        top = baseline - int(size * 0.82)
        bot = baseline + int(size * 0.14)
        crop = layer.crop((x_text, top, x_text + reveal_w, bot))
        img.paste(crop, (x_text, top), crop)
        if rx < 0.999:
            vline(ImageDraw.Draw(img), x_text + reveal_w, top, bot, GREEN)

    # Detection marks: native E and 4 are normal Latin shapes.
    detect = ease_out_cubic(ramp(t, 0.80, 1.15))
    if detect > 0.02:
        d = ImageDraw.Draw(img)
        # highlight line 3, indices: "FIND THE 4. TRUST THE E."
        for ch, idx in (("4", 9), ("E", 22)):
            cx = x_text + idx * advance
            box = [int(cx - 8), 572, int(cx + advance + 8), 650]
            # transparent green fill
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            od.rectangle(box, fill=(GREEN[0], GREEN[1], GREEN[2], 26))
            img.paste(overlay, (0, 0), overlay)
            d = ImageDraw.Draw(img)
            # corner bracket stroke
            a, b, c, e = box
            ln = 20
            for (x, y, dx, dy) in ((a, b, 1, 1), (c, b, -1, 1), (a, e, 1, -1), (c, e, -1, -1)):
                d.line([(x, y), (x + ln * dx, y)], fill=GREEN, width=2)
                d.line([(x, y), (x, y + ln * dy)], fill=GREEN, width=2)
            # re-draw the glyph in green, clipped to the box
            glyph_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gl = ImageDraw.Draw(glyph_layer)
            gl.text((x_text, baselines[2]), lines[2], font=f_script(size), fill=GREEN + (255,), anchor="ls")
            gcrop = glyph_layer.crop((int(cx) - 2, 566, int(cx + advance) + 2, 656))
            img.paste(gcrop, (int(cx) - 2, 566), gcrop)
            d = ImageDraw.Draw(img)
            draw_label(d, int(cx + advance / 2), 682, "FAMILIAR" if ch == "4" else "FAMILIAR", 12, GREEN, 2.0, anchor="cs")

    # Scanline across paragraph before the detection overlay lands.
    scan = ramp(t, 0.15, 0.72)
    if 0 < scan < 1:
        d = ImageDraw.Draw(img)
        y = int(255 + 430 * ease_in_out_cubic(scan))
        hline(d, 140, y, 1180, (32, 47, 14))
        hline(d, 140, y, 500 + int(680 * scan), GREEN)
        draw_label(d, 1190, y - 2, "OCR", 13, GREEN, 2.2)

    # Right-hand detection panel
    panel_a = ease_out_cubic(ramp(t, 0.56, 0.94))
    if panel_a > 0.01:
        col = tuple(int(BG[k] + (FAINT[k] - BG[k]) * panel_a) for k in range(3))
        hline(ImageDraw.Draw(img), 1400, 250, 1824, col)
        draw_label(ImageDraw.Draw(img), 1400, 230, "FAMILIAR GLYPHS / 02 OF 95", 15, DIM, 2.2)
        boxes = [(1400, 282, 1598, 492), (1626, 282, 1824, 492)]
        for i, (ch, box) in enumerate(zip(["E", "4"], boxes)):
            a = ease_out_cubic(ramp(t, 0.62 + i * 0.1, 0.96 + i * 0.1))
            if a <= 0.01:
                continue
            x0, y0, x1, y1 = box
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            od.rectangle(box, fill=(GREEN[0], GREEN[1], GREEN[2], 16))
            img.paste(overlay, (0, 0), overlay)
            d = ImageDraw.Draw(img)
            col_line = tuple(int(BG[k] + (GREEN_LOW[k] - BG[k]) * a) for k in range(3))
            d.rectangle([x0, y0, x1, y1], outline=col_line, width=1)
            # actual glyph, toned green
            gcol = tuple(int(BG[k] + (GREEN[k] - BG[k]) * a) for k in range(3))
            d.text(((x0 + x1) / 2, y1 - 26), ch, font=f_script(150), fill=gcol, anchor="ms")
            label = "E / LATIN CAPITAL" if ch == "E" else "4 / DIGIT FOUR"
            draw_label(d, x0, y1 + 34, label, 13, tuple(int(BG[k] + (DIM[k] - BG[k]) * a) for k in range(3)), 2.0)

        note_a = ease_out_cubic(ramp(t, 1.0, 1.35))
        if note_a > 0.01:
            note = tuple(int(BG[k] + (INK_SOFT[k] - BG[k]) * note_a) for k in range(3))
            draw_label(ImageDraw.Draw(img), 1400, 618, "ONE STANDARD GLYPH", 21, note, 2.6)
            draw_label(ImageDraw.Draw(img), 1400, 652, "EVERY FEW LINES.", 21, note, 2.6)
            hline(ImageDraw.Draw(img), 1400, 680, 1400 + int(424 * note_a), GREEN_LOW)

        count_a = ease_out_cubic(ramp(t, 1.1, 1.45))
        if count_a > 0.01:
            d = ImageDraw.Draw(img)
            fill = tuple(int(BG[k] + (DIM[k] - BG[k]) * count_a) for k in range(3))
            draw_label(d, 140, 760, "02 FAMILIAR GLYPHS / 93 RESISTANT", 14, fill, 2.2)
            draw_label(d, 140, 786, "THE SET IS DESIGNED TO CONTAMINATE ITS OWN PATTERN.", 13, fill, 1.8)

    draw_global_hud(img, t + 9.9)
    return img


# --------------------------------------------------------------------------- #
# Scene 6 - end card
# --------------------------------------------------------------------------- #
def scene_6(t: float) -> Image.Image:
    img, d = new_frame()
    scene_header(d, "05 / SIGN-OFF", "SPECIMEN COMPLETE", ramp(t, 0.0, 0.2))

    # faint concentric target directly behind the wordmark
    ring_a = ease_out_cubic(ramp(t, 0.0, 0.5))
    if ring_a > 0:
        col = tuple(int(BG[k] + (FAINT[k] - BG[k]) * ring_a) for k in range(3))
        for r in (270, 340, 416):
            d.ellipse([960 - r, 506 - r, 960 + r, 506 + r], outline=col, width=1)
        # tiny registration ticks around the outer ring
        for ang in range(0, 360, 30):
            rad = math.radians(ang)
            x0, y0 = 960 + math.cos(rad) * 432, 506 + math.sin(rad) * 432
            x1, y1 = 960 + math.cos(rad) * 446, 506 + math.sin(rad) * 446
            d.line([(x0, y0), (x1, y1)], fill=col, width=1)

    # overline
    over_a = ease_out_cubic(ramp(t, 0.05, 0.4))
    if over_a > 0.01:
        col = tuple(int(BG[k] + (DIM[k] - BG[k]) * over_a) for k in range(3))
        draw_label(d, 960, 300, "LINGUISTIC UNCANNY VALLEY FOUNDRY / TYPEFACE 001", 15, col, 2.6, anchor="cs")

    # wordmark
    word = "UNCANNYSCRIPT"
    size = 128
    advance = size * 0.6
    width = len(word) * advance
    rx = ease_out_cubic(ramp(t, 0.08, 0.55))
    if rx > 0:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.text((960, 535), word, font=f_script(size), fill=INK + (255,), anchor="ms")
        # reveal from the centre outwards
        y0, y1 = 420, 560
        w = max(1, int(width * rx))
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        md.rectangle([960 - w // 2, y0, 960 + w // 2, y1], fill=255)
        layer.putalpha(mask)
        img.paste(layer, (0, 0), layer)
        if rx < 0.999:
            d = ImageDraw.Draw(img)
            vline(d, 960 - w // 2, y0, y1, GREEN)
            vline(d, 960 + w // 2, y0, y1, GREEN)

    mono_a = ease_out_cubic(ramp(t, 0.45, 0.78))
    if mono_a > 0.01:
        d = ImageDraw.Draw(img)
        draw_label(d, 960, 604, "MONO", 28, GREEN, 14.0, anchor="cs")
        hline(d, 960 - 180, 580, 960 - 110, DIM)
        hline(d, 960 + 110, 580, 960 + 180, DIM)

    # tagline
    tag_a = ease_out_cubic(ramp(t, 0.66, 1.04))
    if tag_a > 0.01:
        d = ImageDraw.Draw(img)
        col = tuple(int(BG[k] + (INK[k] - BG[k]) * tag_a) for k in range(3))
        draw_label(d, 960, 714, "IT LOOKS LIKE LANGUAGE. THAT IS THE PROBLEM.", 26, col, 2.8, anchor="cs")

    # specification row
    spec_a = ease_out_cubic(ramp(t, 0.85, 1.2))
    if spec_a > 0.01:
        d = ImageDraw.Draw(img)
        col = tuple(int(BG[k] + (DIM[k] - BG[k]) * spec_a) for k in range(3))
        draw_label(d, 960, 792, "95 GLYPHS / 600-U ADVANCE / 1000 UPM / TRUETYPE", 15, col, 2.2, anchor="cs")

    # repository line
    url = "github.com/silentwinter127-cv2/uncannyvalley-ttf"
    url_a = ease_out_cubic(ramp(t, 0.98, 1.32))
    if url_a > 0.01:
        d = ImageDraw.Draw(img)
        total = text_width(d, url, f_label(19), 1.5)
        x0 = 960 - total / 2
        col = tuple(int(BG[k] + (INK_SOFT[k] - BG[k]) * url_a) for k in range(3))
        draw_tracked(d, 960, 874, url, f_label(19), col, 1.5, anchor="cs")
        d.rectangle([x0 - 26, 858, x0 - 16, 868], fill=tuple(int(BG[k] + (GREEN[k] - BG[k]) * url_a) for k in range(3)))

    # final pulse and cut to dark
    fade = 1.0 - ease_in_cubic(ramp(t, 2.24, 2.62))
    if fade < 0.999:
        # fade the entire card toward black (HUD is drawn at true time)
        img = Image.eval(img, lambda v: int(v * fade))
    draw_global_hud(img, t + 12.3, alpha=fade * ramp(t, 0.0, 0.2))
    return img


# --------------------------------------------------------------------------- #
# Cut / glitch envelopes
# --------------------------------------------------------------------------- #
CUTS = [2.0, 4.8, 7.2, 9.9, 12.3]


def cut_intensity(t: float) -> float:
    best = 0.0
    for cut in CUTS:
        d = abs(t - cut)
        if d < 0.095:
            best = max(best, 1.0 - d / 0.095)
    return best


def glitch_rgb(arr: np.ndarray, t: float) -> np.ndarray:
    intensity = cut_intensity(t)
    if intensity <= 0:
        return arr
    rng = np.random.default_rng(int(t * 1000) + 7)
    out = arr.copy()
    # horizontal tearing bands
    n_bands = 2 + int(intensity * 7)
    for _ in range(n_bands):
        y0 = rng.integers(0, H - 8)
        bh = int(rng.integers(2, 28 + int(intensity * 70)))
        y1 = min(H, y0 + bh)
        shift = int(rng.normal(0, 24 * intensity))
        if shift:
            out[y0:y1] = np.roll(out[y0:y1], shift, axis=1)
        if rng.random() < 0.35:
            out[y0:y1, :, 0] = np.roll(out[y0:y1, :, 0], int(rng.integers(-12, 13)), axis=1)
    # RGB channel slip on a few bands
    for _ in range(2):
        y = int(rng.integers(0, H - 60))
        bh = int(rng.integers(20, 140))
        dx = int(rng.integers(-int(4 + 16 * intensity), int(4 + 16 * intensity)))
        if dx:
            out[y:y + bh, :, 0] = np.roll(out[y:y + bh, :, 0], dx, axis=1)
            out[y:y + bh, :, 2] = np.roll(out[y:y + bh, :, 2], -dx, axis=1)
    # a couple of dark scan bars
    for _ in range(1 + int(intensity * 2)):
        y = int(rng.integers(0, H - 4))
        out[y:y + int(rng.integers(1, 3))] = (out[y:y + 1] * 0.25).astype(np.uint8)
    return out


# --------------------------------------------------------------------------- #
# Post process
# --------------------------------------------------------------------------- #
_VIGNETTE: np.ndarray | None = None
_SCANLINE: np.ndarray | None = None
_GRAIN_BANK: list[np.ndarray] = []


def _init_luts() -> None:
    global _VIGNETTE, _SCANLINE
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W / 2) / (W / 2)
    ny = (yy - H / 2) / (H / 2)
    r = np.sqrt(nx * nx * 0.85 + ny * ny)
    vig = np.clip(1.0 - 0.48 * np.clip(r - 0.28, 0, None) ** 1.35, 0.2, 1.0)
    _VIGNETTE = vig.astype(np.float32)
    # feather a very gentle 3-pixel scanline pattern
    sl = np.ones((H, 1), dtype=np.float32)
    sl[::3] = 0.945
    _SCANLINE = sl
    rng = np.random.default_rng(20261226)
    for _ in range(12):
        g = rng.normal(0.0, 1.0, (H // 2, W // 2)).astype(np.float32)
        g = np.repeat(np.repeat(g, 2, axis=0), 2, axis=1)
        g = g[:H, :W]
        _GRAIN_BANK.append(np.ascontiguousarray(g))


def post_process(img: Image.Image, t: float) -> Image.Image:
    # bloom: downscale, blur, screen
    small = img.resize((W // 4, H // 4), Image.Resampling.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(6.5))
    glow = small.resize((W, H), Image.Resampling.BICUBIC)
    glow = glow.point(lambda v: int(v * 0.42))
    img = ImageChops.screen(img, glow)

    arr = np.asarray(img, dtype=np.float32).copy()
    # light flicker, never bright enough to betray the black
    cycle = math.sin(t * 13.1) * 0.006 + math.sin(t * 7.3 + 1.4) * 0.004
    flick = 1.0 + cycle + cut_intensity(t) * 0.035 * math.sin(t * 211.0)
    # very slight exposure ramp upward between cuts
    arr *= flick
    # vignette + scanline
    arr *= _VIGNETTE[..., None]
    arr *= _SCANLINE[:, :, None]
    # grain
    g = _GRAIN_BANK[int(t * FPS) % len(_GRAIN_BANK)]
    arr += g[..., None] * 3.2
    # RGB glitch at cuts
    arr8 = np.clip(arr, 0, 255).astype(np.uint8)
    arr8 = glitch_rgb(arr8, t)
    return Image.fromarray(arr8, "RGB")


# --------------------------------------------------------------------------- #
# Main timeline
# --------------------------------------------------------------------------- #
def render_scene(t: float) -> Image.Image:
    if t < 2.0:
        return scene_1(t)
    if t < 4.8:
        return scene_2(t - 2.0)
    if t < 7.2:
        return scene_3(t - 4.8)
    if t < 9.9:
        return scene_4(t - 7.2)
    if t < 12.3:
        return scene_5(t - 9.9)
    return scene_6(t - 12.3)


def render_frame(t: float) -> Image.Image:
    img = render_scene(min(t, DURATION - 1e-6))
    img = post_process(img, t)
    # hard fade from/to black at the absolute head and tail
    head = ease_out_cubic(ramp(t, 0.0, 0.12))
    tail = 1.0 - ramp(t, 14.80, 14.95)
    fade = head * tail
    if fade < 0.999:
        img = Image.eval(img, lambda v: int(v * fade))
    return img


# --------------------------------------------------------------------------- #
# Audio
# --------------------------------------------------------------------------- #
SR = 48000
AUDIO_LEN = int(SR * DURATION)


def _env_ad(t: np.ndarray, attack: float, decay: float) -> np.ndarray:
    return (1 - np.exp(-t / max(attack, 1e-5))) * np.exp(-t / decay)


def add_stereo(bus: np.ndarray, sig: np.ndarray, start: float, gain: float = 1.0, pan: float = 0.0) -> None:
    """Add a mono signal to an (N, 2) bus at start seconds, equal-power pan."""
    i0 = int(round(start * SR))
    if i0 >= len(bus):
        return
    if i0 < 0:
        sig = sig[-i0:]
        i0 = 0
    n = min(len(sig), len(bus) - i0)
    if n <= 0:
        return
    p = clamp(pan, -1.0, 1.0)
    ang = (p + 1) * math.pi / 4
    bus[i0:i0 + n, 0] += sig[:n] * gain * math.cos(ang)
    bus[i0:i0 + n, 1] += sig[:n] * gain * math.sin(ang)


def make_tick(freq: float = 2100.0, dur: float = 0.045, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * dur)) / SR
    n = rng.normal(0, 1, len(t))
    sos = signal.butter(2, [freq * 0.72, min(freq * 1.45, SR / 2 - 100)], "bandpass", fs=SR, output="sos")
    n = signal.sosfilt(sos, n)
    return (n * np.exp(-t / 0.011) + 0.4 * np.sin(2 * math.pi * freq * t) * np.exp(-t / 0.008)).astype(np.float32)


def make_boom(dur: float = 2.2, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * dur)) / SR
    f = 34.0 + 42.0 * np.exp(-t / 0.18)
    phase = 2 * math.pi * np.cumsum(f) / SR
    sub = np.sin(phase) * np.exp(-t / 0.7)
    n = rng.normal(0, 1, len(t))
    sos = signal.butter(2, 90, "lowpass", fs=SR, output="sos")
    low = signal.sosfilt(sos, n) * np.exp(-t / 0.28) * 3.2
    click = rng.normal(0, 1, len(t)) * np.exp(-t / 0.006) * 0.35
    out = (sub + low + click) * (1 - np.exp(-t / 0.004))
    return out.astype(np.float32)


def make_riser(dur: float = 1.0, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * dur)) / SR
    n = rng.normal(0, 1, len(t))
    sos = signal.butter(2, [220, 1800], "bandpass", fs=SR, output="sos")
    n = signal.sosfilt(sos, n)
    env = (t / dur) ** 2.6
    tone = 0.25 * np.sin(2 * math.pi * (180 * t + 0.5 * 420 * t * t / dur))
    return ((n * 0.7 + tone) * env).astype(np.float32)


def make_ping(freq: float = 880.0, dur: float = 1.2, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * dur)) / SR
    sig = (
        0.55 * np.sin(2 * math.pi * freq * t)
        + 0.16 * np.sin(2 * math.pi * freq * 2.01 * t)
        + 0.06 * np.sin(2 * math.pi * freq * 3.03 * t)
    ) * np.exp(-t / 0.24)
    n = rng.normal(0, 1, len(t)) * np.exp(-t / 0.0015) * 0.22
    return (sig + n).astype(np.float32)


def make_glitch(dur: float = 0.22, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    out = np.zeros(n, dtype=np.float32)
    pos = 0
    while pos < n:
        seg = int(rng.integers(int(0.003 * SR), int(0.028 * SR)))
        seg = min(seg, n - pos)
        mode = rng.integers(0, 4)
        tt = np.arange(seg) / SR
        if mode == 0:
            chunk = rng.normal(0, 1, seg) * 0.6
        elif mode == 1:
            f = rng.uniform(900, 4200)
            chunk = np.sign(np.sin(2 * math.pi * f * tt)) * 0.25
        elif mode == 2:
            chunk = np.zeros(seg)
        else:
            chunk = rng.normal(0, 0.5, seg) * (np.arange(seg) % 7 < 3)
        env = np.minimum(1.0, np.arange(seg) / max(1, int(0.001 * SR)))
        out[pos:pos + seg] = chunk * env * rng.uniform(0.25, 0.8)
        pos += seg
    sos = signal.butter(2, [650, 7000], "bandpass", fs=SR, output="sos")
    out = signal.sosfilt(sos, out)
    return out.astype(np.float32)


def make_audio() -> np.ndarray:
    t = np.arange(AUDIO_LEN) / SR
    L = np.zeros(AUDIO_LEN, dtype=np.float64)
    R = np.zeros(AUDIO_LEN, dtype=np.float64)

    # ---- drone bed -------------------------------------------------------
    # two slightly detuned low drones, one per channel, plus sub layer
    def d_env(x: np.ndarray) -> np.ndarray:
        fade_in = np.clip(x / 1.6, 0, 1) ** 1.5
        fade_out = np.clip((DURATION - 0.2 - x) / 1.4, 0, 1) ** 1.2
        return fade_in * fade_out

    am = 0.72 + 0.28 * np.sin(2 * math.pi * 0.085 * t + 0.3)
    sub = 0.22 * np.sin(2 * math.pi * 36.71 * t + 0.1 * np.sin(2 * math.pi * 0.05 * t))
    l_drone = (
        sub
        + 0.13 * np.sin(2 * math.pi * 55.0 * t + 0.4)
        + 0.07 * np.sin(2 * math.pi * 73.42 * t + 1.1)
        + 0.035 * np.sin(2 * math.pi * 110.0 * t + 0.2)
    ) * am * d_env(t)
    r_drone = (
        sub
        + 0.13 * np.sin(2 * math.pi * 55.23 * t + 0.8)
        + 0.07 * np.sin(2 * math.pi * 73.1 * t + 0.4)
        + 0.035 * np.sin(2 * math.pi * 110.3 * t + 1.7)
    ) * (0.72 + 0.28 * np.sin(2 * math.pi * 0.085 * t + 0.6)) * d_env(t)
    L += l_drone * 0.42
    R += r_drone * 0.42

    # low rumble / filtered noise
    rng = np.random.default_rng(42)
    n = rng.normal(0, 1, AUDIO_LEN)
    sos = signal.butter(2, 160, "lowpass", fs=SR, output="sos")
    rum = signal.sosfilt(sos, n) * (0.55 + 0.45 * np.sin(2 * math.pi * 0.06 * t)) * d_env(t)
    L += rum * 0.16
    R += np.roll(rum, 512) * 0.16

    # high, dry tape hiss
    n2 = rng.normal(0, 1, AUDIO_LEN)
    sos = signal.butter(2, [3800, 11000], "bandpass", fs=SR, output="sos")
    hiss = signal.sosfilt(sos, n2)
    hiss *= (0.5 + 0.5 * np.sin(2 * math.pi * 0.11 * t + 1.2)) * d_env(t)
    L += hiss * 0.012
    R += np.roll(hiss, 333) * 0.012

    # ---- pressure whine (scene 4 / 5) -----------------------------------
    wt = np.clip((t - 7.2) / 3.0, 0, 1) * np.clip((12.6 - t) / 1.2, 0, 1)
    whine = 0.006 * np.sin(2 * math.pi * 1860 * t + 8 * np.sin(2 * math.pi * 0.33 * t)) * wt
    L += whine
    R += np.roll(whine, 37)

    bus = np.zeros((AUDIO_LEN, 2), dtype=np.float64)
    # ---- scene 1 ---------------------------------------------------------
    bus[:, 0] += L
    bus[:, 1] += R
    add_stereo(bus, make_riser(0.55, 1), 1.38, 0.34, 0.0)
    add_stereo(bus, make_boom(2.0, 1), 2.0, 0.75, 0.0)
    # tiny ticks for letters on screen
    for k, (tt, pan) in enumerate([(0.38, -0.3), (0.54, -0.15), (0.70, 0.1), (0.86, 0.25), (1.02, 0.35)]):
        add_stereo(bus, make_tick(2400 if k % 2 else 1900, 0.035, 10 + k), tt, 0.1, pan)
    add_stereo(bus, make_glitch(0.22, 11), 1.85, 0.30, 0.0)
    add_stereo(bus, make_glitch(0.16, 12), 2.03, 0.22, 0.0)

    # ---- scene 2 ---------------------------------------------------------
    # title shutter
    for k in range(8):
        add_stereo(bus, make_tick(3000 if k % 2 else 2600, 0.028, 20 + k), 2.06 + k * 0.043, 0.08, -0.4 + 0.1 * k)
    add_stereo(bus, make_ping(620.0, 1.5, 2), 2.55, 0.16, 0.25)
    add_stereo(bus, make_ping(930.0, 1.2, 3), 2.95, 0.08, -0.3)
    add_stereo(bus, make_riser(0.5, 4), 4.25, 0.24, 0.0)
    add_stereo(bus, make_glitch(0.2, 13), 4.68, 0.26, 0.0)
    add_stereo(bus, make_boom(1.8, 5), 4.8, 0.42, 0.0)

    # ---- scene 3 ---------------------------------------------------------
    for i, tt in enumerate((5.0, 5.25, 5.5)):
        add_stereo(bus, make_tick(2200 + 300 * i, 0.04, 30 + i), tt, 0.15, -0.4 + 0.2 * i)
        add_stereo(bus, make_tick(1600 + 180 * i, 0.08, 40 + i), tt + 0.03, 0.08, 0.35 - 0.2 * i)
    add_stereo(bus, make_ping(740.0, 0.9, 6), 5.95, 0.09, 0.0)
    add_stereo(bus, make_riser(0.45, 7), 6.72, 0.19, 0.0)
    add_stereo(bus, make_glitch(0.18, 15), 7.10, 0.22, 0.0)
    add_stereo(bus, make_boom(1.8, 8), 7.2, 0.45, 0.0)

    # ---- scene 4 ---------------------------------------------------------
    add_stereo(bus, make_tick(1300, 0.09, 50), 7.55, 0.11, -0.25)
    add_stereo(bus, make_tick(1700, 0.06, 51), 7.92, 0.08, 0.15)
    add_stereo(bus, make_tick(1900, 0.07, 52), 8.32, 0.09, 0.32)
    add_stereo(bus, make_tick(2100, 0.07, 53), 8.72, 0.09, -0.2)
    add_stereo(bus, make_ping(520.0, 1.4, 9), 8.35, 0.1, 0.0)
    add_stereo(bus, make_riser(0.55, 10), 9.25, 0.21, 0.0)
    add_stereo(bus, make_glitch(0.2, 16), 9.78, 0.25, 0.0)
    add_stereo(bus, make_boom(2.0, 11), 9.9, 0.55, 0.0)

    # ---- scene 5 ---------------------------------------------------------
    for k in range(5):
        add_stereo(bus, make_tick(1850 + 80 * k, 0.035, 60 + k), 9.99 + k * 0.17, 0.08, -0.45 + 0.2 * k)
    add_stereo(bus, make_ping(1320.0, 1.0, 12), 10.62, 0.055, 0.4)
    add_stereo(bus, make_ping(1320.0, 0.7, 13), 10.86, 0.04, 0.4)
    add_stereo(bus, make_tick(1100, 0.1, 70), 11.04, 0.08, 0.1)
    add_stereo(bus, make_riser(0.45, 14), 11.78, 0.22, 0.0)
    add_stereo(bus, make_glitch(0.2, 17), 12.18, 0.27, 0.0)
    add_stereo(bus, make_boom(2.4, 15), 12.3, 0.58, 0.0)

    # ---- scene 6 ---------------------------------------------------------
    for k in range(7):
        add_stereo(bus, make_tick(2500 - 50 * k, 0.035, 80 + k), 12.34 + k * 0.065, 0.065, 0.15 * (k - 3))
    add_stereo(bus, make_ping(440.0, 1.6, 16), 12.9, 0.11, 0.0)
    add_stereo(bus, make_ping(660.0, 1.1, 17), 13.35, 0.06, -0.2)
    add_stereo(bus, make_riser(0.5, 18), 14.1, 0.2, 0.0)
    add_stereo(bus, make_boom(1.5, 19), 14.55, 0.35, 0.0)
    add_stereo(bus, make_glitch(0.14, 20), 14.62, 0.18, 0.0)

    # global fade in/out
    fade = np.ones(AUDIO_LEN, dtype=np.float64)
    fi = int(0.25 * SR)
    fo = int(0.45 * SR)
    fade[:fi] = np.linspace(0, 1, fi) ** 1.4
    fade[-fo:] = np.linspace(1, 0, fo) ** 1.2
    bus *= fade[:, None]

    # simple convolution reverb on a send bus
    rng = np.random.default_rng(99)
    ir_len = int(1.25 * SR)
    ir_t = np.arange(ir_len) / SR
    ir_env = np.exp(-ir_t / 0.32)
    ir = rng.normal(0, 1, ir_len) * ir_env
    sos = signal.butter(2, 2600, "lowpass", fs=SR, output="sos")
    ir = signal.sosfilt(sos, ir)
    ir[: int(0.012 * SR)] = 0
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    wet = np.stack([
        signal.fftconvolve(bus[:, 0], ir, mode="full")[:AUDIO_LEN],
        signal.fftconvolve(bus[:, 1], np.roll(ir, 67), mode="full")[:AUDIO_LEN],
    ], axis=1)
    bus = bus * 0.82 + wet * 1.9

    # gentle bus saturation + peak normalise
    np.tanh(bus * 1.15, out=bus)
    peak = np.max(np.abs(bus)) + 1e-9
    bus = bus / peak * 0.89
    return bus.astype(np.float32)


def write_wav(path: Path, data: np.ndarray) -> None:
    # data shape (N, 2) float -1..1 -> 16-bit PCM
    pcm = np.clip(data, -1, 1)
    pcm = (pcm * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


# --------------------------------------------------------------------------- #
# Specimen sheet (README / poster)
# --------------------------------------------------------------------------- #
def make_specimen() -> Image.Image:
    img, d = new_frame()
    scene_header(d, "SPECIMEN SHEET / UNCANNYSCRIPT MONO", "VERSION 1.000", 1.0)

    size = 158
    word = "UNCANNYSCRIPT"
    x0 = (W - len(word) * size * 0.6) / 2
    draw_label(d, 960, 166, "LINGUISTIC UNCANNY VALLEY FOUNDRY PRESENTS", 15, DIM, 2.6, anchor="cs")
    d.text((960, 332), word, font=f_script(size), fill=INK, anchor="ms")
    draw_label(d, 960, 372, "MONO", 22, GREEN, 9.0, anchor="cs")
    draw_label(d, 960, 414, "A MONOSPACE ASCII TYPEFACE ENGINEERED FOR PREDICTIVE ERROR", 16, INK_SOFT, 2.2, anchor="cs")

    # alphabets
    d.text((96, 548), UPPER, font=f_script(64), fill=INK, anchor="ls")
    d.text((96, 638), LOWER, font=f_script(64), fill=INK, anchor="ls")
    d.text((96, 728), DIGITS + SYMBOLS, font=f_script(48), fill=INK, anchor="ls")
    draw_label(d, 1148, 532, "UPPERCASE / 26", 14, DIM, 2.0)
    draw_label(d, 1148, 622, "LOWERCASE / 26", 14, DIM, 2.0)
    draw_label(d, 1336, 712, "DIGITS + PUNCTUATION / 42", 14, DIM, 2.0)

    # familiar glyphs marker
    adv = 64 * 0.6
    ex = 96 + UPPER.index("E") * adv
    box = [int(ex - 7), 548 - 56, int(ex + adv + 7), 548 + 10]
    d.rectangle(box, outline=GREEN, width=1)
    adv2 = 48 * 0.6
    # 4 is in the digits at index 4
    fx = 96 + 4 * adv2
    box2 = [int(fx - 5), 728 - 42, int(fx + adv2 + 5), 728 + 8]
    d.rectangle(box2, outline=GREEN, width=1)

    # feature list
    yy = 836
    features = [
        ("90% RATIONAL ORDER", "600-unit monospace skeleton / full ASCII grid"),
        ("10% ORGANIC ALIENATION", "top bars, nested oculi, filiform limbs"),
        ("FAMILIAR CONTAMINATION", "standard E and 4 among 95 glyphs"),
    ]
    for i, (head, sub) in enumerate(features):
        x = 96 + i * 592
        draw_label(d, x, yy, head, 17, GREEN if i == 1 else INK, 2.2)
        draw_label(d, x, yy + 27, sub, 13, (128, 126, 118), 1.3)
    hline(d, 96, 900, 1824, FAINT)
    stat_font = f_display(42)
    for x, num, label in (
        (96, "95", "PRINTABLE ASCII GLYPHS"),
        (560, "600", "UNITS ADVANCE / 1000 UPM"),
        (1120, "1.000", "VERSION / SINGLE REGULAR STYLE"),
    ):
        d.text((x, 962), num, font=stat_font, fill=INK, anchor="ls")
        nw = d.textlength(num, font=stat_font)
        draw_label(d, x + nw + 18, 960, label, 14, DIM, 2.0)
    draw_label(d, 1824, 1036, "GITHUB.COM/SILENTWINTER127-CV2/UNCANNYVALLEY-TTF", 12, DIM, 1.8, anchor="rs")
    return post_process(img, 0.0)


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def cmd_stills() -> None:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    times = [0.85, 1.62, 3.15, 4.15, 5.55, 6.55, 8.25, 9.25, 10.75, 11.55, 13.2, 14.35]
    for i, tt in enumerate(times):
        img = render_frame(tt)
        path = PREVIEW_DIR / f"still_{i:02d}_{tt:05.2f}.png"
        img.save(path, optimize=True)
        print(path)
    # contact sheet
    thumbs = []
    for i, tt in enumerate(times):
        path = PREVIEW_DIR / f"still_{i:02d}_{tt:05.2f}.png"
        thumbs.append(Image.open(path).resize((480, 270), Image.Resampling.LANCZOS))
    cols, rows = 3, 4
    sheet = Image.new("RGB", (cols * 480, rows * 270), (0, 0, 0))
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i % cols) * 480, (i // cols) * 270))
    sheet.save(PREVIEW_DIR / "contact_sheet.jpg", quality=92)
    print(PREVIEW_DIR / "contact_sheet.jpg")


def cmd_poster() -> None:
    SPECIMEN_DIR.mkdir(parents=True, exist_ok=True)
    img = make_specimen()
    out = SPECIMEN_DIR / "uncanny-script-specimen.png"
    img.save(out, optimize=True)
    print(out)


def cmd_render(music: str | None = None) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="usv_render_"))
    try:
        video_tmp = tmp / "video.mp4"
        audio_wav = tmp / "audio_raw.wav"
        audio_norm = tmp / "audio_norm.wav"
        out = OUT_DIR / "uncannyscript-mono-15s-1080p.mp4"
        ff = shutil.which("ffmpeg")
        if not ff:
            raise RuntimeError("ffmpeg not found on PATH")

        if music:
            music_path = Path(music).expanduser()
            if not music_path.is_file():
                raise FileNotFoundError(f"music file not found: {music_path}")
            print("Preparing 15 s music bed...")
            cmd = [
                ff, "-y", "-loglevel", "error", "-i", str(music_path),
                "-t", str(DURATION), "-vn",
                "-af",
                "atrim=0:15,asetpts=PTS-STARTPTS,"
                "loudnorm=I=-16:TP=-1.5:LRA=11,"
                "afade=t=in:st=0:d=0.15,"
                "afade=t=out:st=14.3:d=0.7,"
                "aresample=48000",
                "-ar", "48000", "-c:a", "pcm_s16le", str(audio_norm),
            ]
            subprocess.run(cmd, check=True)
        else:
            print("Synthesising soundtrack...")
            audio = make_audio()
            write_wav(audio_wav, audio)
            print("Normalising loudness...")
            cmd = [
                ff, "-y", "-loglevel", "error", "-i", str(audio_wav),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "pcm_s16le", str(audio_norm),
            ]
            subprocess.run(cmd, check=True)

        print("Rendering 450 frames...")
        cmd = [
            ff, "-y", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "20",
            "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.2",
            "-movflags", "+faststart", str(video_tmp),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        for n in range(N_FRAMES):
            t = n / FPS
            img = render_frame(t)
            proc.stdin.write(img.tobytes())
            if n % 30 == 0:
                print(f"  frame {n:03d}/{N_FRAMES}  t={t:05.2f}s", flush=True)
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg video encode failed ({rc}):\n{err}")
        print("Muxing...")
        cmd = [
            ff, "-y", "-loglevel", "error", "-i", str(video_tmp), "-i", str(audio_norm),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
            "-shortest", "-movflags", "+faststart", str(out),
        ]
        subprocess.run(cmd, check=True)
        print(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stills", action="store_true")
    parser.add_argument("--poster", action="store_true")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--music", metavar="PATH", default=None,
                        help="use the first 15 seconds of PATH as the soundtrack")
    args = parser.parse_args()
    _init_luts()
    if args.stills:
        cmd_stills()
    if args.poster:
        cmd_poster()
    if args.render:
        cmd_render(args.music)
    if not (args.stills or args.poster or args.render):
        parser.print_help()


if __name__ == "__main__":
    main()
