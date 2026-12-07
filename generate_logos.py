#!/usr/bin/env python3
"""
Astra Community — Monolith Ink Pixel-Art Sunflower & Smooth Vector Typography Generator
Features:
  - 100% upright, straight vertical stem (zero bend/slouch)
  - Clean pixel clusters & 1px selective outline (sel-out) with adaptive light/dark ink edge contrast
  - 5 Monolith Ink themes across Obsidian Dark, Pure Black, Pure White, Technical Paper & Transparent PNG/SVG
  - 4 Aesthetic Copyright-Free Vector/TrueType Fonts (SIL OFL 1.1: Plus Jakarta Sans, Outfit, Space Grotesk, JetBrains Mono)
  - Hybrid rendering: crisp nearest-neighbor pixel botanical emblem + 2x supersampled smooth vector typography
"""

import os
import json
import math
import shutil
import urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")

# ==============================================================================
# 1. MONOLITH INK — BLACK, WHITE & TRANSPARENT PALETTES (5 High-Contrast Themes)
# ==============================================================================

PALETTES = {
    "monolith_dark": {
        "label": "Monolith Ink Dark",
        "subtitle": "Obsidyen & Gumus Gravur (Koyu Zemin)",
        "bg0": "#050608", "bg1": "#0E1117", "bg2": "#1D232E",
        "pt0": "#262B34", "pt1": "#4B5563", "pt2": "#9CA3AF", "pt3": "#E5E7EB", "pt4": "#F9FAFB",
        "pt_edge_lit": "#64748B",
        "dc0": "#090B0E", "dc1": "#1F242D", "dc2": "#374151", "dc3": "#94A3B8",
        "st0": "#161A21", "st1": "#333B48", "st2": "#64748B", "st3": "#CBD5E1",
        "st_edge_lit": "#333B48",
        "ab0": "#2D3542", "ab1": "#94A3B8", "ab2": "#F8FAFC",
        "txt0": "#F9FAFB", "txt1": "#94A3B8", "txt2": "#475569", "txt_sh": "#030406",
    },
    "pure_black": {
        "label": "OLED Pure Black",
        "subtitle": "Saf #000000 Siyah & Platin Kontrast",
        "bg0": "#000000", "bg1": "#050507", "bg2": "#121318",
        "pt0": "#18181B", "pt1": "#3F3F46", "pt2": "#71717A", "pt3": "#D4D4D8", "pt4": "#FFFFFF",
        "pt_edge_lit": "#52525B",
        "dc0": "#000000", "dc1": "#18181B", "dc2": "#27272A", "dc3": "#A1A1AA",
        "st0": "#09090B", "st1": "#27272A", "st2": "#52525B", "st3": "#E4E4E7",
        "st_edge_lit": "#27272A",
        "ab0": "#27272A", "ab1": "#A1A1AA", "ab2": "#FFFFFF",
        "txt0": "#FFFFFF", "txt1": "#A1A1AA", "txt2": "#3F3F46", "txt_sh": "#000000",
    },
    "monolith_white": {
        "label": "Pure White Ink",
        "subtitle": "Saf #FFFFFF Beyaz & Antrasit Murekkep",
        "bg0": "#FFFFFF", "bg1": "#F8FAFC", "bg2": "#F1F5F9",
        "pt0": "#0F172A", "pt1": "#334155", "pt2": "#64748B", "pt3": "#94A3B8", "pt4": "#E2E8F0",
        "pt_edge_lit": "#0F172A",
        "dc0": "#020617", "dc1": "#0F172A", "dc2": "#334155", "dc3": "#94A3B8",
        "st0": "#0F172A", "st1": "#1E293B", "st2": "#475569", "st3": "#94A3B8",
        "st_edge_lit": "#0F172A",
        "ab0": "#CBD5E1", "ab1": "#475569", "ab2": "#0F172A",
        "txt0": "#0F172A", "txt1": "#475569", "txt2": "#CBD5E1", "txt_sh": None,
    },
    "paper_light": {
        "label": "Technical Paper",
        "subtitle": "Teknik Kagit (#F1F5F9) & Komur Cizimi",
        "bg0": "#E2E8F0", "bg1": "#EDF2F7", "bg2": "#F8FAFC",
        "pt0": "#111827", "pt1": "#374151", "pt2": "#6B7280", "pt3": "#9CA3AF", "pt4": "#E5E7EB",
        "pt_edge_lit": "#111827",
        "dc0": "#030712", "dc1": "#111827", "dc2": "#374151", "dc3": "#9CA3AF",
        "st0": "#111827", "st1": "#1F2937", "st2": "#4B5563", "st3": "#9CA3AF",
        "st_edge_lit": "#111827",
        "ab0": "#94A3B8", "ab1": "#475569", "ab2": "#111827",
        "txt0": "#111827", "txt1": "#4B5563", "txt2": "#94A3B8", "txt_sh": None,
    },
    "monolith_transparent": {
        "label": "Transparent Ink",
        "subtitle": "Seffaf Zemin PNG/SVG (Koyu Murekkep & Gumus)",
        "bg0": None, "bg1": None, "bg2": None,
        "pt0": "#0F172A", "pt1": "#334155", "pt2": "#64748B", "pt3": "#CBD5E1", "pt4": "#F1F5F9",
        "pt_edge_lit": "#0F172A",
        "dc0": "#020617", "dc1": "#0F172A", "dc2": "#334155", "dc3": "#94A3B8",
        "st0": "#0F172A", "st1": "#1E293B", "st2": "#475569", "st3": "#94A3B8",
        "st_edge_lit": "#0F172A",
        "ab0": "#64748B", "ab1": "#334155", "ab2": "#0F172A",
        "txt0": "#0F172A", "txt1": "#334155", "txt2": "#64748B", "txt_sh": None,
    },
}

TOKEN_LIST = [
    "bg0", "bg1", "bg2",
    "pt0", "pt1", "pt2", "pt3", "pt4", "pt_edge_lit",
    "dc0", "dc1", "dc2", "dc3",
    "st0", "st1", "st2", "st3", "st_edge_lit",
    "ab0", "ab1", "ab2",
    "txt0", "txt1", "txt2", "txt_sh",
]
TOKEN_TO_IDX = {t: i for i, t in enumerate(TOKEN_LIST)}

BAYER4 = (
    np.array(
        [
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ],
        dtype=np.float32,
    )
    / 16.0
    - 0.5
)


def bayer_quantize(val, x, y, levels, dither=0.45):
    """Maps continuous val in [0, 1] to integer index [0..levels-1] with clean Bayer dithering."""
    b = BAYER4[y & 3, x & 3] * dither
    v = val * (levels - 1) + 0.5 + b
    return int(max(0, min(levels - 1, math.floor(v))))


# ==============================================================================
# 2. CLEAN PIXEL-ART CANVAS (Z-BUFFER + EXACT INTEGER RASTER)
# ==============================================================================

class ArtCanvas:
    def __init__(self, w, h, default_tok="bg0"):
        self.w = w
        self.h = h
        self.grid = [[default_tok for _ in range(w)] for _ in range(h)]
        self.zbuf = np.full((h, w), -1e9, dtype=np.float32)

    def plot(self, x, y, tok, z=0.0):
        ix = int(round(x))
        iy = int(round(y))
        if 0 <= ix < self.w and 0 <= iy < self.h:
            if z >= self.zbuf[iy, ix]:
                self.zbuf[iy, ix] = z
                self.grid[iy][ix] = tok

    def force_plot(self, x, y, tok):
        ix = int(round(x))
        iy = int(round(y))
        if 0 <= ix < self.w and 0 <= iy < self.h:
            self.grid[iy][ix] = tok

    def clone(self):
        c = ArtCanvas(self.w, self.h)
        c.grid = [row[:] for row in self.grid]
        c.zbuf = self.zbuf.copy()
        return c


def hex_to_rgba(hex_str, alpha=255):
    if hex_str is None:
        return None
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


ASTRA_KERN_PAIRS = {
    ("A", "S"): -0.02,
    ("S", "T"): -0.01,
    ("T", "R"): -0.025,
    ("R", "A"): -0.04,
}


def _draw_tracked_text(draw, cx, cy, text, font_path, px_size, weight, tracking_em, fill_rgba, shadow_rgba=None, shadow_off=(0, 0)):
    size_i = max(1, int(round(px_size)))
    font = ImageFont.truetype(font_path, size_i)
    try:
        font.set_variation_by_axes([weight])
    except Exception:
        pass

    advances = [font.getlength(ch) for ch in text]
    pair_gaps = [
        px_size * (tracking_em + ASTRA_KERN_PAIRS.get((text[i], text[i + 1]), 0.0))
        for i in range(max(0, len(text) - 1))
    ]
    total_w = sum(advances) + sum(pair_gaps)
    bbox = font.getbbox(text)
    y_draw = cy - (bbox[1] + bbox[3]) / 2.0
    x_start = cx - total_w / 2.0

    def _plot_pass(dx_off, dy_off, col):
        cur_x = x_start + dx_off
        for i, ch in enumerate(text):
            draw.text((cur_x, y_draw + dy_off), ch, font=font, fill=col)
            cur_x += advances[i] + (pair_gaps[i] if i < len(pair_gaps) else 0.0)

    if shadow_rgba is not None:
        _plot_pass(shadow_off[0], shadow_off[1], shadow_rgba)
    _plot_pass(0.0, 0.0, fill_rgba)


def render_vector_typography_on_image(base_img, palette, scale, text_spec, font_key):
    """Composites 2x supersampled smooth vector typography & hairline divider onto PNG."""
    if text_spec is None:
        return base_img

    finfo = FONTS[font_key]
    font_path = os.path.join(FONTS_DIR, finfo["file"])
    ss = 2
    hi_w = base_img.width * ss
    hi_h = base_img.height * ss
    overlay = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    cx = text_spec["center_x"] * scale * ss
    txt0_col = hex_to_rgba(palette["txt0"])
    txt1_col = hex_to_rgba(palette["txt1"])
    txt2_col = hex_to_rgba(palette["txt2"])
    ab2_col = hex_to_rgba(palette["ab2"])
    sh_hex = palette.get("txt_sh")
    sh_col = hex_to_rgba(sh_hex, alpha=170) if sh_hex else None
    sh_off = (max(1, scale), max(1, scale))

    _draw_tracked_text(
        odraw,
        cx=cx,
        cy=text_spec["title_y"] * scale * ss,
        text=text_spec["title"],
        font_path=font_path,
        px_size=text_spec["title_size"] * scale * ss,
        weight=finfo["title_weight"],
        tracking_em=finfo["title_tracking"],
        fill_rgba=txt0_col,
        shadow_rgba=sh_col,
        shadow_off=sh_off,
    )

    if text_spec.get("divider_y") is not None:
        dy = text_spec["divider_y"] * scale * ss
        hw = text_spec["divider_hw"] * scale * ss
        gap = max(3.0, 2.0 * scale * ss)
        lw = max(1, int(round(0.38 * scale * ss)))
        odraw.line([(cx - hw, dy), (cx - gap, dy)], fill=txt2_col, width=lw)
        odraw.line([(cx + gap, dy), (cx + hw, dy)], fill=txt2_col, width=lw)
        d = max(1.8, 1.15 * scale * ss)
        odraw.polygon([(cx, dy - d), (cx + d, dy), (cx, dy + d), (cx - d, dy)], fill=ab2_col)

    _draw_tracked_text(
        odraw,
        cx=cx,
        cy=text_spec["sub_y"] * scale * ss,
        text=text_spec["sub"],
        font_path=font_path,
        px_size=text_spec["sub_size"] * scale * ss,
        weight=finfo["sub_weight"],
        tracking_em=finfo["sub_tracking"],
        fill_rgba=txt1_col,
        shadow_rgba=sh_col,
        shadow_off=sh_off,
    )

    smooth = overlay.resize(base_img.size, Image.Resampling.LANCZOS)
    return Image.alpha_composite(base_img, smooth)


def render_canvas_to_image(canvas, palette, scale=1, text_spec=None, font_key=None):
    img = Image.new("RGBA", (canvas.w, canvas.h), (0, 0, 0, 0))
    px = img.load()
    rgba_map = {k: hex_to_rgba(v) for k, v in palette.items() if k in TOKEN_TO_IDX}
    for y in range(canvas.h):
        row = canvas.grid[y]
        for x in range(canvas.w):
            tok = row[x]
            col = rgba_map.get(tok) if tok is not None else None
            if col is not None:
                px[x, y] = col
    if scale > 1:
        img = img.resize((canvas.w * scale, canvas.h * scale), Image.Resampling.NEAREST)
    if text_spec is not None:
        fkey = font_key or DEFAULT_FONT_KEY
        img = render_vector_typography_on_image(img, palette, scale, text_spec, fkey)
    return img


def render_canvas_to_svg(canvas, palette, text_spec=None, font_key=None):
    rects = []
    for y in range(canvas.h):
        x = 0
        row = canvas.grid[y]
        while x < canvas.w:
            tok = row[x]
            color = palette.get(tok) if tok is not None else None
            if color is None:
                x += 1
                continue
            run = 1
            while x + run < canvas.w and row[x + run] == tok:
                run += 1
            rects.append(f'<rect x="{x}" y="{y}" width="{run}" height="1" fill="{color}"/>')
            x += run

    pixel_body = "\n    ".join(rects)
    if text_spec is None:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 {canvas.w} {canvas.h}" '
            f'width="{canvas.w * 10}" height="{canvas.h * 10}">\n'
            f'  <g shape-rendering="crispEdges">\n'
            f'    {pixel_body}\n'
            f'  </g>\n'
            f'</svg>\n'
        )

    fkey = font_key or DEFAULT_FONT_KEY
    finfo = FONTS[fkey]
    cx = text_spec["center_x"]
    ty = text_spec["title_y"]
    ts = text_spec["title_size"]
    sy = text_spec["sub_y"]
    ss = text_spec["sub_size"]

    vector_parts = []
    if text_spec.get("divider_y") is not None:
        dy = text_spec["divider_y"]
        hw = text_spec["divider_hw"]
        gap = 2.0
        d = 1.15
        vector_parts.append(
            f'<line x1="{cx - hw}" y1="{dy}" x2="{cx - gap}" y2="{dy}" '
            f'stroke="{palette["txt2"]}" stroke-width="0.38"/>'
        )
        vector_parts.append(
            f'<line x1="{cx + gap}" y1="{dy}" x2="{cx + hw}" y2="{dy}" '
            f'stroke="{palette["txt2"]}" stroke-width="0.38"/>'
        )
        vector_parts.append(
            f'<polygon points="{cx},{dy - d} {cx + d},{dy} {cx},{dy + d} {cx - d},{dy}" '
            f'fill="{palette["ab2"]}"/>'
        )

    sh_hex = palette.get("txt_sh")
    if sh_hex:
        vector_parts.append(
            f'<text x="{cx + 0.35}" y="{ty + 0.35}" fill="{sh_hex}" fill-opacity="0.65" '
            f'font-family="{finfo["svg_family"]}" font-weight="{finfo["title_weight"]}" '
            f'font-size="{ts}" letter-spacing="{finfo["title_tracking"]}em" '
            f'text-anchor="middle" dominant-baseline="central">{text_spec["title"]}</text>'
        )

    vector_parts.append(
        f'<text x="{cx}" y="{ty}" fill="{palette["txt0"]}" '
        f'font-family="{finfo["svg_family"]}" font-weight="{finfo["title_weight"]}" '
        f'font-size="{ts}" letter-spacing="{finfo["title_tracking"]}em" '
        f'text-anchor="middle" dominant-baseline="central">{text_spec["title"]}</text>'
    )
    vector_parts.append(
        f'<text x="{cx}" y="{sy}" fill="{palette["txt1"]}" '
        f'font-family="{finfo["svg_family"]}" font-weight="{finfo["sub_weight"]}" '
        f'font-size="{ss}" letter-spacing="{finfo["sub_tracking"]}em" '
        f'text-anchor="middle" dominant-baseline="central">{text_spec["sub"]}</text>'
    )

    vector_body = "\n    ".join(vector_parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {canvas.w} {canvas.h}" '
        f'width="{canvas.w * 10}" height="{canvas.h * 10}">\n'
        f'  <defs>\n'
        f'    <style>\n'
        f'      @import url(\'https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400..700&amp;family=Outfit:wght@400..700&amp;family=Plus+Jakarta+Sans:wght@400..800&amp;family=Space+Grotesk:wght@400..700&amp;display=swap\');\n'
        f'    </style>\n'
        f'  </defs>\n'
        f'  <g shape-rendering="crispEdges">\n'
        f'    {pixel_body}\n'
        f'  </g>\n'
        f'  <g shape-rendering="geometricPrecision" text-rendering="geometricPrecision">\n'
        f'    {vector_body}\n'
        f'  </g>\n'
        f'</svg>\n'
    )


# ==============================================================================
# 3. BACKGROUND ATMOSPHERE & CRISP PIXEL-ART ABSTRACT GEOMETRY
# ==============================================================================

def paint_pixel_backdrop(canvas, spot_x, spot_y, spot_r, monolith_rect=None, eclipse_circle=None):
    """Crisp chiaroscuro Bayer-dithered background with optional monolith slab & eclipse disc."""
    w, h = canvas.w, canvas.h
    bg_ramps = ["bg0", "bg1", "bg2"]
    for y in range(h):
        for x in range(w):
            d = math.hypot(x - spot_x, y - spot_y)
            glow = max(0.0, 1.0 - d / spot_r)
            val = (glow ** 1.55) * 0.88

            if monolith_rect is not None:
                mx1, my1, mx2, my2 = monolith_rect
                if mx1 <= x <= mx2 and my1 <= y <= my2:
                    val = min(1.0, val + 0.18)
                    if x == mx1 or y == my1 or x == mx2 or y == my2:
                        canvas.force_plot(x, y, "ab0")
                        continue

            if eclipse_circle is not None:
                ex, ey, er = eclipse_circle
                ed = math.hypot(x - ex, y - ey)
                if er - 0.55 <= ed <= er + 0.55:
                    crescent = -((x - ex) * 0.65 + (y - ey) * 0.75) / max(1.0, er)
                    canvas.force_plot(x, y, "ab1" if crescent > 0.25 else "ab0")
                    continue
                elif ed < er - 0.55:
                    val = max(0.0, val * 0.50)

            idx = bayer_quantize(val, x, y, 3, dither=0.75)
            canvas.force_plot(x, y, bg_ramps[idx])


def draw_pixel_diamond(canvas, cx, cy, radius, tok="ab0", z=-7.0):
    """Exact 1px-stepped 45-degree sacred geometry diamond."""
    r = int(round(radius))
    for dx in range(-r, r + 1):
        dy = r - abs(dx)
        canvas.plot(cx + dx, cy - dy, tok, z=z)
        canvas.plot(cx + dx, cy + dy, tok, z=z)


def draw_pixel_orbit(canvas, cx, cy, rx, ry, tilt_deg, z_front=14.0, z_back=-6.0):
    """Draws a crisp 1px pixel-clean tilted orbital ellipse without blurry clumps."""
    rad = math.radians(tilt_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    steps = int(max(rx, ry) * 16)
    seen = set()
    for i in range(steps):
        t = (2.0 * math.pi * i) / steps
        ux = rx * math.cos(t)
        uy = ry * math.sin(t)
        px = int(round(cx + ux * ca - uy * sa))
        py = int(round(cy + ux * sa + uy * ca))
        if (px, py) in seen:
            continue
        seen.add((px, py))
        is_front = math.sin(t) > 0.0
        z = z_front if is_front else z_back
        lit = -(px - cx) * 0.5 - (py - cy) * 0.7
        tok = "ab2" if (is_front and lit > rx * 0.3) else ("ab1" if is_front else "ab0")
        canvas.plot(px, py, tok, z=z)


def draw_crisp_stars(canvas, singles, crosses):
    for sx, sy in singles:
        canvas.plot(sx, sy, "ab1", z=-4.0)
    for sx, sy, arm in crosses:
        canvas.plot(sx, sy, "ab2", z=20.0)
        for k in range(1, arm + 1):
            tok = "ab1" if k == 1 else "ab0"
            canvas.plot(sx - k, sy, tok, z=20.0)
            canvas.plot(sx + k, sy, tok, z=20.0)
            canvas.plot(sx, sy - k, tok, z=20.0)
            canvas.plot(sx, sy + k, tok, z=20.0)


# ==============================================================================
# 4. UPRIGHT STRAIGHT STEM, PIXEL LEAVES & STEPPED ABSTRACT ROOT
# ==============================================================================

def draw_straight_stem(canvas, cx, y_top, y_bot, half_w=1.8, node_ys=(), dissolve_rows=0, z=2.0):
    """
    Draws a DEAD-STRAIGHT vertical pixel-art sunflower stem centered at integer/half cx.
    Includes selective outline shading, sunlit left ridge, calyx shadow under head,
    leaf attachment nodes, and clean stepped pixel dissolution at the base.
    """
    stems = ["st0", "st1", "st2", "st3"]
    span = max(1, y_bot - y_top)

    for y in range(y_top, y_bot + 1):
        # Clean stepped geometric root dissolution at bottom rows
        if dissolve_rows > 0 and y > y_bot - dissolve_rows:
            row_idx = y - (y_bot - dissolve_rows)
            # Alternating architectural pixel bars & center pillar tapering down
            if row_idx % 2 == 1:
                # Subtle outer abstract step pixels
                if row_idx == 1:
                    canvas.plot(cx - 2, y, "st0", z=z)
                    canvas.plot(cx + 2, y, "st0", z=z)
                if row_idx <= dissolve_rows - 1:
                    canvas.plot(cx, y, "ab1" if row_idx == dissolve_rows - 1 else "st2", z=z)
                continue
            else:
                if row_idx >= dissolve_rows:
                    canvas.plot(cx, y + 1, "ab2", z=z)
                    continue

        # Slight widening at botanical leaf nodes
        node_bump = 0.0
        for ny in node_ys:
            if abs(y - ny) <= 1:
                node_bump = 0.45

        r = half_w + node_bump
        for px in range(int(math.floor(cx - r)) - 1, int(math.ceil(cx + r)) + 2):
            dist = px - cx
            if abs(dist) > r:
                continue

            # Crisp 1px sel-out on right shadow edge
            if dist > r - 0.95:
                canvas.plot(px, y, "st0", z=z)
                continue
            # Dark cast shadow right beneath flower head (first 3 rows)
            if y - y_top <= 2:
                canvas.plot(px, y, "st0" if dist >= -0.2 else "st1", z=z)
                continue
            # Left edge rim & lit ridge
            if dist <= -r + 0.95:
                canvas.plot(px, y, "st_edge_lit", z=z)
            elif dist < 0.0:
                # Sunlit left cylinder face with crisp node highlight
                canvas.plot(px, y, "st3" if (node_bump > 0 and dist < -0.2) else "st2", z=z)
            else:
                # Shaded right cylinder face (dithered st1/st0)
                t = (y - y_top) / span
                idx = 1 if (px + y) % 2 == 0 and t < 0.85 else 0
                canvas.plot(px, y, stems[idx], z=z)


def draw_pixel_leaf(canvas, attach_x, attach_y, direction, length, width, z_base=2.5):
    """
    Draws a crisp, clean pixel-art botanical sunflower leaf branching symmetrically
    from the straight stem, with 1px sel-out border, curved midrib vein & chiaroscuro fold.
    direction: -1 (left) or +1 (right)
    """
    mask = {}  # (ix, iy) -> illumination scalar [0..1]
    midrib = set()

    steps_u = int(length * 4)
    steps_v = int(width * 3)
    for iu in range(steps_u + 1):
        u = iu / steps_u
        # Leaf rises gently from stem node then tapers cleanly to horizontal/slight tip
        sx = attach_x + direction * (u * length)
        sy = attach_y - math.sin(u * math.pi * 0.92) * (length * 0.34) + (u ** 2.2) * (length * 0.14)

        u2 = min(1.0, u + 0.02)
        sx2 = attach_x + direction * (u2 * length)
        sy2 = attach_y - math.sin(u2 * math.pi * 0.92) * (length * 0.34) + (u2 ** 2.2) * (length * 0.14)
        tx, ty = sx2 - sx, sy2 - sy
        tlen = max(1e-5, math.hypot(tx, ty))
        nx, ny = -ty / tlen * direction, tx / tlen * direction

        if u < 0.16:
            half_w = 0.65
        else:
            bu = (u - 0.16) / 0.84
            half_w = width * 0.5 * (math.sin(bu * math.pi) ** 0.72) * (1.12 - 0.28 * bu)

        for iv in range(-steps_v, steps_v + 1):
            vf = iv / max(1, steps_v)
            px = int(round(sx + nx * (vf * half_w)))
            py = int(round(sy + ny * (vf * half_w)))

            # Upper blade faces light, lower blade drops in shadow
            fold = -0.34 * vf if u >= 0.16 else 0.12
            side_lit = 0.15 if direction < 0 else -0.05
            val = max(0.12, min(0.95, 0.48 + fold + side_lit))
            if (px, py) not in mask or abs(vf) < 0.2:
                mask[(px, py)] = val
            if abs(vf) < 0.15 and u < 0.82:
                midrib.add((px, py))

    # Render interior + 1px clean 4-connected sel-out border
    stems = ["st0", "st1", "st2", "st3"]
    for (px, py), val in mask.items():
        is_border = any((px + dx, py + dy) not in mask for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)))
        if is_border:
            # Top-left border gets st_edge_lit, bottom-right border gets crisp st0 sel-out
            is_top_left = ((px - direction, py - 1) not in mask) and (py < attach_y - 1)
            canvas.plot(px, py, "st_edge_lit" if is_top_left else "st0", z=z_base)
        elif (px, py) in midrib:
            canvas.plot(px, py, "st3" if direction < 0 else "st2", z=z_base + 0.3)
        else:
            idx = bayer_quantize(val, px, py, 4, dither=0.45)
            canvas.plot(px, py, stems[idx], z=z_base + 0.1)


# ==============================================================================
# 5. UPRIGHT REALISTIC PIXEL-ART SUNFLOWER HEAD (TWO-LAYER + SEL-OUT + SEEDS)
# ==============================================================================

def draw_upright_sunflower_head(canvas, cx, cy, outer_r, num_front_petals=12, abstract_top_right=True):
    """
    Draws a crisp, upright (zero slouch!) multi-layered pixel-art sunflower head:
      - Calyx sepal tips cradling the lower junction above the stem
      - Back ring of shaded petals (clean 4-connected mask + pt0 sel-out)
      - Front ring of chiaroscuro-lit petals (clean mask + pt0/pt1 sel-out)
      - Optional geometric abstract pixel step-dissolution on 2 upper-right petal tips
      - Clean circular seed disc with Fibonacci/checkerboard seeds + pollen crescent
    """
    petals_ramp = ["pt0", "pt1", "pt2", "pt3", "pt4"]
    disc_ramp = ["dc0", "dc1", "dc2", "dc3"]
    disc_r = outer_r * 0.43

    # 1. Calyx sepal tips peeking cleanly under bottom petals around the stem neck
    for ang_deg in (60, 90, 120):
        ang = math.radians(ang_deg)
        slen = disc_r + (outer_r - disc_r) * 0.58
        sep_mask = set()
        for i in range(int(slen * 3)):
            u = i / (slen * 3)
            r = disc_r * 0.75 + u * (slen - disc_r * 0.6)
            hw = 2.2 * (1.0 - u)
            for dw in range(-3, 4):
                if abs(dw) <= hw:
                    px = int(round(cx + r * math.cos(ang) - dw * math.sin(ang)))
                    py = int(round(cy + r * math.sin(ang) + dw * math.cos(ang)))
                    sep_mask.add((px, py))
        for (px, py) in sep_mask:
            is_edge = any((px + dx, py + dy) not in sep_mask for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)))
            canvas.plot(px, py, "st0" if is_edge else "st1", z=3.4)

    def render_petal_ring(count, angle_offset, len_scale, wid_scale, z_layer, is_front):
        for p_idx in range(count):
            ang = angle_offset + (2.0 * math.pi * p_idx) / count
            p_len = (outer_r - disc_r * 0.85) * len_scale
            p_wid = outer_r * wid_scale
            ca, sa = math.cos(ang), math.sin(ang)
            pa, pb = -sa, ca

            # Upper-right petals (-55 deg .. -15 deg in screen coords where y is down) get crisp geometric dissolution
            deg = math.degrees(ang) % 360
            is_astral_petal = abstract_top_right and is_front and (300 <= deg <= 345)

            pmask = {}
            u_steps = max(14, int(p_len * 3.5))
            v_steps = max(5, int(p_wid * 3.5))
            for iu in range(u_steps + 1):
                u = iu / u_steps
                if is_astral_petal and u > 0.78:
                    continue
                r = disc_r * 0.86 + u * p_len
                # Natural sunflower ray petal contour: rounded belly + pointed tip
                env = (math.sin(u * math.pi) ** 0.62) * (1.08 - 0.16 * u)
                hw = max(0.45, p_wid * env)
                for iv in range(-v_steps, v_steps + 1):
                    vf = iv / max(1, v_steps)
                    px = int(round(cx + r * ca + vf * hw * pa))
                    py = int(round(cy + r * sa + vf * hw * pb))
                    # Lighting: top-left sunlight + base AO + central ridge
                    sun = -(px - cx) * 0.65 / outer_r - (py - cy) * 0.65 / outer_r
                    base_ao = -0.32 * ((1.0 - u) ** 1.6)
                    ridge = 0.12 * (1.0 - abs(vf))
                    layer_bias = 0.14 if is_front else -0.22
                    val = max(0.05, min(0.98, 0.50 + sun * 0.34 + base_ao + ridge + layer_bias))
                    if (px, py) not in pmask or val > pmask[(px, py)]:
                        pmask[(px, py)] = val

            # Clean 4-connected selective outline + fill
            for (px, py), val in pmask.items():
                is_edge = any((px + dx, py + dy) not in pmask for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)))
                if is_edge:
                    # Lit upper-left edge uses pt_edge_lit, shaded edge uses pt0
                    lit_edge = ((px - cx) + (py - cy)) < 0
                    edge_tok = "pt_edge_lit" if (is_front and lit_edge) else "pt0"
                    canvas.plot(px, py, edge_tok, z=z_layer)
                else:
                    idx = bayer_quantize(val, px, py, 5, dither=0.45)
                    canvas.plot(px, py, petals_ramp[idx], z=z_layer + 0.15)

            # Crisp geometric step-out motes from astral petal tip (deliberate pixel cluster!)
            if is_astral_petal:
                tip_r = disc_r * 0.86 + p_len * 0.86
                mx1 = int(round(cx + tip_r * ca))
                my1 = int(round(cy + tip_r * sa))
                mx2 = int(round(cx + (tip_r + 2.8) * ca))
                my2 = int(round(cy + (tip_r + 2.8) * sa))
                mx3 = int(round(cx + (tip_r + 5.0) * ca))
                my3 = int(round(cy + (tip_r + 5.0) * sa))
                canvas.plot(mx1, my1, "pt2", z=z_layer + 1.0)
                canvas.plot(mx1 + 1, my1, "ab2", z=z_layer + 0.9)
                canvas.plot(mx2, my2, "ab1", z=z_layer + 1.0)
                canvas.plot(mx3, my3, "ab0", z=z_layer + 1.0)

    # Back petal layer (offset by half angle, slightly shorter & deeper shaded)
    render_petal_ring(num_front_petals, math.pi / num_front_petals, len_scale=0.95, wid_scale=0.175, z_layer=4.0, is_front=False)
    # Front petal layer
    render_petal_ring(num_front_petals, 0.0, len_scale=1.0, wid_scale=0.175, z_layer=5.0, is_front=True)

    # 2. Upright Seed Disc (Integer Grid Fill -> Zero Rounding Holes + Fibonacci Seeds)
    x_min, x_max = int(math.floor(cx - disc_r - 1)), int(math.ceil(cx + disc_r + 1))
    y_min, y_max = int(math.floor(cy - disc_r - 1)), int(math.ceil(cy + disc_r + 1))
    disc_mask = set()
    for py in range(y_min, y_max + 1):
        for px in range(x_min, x_max + 1):
            if math.hypot(px - cx, py - cy) <= disc_r:
                disc_mask.add((px, py))

    for (px, py) in disc_mask:
        dx = px - cx
        dy = py - cy
        rn = math.hypot(dx, dy) / max(1.0, disc_r)
        is_edge = any((px + ox, py + oy) not in disc_mask for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)))
        if is_edge:
            canvas.plot(px, py, "dc0", z=6.2)
            continue

        sun = -(dx + dy) / (disc_r * 1.414)
        # Outer pollen ring around r=0.72..0.92
        ring = 0.34 * math.exp(-((rn - 0.78) / 0.16) ** 2)
        val = max(0.0, min(1.0, 0.32 + sun * 0.30 + ring - 0.18 * (1.0 - rn)))
        idx = bayer_quantize(val, px, py, 4, dither=0.52)
        canvas.plot(px, py, disc_ramp[idx], z=6.2)

    # Overlay crisp Fibonacci spiral seed accents
    golden_angle = math.radians(137.507764)
    num_seeds = int((disc_r ** 1.75) * 1.15)
    for k in range(2, num_seeds):
        sr = disc_r * 0.86 * math.sqrt(k / num_seeds)
        sang = k * golden_angle
        sx = int(round(cx + sr * math.cos(sang)))
        sy = int(round(cy + sr * math.sin(sang)))
        if (sx, sy) in disc_mask:
            rn = sr / disc_r
            sun = -((sx - cx) + (sy - cy)) / (disc_r * 1.414)
            if rn > 0.68 and sun > -0.1:
                canvas.plot(sx, sy, "dc3" if sun > 0.25 else "dc2", z=6.5)
            elif k % 3 == 0:
                canvas.plot(sx, sy, "dc0", z=6.5)


# ==============================================================================
# 6. AESTHETIC VECTOR / TRUETYPE FONTS (4 SIL OFL 1.1 FAMILIES — NON-PIXEL)
# ==============================================================================

FONTS = {
    "plus_jakarta": {
        "label": "Plus Jakarta Sans",
        "subtitle": "Refined Geometric Product & UI Sans",
        "inspiration": "Plus Jakarta Sans (SIL OFL 1.1)",
        "license": "SIL OFL 1.1 — Telifsiz / Ozgur Kullanim",
        "file": "PlusJakartaSans.ttf",
        "url": "https://raw.githubusercontent.com/google/fonts/main/ofl/plusjakartasans/PlusJakartaSans%5Bwght%5D.ttf",
        "css_family": "'Plus Jakarta Sans', 'Plus Jakarta Sans Fallback', sans-serif",
        "svg_family": "'Plus Jakarta Sans', sans-serif",
        "title_weight": 700,
        "sub_weight": 500,
        "title_tracking": 0.04,
        "sub_tracking": 0.24,
    },
    "outfit": {
        "label": "Outfit Geometric",
        "subtitle": "Clean Modern Geometric Brand Sans",
        "inspiration": "Outfit (SIL OFL 1.1)",
        "license": "SIL OFL 1.1 — Telifsiz / Ozgur Kullanim",
        "file": "Outfit.ttf",
        "url": "https://raw.githubusercontent.com/google/fonts/main/ofl/outfit/Outfit%5Bwght%5D.ttf",
        "css_family": "'Outfit', sans-serif",
        "svg_family": "'Outfit', sans-serif",
        "title_weight": 650,
        "sub_weight": 450,
        "title_tracking": 0.04,
        "sub_tracking": 0.24,
    },
    "space_grotesk": {
        "label": "Space Grotesk",
        "subtitle": "Architectural Tech Neo-Grotesk",
        "inspiration": "Space Grotesk (SIL OFL 1.1)",
        "license": "SIL OFL 1.1 — Telifsiz / Ozgur Kullanim",
        "file": "SpaceGrotesk.ttf",
        "url": "https://raw.githubusercontent.com/google/fonts/main/ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf",
        "css_family": "'Space Grotesk', sans-serif",
        "svg_family": "'Space Grotesk', sans-serif",
        "title_weight": 650,
        "sub_weight": 450,
        "title_tracking": 0.04,
        "sub_tracking": 0.24,
    },
    "jetbrains_mono": {
        "label": "JetBrains Mono",
        "subtitle": "Precision Developer & CLI Monospace",
        "inspiration": "JetBrains Mono (SIL OFL 1.1)",
        "license": "SIL OFL 1.1 — Telifsiz / Ozgur Kullanim",
        "file": "JetBrainsMono.ttf",
        "url": "https://raw.githubusercontent.com/google/fonts/main/ofl/jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf",
        "css_family": "'JetBrains Mono', 'JetBrains Mono Fallback', monospace",
        "svg_family": "'JetBrains Mono', monospace",
        "title_weight": 700,
        "sub_weight": 500,
        "title_tracking": 0.02,
        "sub_tracking": 0.18,
    },
}

DEFAULT_FONT_KEY = "plus_jakarta"


def ensure_fonts_downloaded():
    os.makedirs(FONTS_DIR, exist_ok=True)
    for finfo in FONTS.values():
        dest = os.path.join(FONTS_DIR, finfo["file"])
        if not os.path.exists(dest) or os.path.getsize(dest) < 10000:
            data = urllib.request.urlopen(finfo["url"], timeout=12).read()
            with open(dest, "wb") as f:
                f.write(data)


# ==============================================================================
# 7. THE 6 UPRIGHT PIXEL-ART BOTANICAL & ABSTRACT LOGO VARIATIONS
# ==============================================================================

def make_1x1_botanical_bust():
    """64x64 primary icon: dead-straight stem, veined leaves, upright sunflower & eclipse orbit."""
    c = ArtCanvas(64, 64)
    paint_pixel_backdrop(c, spot_x=31, spot_y=23, spot_r=38, monolith_rect=None, eclipse_circle=(31.5, 24.5, 20.5))
    draw_pixel_orbit(c, cx=31.5, cy=33.5, rx=24, ry=7.5, tilt_deg=-20, z_front=14.0, z_back=-5.0)
    draw_straight_stem(c, cx=31.5, y_top=28, y_bot=60, half_w=1.5, node_ys=(43, 49), dissolve_rows=5, z=2.0)
    draw_pixel_leaf(c, attach_x=30.0, attach_y=43, direction=-1, length=16.5, width=7.5, z_base=3.0)
    draw_pixel_leaf(c, attach_x=33.0, attach_y=49, direction=+1, length=14.5, width=6.5, z_base=2.5)
    draw_upright_sunflower_head(c, cx=31.5, cy=23.5, outer_r=17.5, num_front_petals=12, abstract_top_right=True)
    draw_crisp_stars(c, [(10, 10), (54, 48), (12, 54)], [(52, 11, 1)])
    return c, None


def make_1x1_abstract_monolith():
    """64x64 abstract sacred geometry icon: vertical monolith prism, 45-deg diamond, upright stem."""
    c = ArtCanvas(64, 64)
    paint_pixel_backdrop(c, spot_x=31, spot_y=23, spot_r=36, monolith_rect=(17, 5, 46, 58), eclipse_circle=(31.5, 22.5, 16.5))
    draw_pixel_diamond(c, cx=31, cy=24, radius=21, tok="ab0", z=-7.0)
    draw_pixel_orbit(c, cx=31.5, cy=32.5, rx=25, ry=7.0, tilt_deg=22, z_front=14.0, z_back=-5.0)
    draw_straight_stem(c, cx=31.5, y_top=27, y_bot=58, half_w=1.5, node_ys=(41, 47), dissolve_rows=8, z=2.0)
    draw_pixel_leaf(c, attach_x=30.0, attach_y=41, direction=-1, length=15.0, width=7.0, z_base=3.0)
    draw_pixel_leaf(c, attach_x=33.0, attach_y=47, direction=+1, length=15.0, width=7.0, z_base=2.5)
    draw_upright_sunflower_head(c, cx=31.5, cy=22.5, outer_r=16.0, num_front_petals=12, abstract_top_right=True)
    draw_crisp_stars(c, [(8, 18), (55, 44), (21, 54), (42, 54)], [(53, 10, 2), (10, 50, 1)])
    return c, None


def make_1x1_compact_emblem():
    """48x48 crisp compact avatar: every pixel clearly countable, straight stem & dual leaves."""
    c = ArtCanvas(48, 48)
    paint_pixel_backdrop(c, spot_x=23, spot_y=18, spot_r=28, monolith_rect=None, eclipse_circle=(23.5, 18.5, 15.5))
    draw_pixel_orbit(c, cx=23.5, cy=25.5, rx=18.5, ry=5.5, tilt_deg=-18, z_front=14.0, z_back=-5.0)
    draw_straight_stem(c, cx=23.5, y_top=22, y_bot=45, half_w=1.2, node_ys=(33, 37), dissolve_rows=4, z=2.0)
    draw_pixel_leaf(c, attach_x=22.5, attach_y=33, direction=-1, length=12.5, width=5.8, z_base=3.0)
    draw_pixel_leaf(c, attach_x=24.5, attach_y=37, direction=+1, length=11.0, width=5.2, z_base=2.5)
    draw_upright_sunflower_head(c, cx=23.5, cy=18.5, outer_r=13.5, num_front_petals=10, abstract_top_right=True)
    draw_crisp_stars(c, [(7, 8), (40, 36)], [(39, 8, 1)])
    return c, None


def make_4x5_botanical_plate():
    """72x90 vertical botanical plate: full straight stem, 3 leaves, sacred diamond & ASTRA."""
    c = ArtCanvas(72, 90)
    paint_pixel_backdrop(c, spot_x=35, spot_y=26, spot_r=46, monolith_rect=(9, 5, 62, 63), eclipse_circle=(35.5, 25.5, 19.5))
    for x in range(5, 67):
        c.force_plot(x, 2, "ab0")
        c.force_plot(x, 87, "ab0")
    for y in range(2, 88):
        c.force_plot(5, y, "ab0")
        c.force_plot(66, y, "ab0")

    draw_pixel_diamond(c, cx=35, cy=26, radius=22, tok="ab0", z=-7.0)
    draw_pixel_orbit(c, cx=35.5, cy=36.5, rx=26.5, ry=7.5, tilt_deg=-21, z_front=14.0, z_back=-5.0)

    draw_straight_stem(c, cx=35.5, y_top=30, y_bot=61, half_w=1.5, node_ys=(41, 47, 53), dissolve_rows=6, z=2.0)
    draw_pixel_leaf(c, attach_x=34.0, attach_y=41, direction=-1, length=16.5, width=7.5, z_base=3.0)
    draw_pixel_leaf(c, attach_x=37.0, attach_y=47, direction=+1, length=16.0, width=7.2, z_base=2.5)
    draw_pixel_leaf(c, attach_x=34.0, attach_y=53, direction=-1, length=13.0, width=6.0, z_base=2.2)

    draw_upright_sunflower_head(c, cx=35.5, cy=25.0, outer_r=17.0, num_front_petals=12, abstract_top_right=True)
    draw_crisp_stars(c, [(14, 10), (57, 56), (15, 59)], [(57, 11, 1)])

    text_spec = {
        "center_x": 36.0,
        "title": "ASTRA",
        "title_y": 69.8,
        "title_size": 8.6,
        "divider_y": 75.5,
        "divider_hw": 16.5,
        "sub": "COMMUNITY",
        "sub_y": 79.8,
        "sub_size": 2.6,
    }
    return c, text_spec


def make_3x1_editorial_wordmark():
    """144x48 horizontal tech wordmark: upright stemmed sunflower left + smooth vector ASTRA right."""
    c = ArtCanvas(144, 48)
    paint_pixel_backdrop(c, spot_x=24, spot_y=21, spot_r=44, monolith_rect=(8, 4, 41, 44), eclipse_circle=(24.5, 19.5, 15.0))
    draw_pixel_orbit(c, cx=24.5, cy=26.5, rx=18.5, ry=5.5, tilt_deg=-18, z_front=14.0, z_back=-5.0)
    draw_straight_stem(c, cx=24.5, y_top=23, y_bot=45, half_w=1.2, node_ys=(33, 37), dissolve_rows=4, z=2.0)
    draw_pixel_leaf(c, attach_x=23.5, attach_y=33, direction=-1, length=12.5, width=5.8, z_base=3.0)
    draw_pixel_leaf(c, attach_x=25.5, attach_y=37, direction=+1, length=11.0, width=5.2, z_base=2.5)
    draw_upright_sunflower_head(c, cx=24.5, cy=18.5, outer_r=13.5, num_front_petals=10, abstract_top_right=True)

    for sx, sy in ((44, 12), (49, 14), (54, 11)):
        c.plot(sx, sy, "ab1", z=16.0)
    draw_crisp_stars(c, [(136, 9), (137, 37)], [(134, 14, 1)])

    text_spec = {
        "center_x": 83.0,
        "title": "ASTRA",
        "title_y": 19.0,
        "title_size": 12.0,
        "divider_y": 27.2,
        "divider_hw": 25.0,
        "sub": "COMMUNITY",
        "sub_y": 32.8,
        "sub_size": 3.3,
    }
    return c, text_spec


def make_16x9_cinematic_banner():
    """160x90 wide community cover: upright full-stem sunflower + sacred geometry + smooth vector ASTRA."""
    c = ArtCanvas(160, 90)
    paint_pixel_backdrop(c, spot_x=42, spot_y=35, spot_r=76, monolith_rect=(18, 8, 66, 82), eclipse_circle=(42.5, 34.5, 24.5))
    draw_pixel_diamond(c, cx=42, cy=35, radius=27, tok="ab0", z=-7.0)

    for deg in range(0, 360, 6):
        rad = math.radians(deg)
        c.plot(102.5 + 28 * math.cos(rad), 45 + 28 * math.sin(rad), "ab0", z=-7.0)

    draw_pixel_orbit(c, cx=42.5, cy=48.5, rx=30.0, ry=9.0, tilt_deg=-20, z_front=14.0, z_back=-5.0)
    draw_straight_stem(c, cx=42.5, y_top=40, y_bot=82, half_w=1.6, node_ys=(54, 61, 68), dissolve_rows=7, z=2.0)
    draw_pixel_leaf(c, attach_x=41.0, attach_y=54, direction=-1, length=19.0, width=8.5, z_base=3.0)
    draw_pixel_leaf(c, attach_x=44.0, attach_y=61, direction=+1, length=18.5, width=8.2, z_base=2.5)
    draw_pixel_leaf(c, attach_x=41.0, attach_y=68, direction=-1, length=14.5, width=6.8, z_base=2.2)

    draw_upright_sunflower_head(c, cx=42.5, cy=33.5, outer_r=20.5, num_front_petals=12, abstract_top_right=True)

    for sx, sy in ((64, 21), (70, 24), (76, 20), (82, 23)):
        c.plot(sx, sy, "ab1", z=16.0)
    draw_crisp_stars(c, [(11, 15), (149, 17), (14, 72), (148, 72)], [(142, 22, 2), (13, 30, 1)])

    text_spec = {
        "center_x": 102.5,
        "title": "ASTRA",
        "title_y": 39.2,
        "title_size": 11.4,
        "divider_y": 48.2,
        "divider_hw": 24.5,
        "sub": "COMMUNITY",
        "sub_y": 54.0,
        "sub_size": 3.3,
    }
    return c, text_spec


VARIANTS = [
    ("1x1_botanical_bust", "1:1 Upright Bust (64x64)", 8, make_1x1_botanical_bust),
    ("1x1_abstract_monolith", "1:1 Abstract Monolith (64x64)", 8, make_1x1_abstract_monolith),
    ("1x1_compact_emblem", "1:1 Compact Emblem (48x48)", 10, make_1x1_compact_emblem),
    ("4x5_botanical_plate", "4:5 Upright Botanical Plate (72x90)", 6, make_4x5_botanical_plate),
    ("3x1_editorial_wordmark", "3:1 Tech Wordmark (144x48)", 6, make_3x1_editorial_wordmark),
    ("16x9_cinematic_banner", "16:9 Wide Banner (160x90)", 6, make_16x9_cinematic_banner),
]


# ==============================================================================
# 8. SHOWCASE CONTACT SHEETS
# ==============================================================================

def _load_font(size):
    for candidate in ("consola.ttf", "arialbd.ttf", "arial.ttf", "DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _make_checkerboard(w, h, cell=8, c1=(203, 213, 225, 255), c2=(241, 245, 249, 255)):
    img = Image.new("RGBA", (w, h), c1)
    px = img.load()
    for y in range(h):
        cy = y // cell
        for x in range(w):
            if ((x // cell) + cy) & 1:
                px[x, y] = c2
    return img


def _paste_transparent_or_solid(sheet, im_scaled, x, y, is_transparent):
    if is_transparent:
        chk = _make_checkerboard(im_scaled.width, im_scaled.height, cell=8)
        chk.alpha_composite(im_scaled, (0, 0))
        sheet.alpha_composite(chk, (x, y))
    else:
        sheet.alpha_composite(im_scaled, (x, y))


def generate_showcases(rendered, render_custom_fn):
    font_title = _load_font(26)
    font_sub = _load_font(15)
    font_label = _load_font(15)
    font_small = _load_font(13)

    # 1) showcase_palettes.png: 5 Monolith Ink Black, White & Transparent themes
    pw, ph = 1600, 820
    sheet = Image.new("RGBA", (pw, ph), (10, 12, 17, 255))
    draw = ImageDraw.Draw(sheet)
    draw.text((36, 26), "ASTRA COMMUNITY — MONOLITH INK: BLACK, WHITE & TRANSPARENT", fill=(248, 250, 252, 255), font=font_title)
    draw.text((36, 62), "5 Monolith Ink Variations (Pixel-Art Sunflower + Smooth Anti-Aliased Vector Typography)", fill=(148, 163, 184, 255), font=font_sub)

    col_w = 296
    for idx, (pkey, pinfo) in enumerate(PALETTES.items()):
        x0 = 36 + idx * (col_w + 12)
        y0 = 104
        is_trans = (pinfo["bg0"] is None)
        draw.rounded_rectangle([x0, y0, x0 + col_w, ph - 28], radius=12, fill=(18, 21, 29, 255), outline=(45, 55, 72, 255), width=2)
        draw.text((x0 + 16, y0 + 14), pinfo["label"], fill=(248, 250, 252, 255), font=font_label)
        draw.text((x0 + 16, y0 + 36), pkey, fill=(148, 163, 184, 255), font=font_small)

        sw_keys = ["bg0", "pt0", "pt2", "pt3", "pt4", "dc1", "dc3", "st1", "st3", "ab1", "ab2"]
        for si, sk in enumerate(sw_keys):
            sx = x0 + 16 + si * 24
            col_rgba = hex_to_rgba(pinfo[sk])
            if col_rgba is None:
                chk_sw = _make_checkerboard(21, 16, cell=4)
                sheet.alpha_composite(chk_sw, (sx, y0 + 60))
                draw.rectangle([sx, y0 + 60, sx + 21, y0 + 76], outline=(100, 116, 139, 255))
            else:
                draw.rectangle([sx, y0 + 60, sx + 21, y0 + 76], fill=col_rgba, outline=(60, 70, 85, 255))

        im_bust = rendered[(pkey, "1x1_botanical_bust")].resize((192, 192), Image.Resampling.NEAREST)
        _paste_transparent_or_solid(sheet, im_bust, x0 + (col_w - 192) // 2, y0 + 92, is_trans)

        im_mono = rendered[(pkey, "1x1_abstract_monolith")].resize((192, 192), Image.Resampling.NEAREST)
        _paste_transparent_or_solid(sheet, im_mono, x0 + (col_w - 192) // 2, y0 + 300, is_trans)

        im_wm = render_custom_fn(pkey, "3x1_editorial_wordmark", DEFAULT_FONT_KEY, scale=2)
        _paste_transparent_or_solid(sheet, im_wm, x0 + (col_w - 288) // 2, y0 + 508, is_trans)
        draw.text((x0 + 16, y0 + 622), "64x64 Bust | 64x64 Monolith | 144x48", fill=(148, 163, 184, 255), font=font_small)

    sheet.save(os.path.join(ASSETS_DIR, "showcase_palettes.png"))

    # 2) showcase_ratios.png: Side-by-side Monolith Dark (Left) vs Pure White Ink (Right) across all 6 ratios
    rw, rh = 1600, 1020
    rsheet = Image.new("RGBA", (rw, rh), (10, 12, 17, 255))
    rdraw = ImageDraw.Draw(rsheet)
    rdraw.text((36, 26), "ASTRA COMMUNITY — ALL ASPECT RATIOS (DARK INK vs PURE WHITE INK)", fill=(248, 250, 252, 255), font=font_title)
    rdraw.text((36, 62), f"Pixel-Art Botanical Emblem paired with Smooth Vector Typography ({FONTS[DEFAULT_FONT_KEY]['label']})", fill=(148, 163, 184, 255), font=font_sub)

    for sidx, pkey in enumerate(["monolith_dark", "monolith_white"]):
        ox = 36 + sidx * 775
        pinfo = PALETTES[pkey]
        is_light = (pkey == "monolith_white")
        panel_fill = (241, 245, 249, 255) if is_light else (18, 21, 29, 255)
        panel_out = (203, 213, 225, 255) if is_light else (45, 55, 72, 255)
        hdr_col = (15, 23, 42, 255) if is_light else (248, 250, 252, 255)
        sub_col = (71, 85, 105, 255) if is_light else (148, 163, 184, 255)

        rdraw.rounded_rectangle([ox, 102, ox + 750, rh - 26], radius=14, fill=panel_fill, outline=panel_out, width=2)
        rdraw.text((ox + 20, 118), f"{pinfo['label']} — {pinfo['subtitle']}", fill=hdr_col, font=font_label)

        rdraw.text((ox + 20, 152), "1:1 Compact (48x48)", fill=sub_col, font=font_small)
        rsheet.alpha_composite(rendered[(pkey, "1x1_compact_emblem")].resize((144, 144), Image.Resampling.NEAREST), (ox + 20, 174))

        rdraw.text((ox + 188, 152), "1:1 Upright Bust (64x64)", fill=sub_col, font=font_small)
        rsheet.alpha_composite(rendered[(pkey, "1x1_botanical_bust")].resize((192, 192), Image.Resampling.NEAREST), (ox + 188, 174))

        rdraw.text((ox + 400, 152), "1:1 Monolith (64x64)", fill=sub_col, font=font_small)
        rsheet.alpha_composite(rendered[(pkey, "1x1_abstract_monolith")].resize((192, 192), Image.Resampling.NEAREST), (ox + 400, 174))

        rdraw.text((ox + 610, 152), "Avatar Crop", fill=sub_col, font=font_small)
        diam = 128
        im_src = rendered[(pkey, "1x1_botanical_bust")].resize((diam, diam), Image.Resampling.NEAREST)
        mask = Image.new("L", (diam, diam), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, diam - 1, diam - 1], fill=255)
        cimg = Image.new("RGBA", (diam, diam), (0, 0, 0, 0))
        cimg.paste(im_src, (0, 0), mask)
        rsheet.alpha_composite(cimg, (ox + 610, 174))

        rdraw.text((ox + 20, 388), "3:1 Tech Wordmark (144x48 @ 3x = 432x144)", fill=sub_col, font=font_small)
        rsheet.alpha_composite(render_custom_fn(pkey, "3x1_editorial_wordmark", DEFAULT_FONT_KEY, scale=3), (ox + 20, 410))

        rdraw.text((ox + 20, 580), "16:9 Wide Banner (160x90 @ 3x = 480x270)", fill=sub_col, font=font_small)
        rsheet.alpha_composite(render_custom_fn(pkey, "16x9_cinematic_banner", DEFAULT_FONT_KEY, scale=3), (ox + 20, 602))

        rdraw.text((ox + 516, 388), "4:5 Plate (72x90 @ 3x)", fill=sub_col, font=font_small)
        rsheet.alpha_composite(render_custom_fn(pkey, "4x5_botanical_plate", DEFAULT_FONT_KEY, scale=3), (ox + 516, 410))

    rsheet.save(os.path.join(ASSETS_DIR, "showcase_ratios.png"))

    # 3) showcase_variations.png: All 4 Aesthetic Vector Fonts across Dark Ink & Pure White Ink
    vw, vh = 1600, 980
    vsheet = Image.new("RGBA", (vw, vh), (10, 12, 17, 255))
    vdraw = ImageDraw.Draw(vsheet)
    vdraw.text((36, 24), "ASTRA COMMUNITY — 4 AESTHETIC VECTOR FONTS (NON-PIXEL · SIL OFL 1.1)", fill=(248, 250, 252, 255), font=font_title)
    vdraw.text((36, 58), "Puruzsuz Vektorel Tipografi (Telifsiz SIL OFL 1.1) — 3:1 Wordmark (432x144) & 4:5 Plate (144x180)", fill=(148, 163, 184, 255), font=font_sub)

    for ridx, (fkey, finfo) in enumerate(FONTS.items()):
        ry = 100 + ridx * 214
        vdraw.rounded_rectangle([36, ry, vw - 36, ry + 198], radius=12, fill=(18, 21, 29, 255), outline=(45, 55, 72, 255), width=2)
        vdraw.text((54, ry + 26), finfo["label"].upper(), fill=(248, 250, 252, 255), font=font_title)
        vdraw.text((54, ry + 66), finfo["subtitle"], fill=(203, 213, 225, 255), font=font_label)
        vdraw.text((54, ry + 96), f"Font: {finfo['inspiration']}", fill=(148, 163, 184, 255), font=font_small)
        vdraw.text((54, ry + 120), finfo["license"], fill=(100, 116, 139, 255), font=font_small)

        wm_dark = render_custom_fn("monolith_dark", "3x1_editorial_wordmark", fkey, scale=3)
        wm_light = render_custom_fn("monolith_white", "3x1_editorial_wordmark", fkey, scale=3)
        pl_dark = render_custom_fn("monolith_dark", "4x5_botanical_plate", fkey, scale=2)
        pl_light = render_custom_fn("monolith_white", "4x5_botanical_plate", fkey, scale=2)

        vsheet.alpha_composite(wm_dark, (365, ry + 27))
        vsheet.alpha_composite(wm_light, (812, ry + 27))
        vsheet.alpha_composite(pl_dark, (1262, ry + 9))
        vsheet.alpha_composite(pl_light, (1412, ry + 9))

    vsheet.save(os.path.join(ASSETS_DIR, "showcase_variations.png"))

    # 4) showcase_banners.png: 4x Natively Rendered (640x360) 16:9 Banners (4 themes x 4 vector fonts)
    bw, bh = 1380, 920
    bsheet = Image.new("RGBA", (bw, bh), (10, 12, 17, 255))
    bdraw = ImageDraw.Draw(bsheet)
    bdraw.text((36, 26), "ASTRA COMMUNITY — 16:9 BANNERS (PIXEL FLOWER + SMOOTH VECTOR TYPOGRAPHY)", fill=(248, 250, 252, 255), font=font_title)
    bdraw.text((36, 62), "640x360 Native Render — 4 Monolith Grounds paired with 4 Copyright-Free SIL OFL 1.1 Vector Fonts", fill=(148, 163, 184, 255), font=font_sub)

    banner_pairs = list(zip(["monolith_dark", "monolith_white", "pure_black", "paper_light"], FONTS.keys()))
    for idx, (pkey, fkey) in enumerate(banner_pairs):
        col = idx % 2
        row = idx // 2
        bx = 36 + col * 668
        by = 104 + row * 395
        bdraw.text(
            (bx, by),
            f"{PALETTES[pkey]['label']} + {FONTS[fkey]['label']} ({FONTS[fkey]['inspiration']})",
            fill=(226, 232, 240, 255),
            font=font_label,
        )
        im_ban = render_custom_fn(pkey, "16x9_cinematic_banner", fkey, scale=4)
        bsheet.alpha_composite(im_ban, (bx, by + 24))

    bsheet.save(os.path.join(ASSETS_DIR, "showcase_banners.png"))


# ==============================================================================
# 9. PIPELINE EXECUTION
# ==============================================================================

def clean_old_assets():
    for sub in ("svg", "png", "png_1x"):
        p = os.path.join(ASSETS_DIR, sub)
        if os.path.exists(p):
            shutil.rmtree(p)


def main():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    ensure_fonts_downloaded()
    clean_old_assets()

    rendered_1x = {}
    base_items = {}
    manifest = {
        "palettes": PALETTES,
        "fonts": FONTS,
        "default_palette": "monolith_dark",
        "default_font": DEFAULT_FONT_KEY,
        "variants": [],
    }

    for vkey, vlabel, scale, builder in VARIANTS:
        base_canvas, text_spec = builder()
        base_items[vkey] = (base_canvas, text_spec)
        manifest["variants"].append({
            "key": vkey,
            "label": vlabel,
            "width": base_canvas.w,
            "height": base_canvas.h,
            "default_scale": scale,
            "grid": base_canvas.grid,
            "text_spec": text_spec,
        })

    def render_custom(pkey, vkey, font_key, scale=1):
        base_c, tspec = base_items[vkey]
        pinfo = PALETTES[pkey]
        return render_canvas_to_image(base_c, pinfo, scale=scale, text_spec=tspec, font_key=font_key)

    for pkey, pinfo in PALETTES.items():
        svg_dir = os.path.join(ASSETS_DIR, "svg", pkey)
        png1x_dir = os.path.join(ASSETS_DIR, "png_1x", pkey)
        png_dir = os.path.join(ASSETS_DIR, "png", pkey)
        os.makedirs(svg_dir, exist_ok=True)
        os.makedirs(png1x_dir, exist_ok=True)
        os.makedirs(png_dir, exist_ok=True)

        for vkey, vlabel, scale, _ in VARIANTS:
            base_c, tspec = base_items[vkey]

            svg_str = render_canvas_to_svg(base_c, pinfo, text_spec=tspec, font_key=DEFAULT_FONT_KEY)
            with open(os.path.join(svg_dir, f"{vkey}.svg"), "w", encoding="utf-8") as f:
                f.write(svg_str)

            im1x = render_canvas_to_image(base_c, pinfo, scale=1, text_spec=tspec, font_key=DEFAULT_FONT_KEY)
            im1x.save(os.path.join(png1x_dir, f"{vkey}.png"))
            rendered_1x[(pkey, vkey)] = im1x

            im_scaled = render_canvas_to_image(base_c, pinfo, scale=scale, text_spec=tspec, font_key=DEFAULT_FONT_KEY)
            im_scaled.save(os.path.join(png_dir, f"{vkey}.png"))

    manifest_json = json.dumps(manifest)
    with open(os.path.join(ASSETS_DIR, "manifest.json"), "w", encoding="utf-8") as f:
        f.write(manifest_json)
    with open(os.path.join(ASSETS_DIR, "manifest.js"), "w", encoding="utf-8") as f:
        f.write(f"window.ASTRA_MANIFEST = {manifest_json};\n")

    generate_showcases(rendered_1x, render_custom)
    print(f"Generated {len(PALETTES) * len(VARIANTS)} Monolith Ink hybrid logos across {len(FONTS)} vector fonts and 4 showcase sheets in {ASSETS_DIR}")


if __name__ == "__main__":
    main()
