#!/usr/bin/env python3
"""Generate a 370x450 animated monochrome ASCII portrait SVG from assets/avatar_prepped.png.

Maps dark->light brightness directly to a calibrated density ramp on a dark terminal (#0d1117),
preserving facial proportions and recognizability without inverted-negative artifacts.
"""

from __future__ import annotations

import os
from pathlib import Path
from xml.sax.saxutils import escape
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
PREPPED_PATH = ROOT_DIR / "assets" / "avatar_prepped.png"
OUTPUT_SVG = ROOT_DIR / "assets" / "ascii_portrait.svg"
OUTPUT_STATIC_SVG = ROOT_DIR / "assets" / "ascii_portrait_static.svg"

# Dark -> light ramp for light text on dark background (0 = space, 255 = @)
ASCII_RAMP = " .:-=+*#%@"
COLS = 82
ROWS = 48


def image_to_ascii_rows(image_path: Path, cols: int = COLS, rows: int = ROWS) -> list[str]:
    img = Image.open(image_path).convert("L")
    resized = img.resize((cols, rows), Image.Resampling.LANCZOS)
    arr = np.array(resized, dtype=np.float32)

    # Gentle gamma curve so midtones (skin/beard/hair) separate cleanly
    norm = np.clip(arr / 255.0, 0.0, 1.0)
    gamma_adj = np.power(norm, 0.92)

    ramp_len = len(ASCII_RAMP) - 1
    indices = np.clip(np.round(gamma_adj * ramp_len), 0, ramp_len).astype(int)

    lines: list[str] = []
    for y in range(rows):
        lines.append("".join(ASCII_RAMP[idx] for idx in indices[y]))
    return lines


def render_ascii_svg(rows: list[str], static: bool = False) -> str:
    width = 370
    height = 450
    pad_x = 14
    pad_y = 38
    line_h = 8.4

    total_anim_s = 2.4
    row_step_s = total_anim_s / max(len(rows), 1)

    text_elements: list[str] = []
    for i, line in enumerate(rows):
        y = pad_y + i * line_h
        safe_line = escape(line)
        if static:
            text_elements.append(
                f'  <text x="{pad_x}" y="{y:.1f}" class="ascii-row" xml:space="preserve">{safe_line}</text>'
            )
        else:
            delay = i * row_step_s
            text_elements.append(
                f'  <text x="{pad_x}" y="{y:.1f}" class="ascii-row anim-row" style="animation-delay:{delay:.3f}s" xml:space="preserve">{safe_line}</text>'
            )

    anim_css = ""
    cursor_el = ""
    if not static:
        anim_css = f"""
    @keyframes revealRow {{
      0% {{ opacity: 0; }}
      100% {{ opacity: 1; }}
    }}
    @keyframes cursorScan {{
      0% {{ transform: translateY(0px); opacity: 1; }}
      96% {{ transform: translateY({(len(rows) - 1) * line_h:.1f}px); opacity: 1; }}
      100% {{ transform: translateY({(len(rows) - 1) * line_h:.1f}px); opacity: 0; }}
    }}
    .anim-row {{
      opacity: 0;
      animation: revealRow 0.08s linear forwards;
    }}
    .scan-cursor {{
      animation: cursorScan {total_anim_s:.2f}s steps({len(rows)}, end) forwards;
    }}
    @media (prefers-reduced-motion: reduce) {{
      .anim-row {{ opacity: 1 !important; animation: none !important; }}
      .scan-cursor {{ display: none !important; animation: none !important; }}
    }}"""
        cursor_el = (
            f'  <rect x="{pad_x}" y="{pad_y - 6.5:.1f}" width="5" height="7.5" rx="1" '
            f'fill="#39d353" class="scan-cursor"/>'
        )

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">SauravVenu Animated ASCII Portrait</title>
  <desc id="desc">Monochrome 82x48 ASCII art portrait of Saurav rendered row-by-row on a dark terminal.</desc>
  <style>
    .ascii-row {{
      font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 6.9px;
      fill: #e6edf3;
    }}
    .chrome-title {{
      font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 10px;
      fill: #8b949e;
    }}{anim_css}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" stroke-width="1"/>
  <circle cx="16" cy="14" r="3.8" fill="#ff5f56"/>
  <circle cx="29" cy="14" r="3.8" fill="#ffbd2e"/>
  <circle cx="42" cy="14" r="3.8" fill="#27c93f"/>
  <text x="{width / 2:.1f}" y="17" text-anchor="middle" class="chrome-title">portrait.ascii</text>
  <line x1="1" y1="24" x2="{width - 1}" y2="24" stroke="#21262d" stroke-width="1"/>
{chr(10).join(text_elements)}
{cursor_el}
</svg>
"""
    return svg


def main() -> None:
    if not PREPPED_PATH.exists():
        from prep_photo import prepare_photo
        prepare_photo()

    rows = image_to_ascii_rows(PREPPED_PATH)
    static_only = os.environ.get("STATIC", "0") == "1"

    OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    if static_only:
        OUTPUT_STATIC_SVG.write_text(render_ascii_svg(rows, static=True), encoding="utf-8")
        print(f"[make_ascii_svg] Wrote static ASCII portrait -> {OUTPUT_STATIC_SVG}")
    else:
        OUTPUT_SVG.write_text(render_ascii_svg(rows, static=False), encoding="utf-8")
        OUTPUT_STATIC_SVG.write_text(render_ascii_svg(rows, static=True), encoding="utf-8")
        print(f"[make_ascii_svg] Wrote animated & static ASCII portraits ({COLS}x{ROWS}) -> {OUTPUT_SVG.parent}")


if __name__ == "__main__":
    main()
