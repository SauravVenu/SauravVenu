#!/usr/bin/env python3
"""Generate a 490x450 Neofetch-style terminal developer information card SVG.

Displays only confirmed details for SauravVenu (no unverified projects or invented claims).
Supports STATIC=1 for static fallback generation.
"""

from __future__ import annotations

import os
from pathlib import Path
from xml.sax.saxutils import escape

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_SVG = ROOT_DIR / "assets" / "info_card.svg"
OUTPUT_STATIC_SVG = ROOT_DIR / "assets" / "info_card_static.svg"

INFO_LINES: list[tuple[str, str, str]] = [
    ("header", "SauravVenu@github", ""),
    ("divider", "─────────────────────────────────────────────", ""),
    ("kv", "Role", "AI/ML & Full-Stack Developer"),
    ("kv", "Education", "B.Tech CSE (AI & ML), SRM IST"),
    ("kv", "Graduation", "Expected 2028"),
    ("kv", "Location", "Kerala, India"),
    ("spacer", "", ""),
    ("section", "TECH STACK", ""),
    ("kv", "Languages", "Python, C++, JavaScript, TypeScript"),
    ("kv", "Web", "React, Next.js, FastAPI"),
    ("kv", "AI / ML", "PyTorch, TensorFlow, OpenCV"),
    ("kv", "Data / Ops", "PostgreSQL, Supabase, Firebase, Git, Docker"),
    ("spacer", "", ""),
    ("section", "FEATURED PROJECTS", ""),
    ("kv", "RetinaGuard", "Explainable diabetic retinopathy screening"),
    ("kv", "CareerLens", "AI career discovery & mentorship"),
    ("kv", "NeuroAssist", "AI stroke triage & CT classification"),
    ("kv", "KRISHISEV", "Crop disease detection (CV & ML)"),
    ("kv", "AgendaCraft", "AI-powered meeting agenda generator"),
]

PALETTE_SWATCHES = [
    "#161b22", "#f85149", "#39d353", "#d29922",
    "#58a6ff", "#bc8cff", "#39c5cf", "#e6edf3",
]


def render_info_card_svg(static: bool = False) -> str:
    width = 490
    height = 450
    pad_x = 22
    start_y = 48
    line_h = 19.2

    row_elements: list[str] = []
    anim_index = 0

    for kind, key, val in INFO_LINES:
        y = start_y + anim_index * line_h
        delay = anim_index * 0.07
        cls = "line" if static else "line anim-line"
        style_attr = "" if static else f' style="animation-delay:{delay:.2f}s"'

        if kind == "header":
            row_elements.append(
                f'  <text x="{pad_x}" y="{y:.1f}" class="{cls} header"{style_attr}>{escape(key)}</text>'
            )
        elif kind == "divider":
            row_elements.append(
                f'  <text x="{pad_x}" y="{y:.1f}" class="{cls} muted"{style_attr}>{escape(key)}</text>'
            )
        elif kind == "section":
            row_elements.append(
                f'  <text x="{pad_x}" y="{y:.1f}" class="{cls} section"{style_attr}>{escape(key)}</text>'
            )
        elif kind == "kv":
            row_elements.append(
                f'  <text x="{pad_x}" y="{y:.1f}" class="{cls}"{style_attr}>'
                f'<tspan class="key">{escape(key)}:</tspan> '
                f'<tspan class="val">{escape(val)}</tspan></text>'
            )
        anim_index += 1

    swatch_y = height - 30
    swatch_rects = [
        f'  <rect x="{pad_x + i * 24}" y="{swatch_y}" width="20" height="12" rx="2" fill="{c}" stroke="#30363d" stroke-width="0.6"/>'
        for i, c in enumerate(PALETTE_SWATCHES)
    ]

    anim_css = ""
    if not static:
        anim_css = """
    @keyframes fadeInLine {
      0% { opacity: 0; transform: translateY(3px); }
      100% { opacity: 1; transform: translateY(0); }
    }
    .anim-line {
      opacity: 0;
      animation: fadeInLine 0.35s ease-out forwards;
    }
    @media (prefers-reduced-motion: reduce) {
      .anim-line { opacity: 1 !important; transform: none !important; animation: none !important; }
    }"""

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">SauravVenu Neofetch Developer Info Card</title>
  <desc id="desc">Neofetch-style developer information card for SauravVenu: AI/ML and Full-Stack Developer, B.Tech CSE (AI &amp; ML) at SRM Institute of Science and Technology, tech stack, RetinaGuard, and CareerLens.</desc>
  <style>
    .line {{
      font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 11.4px;
    }}
    .header {{ fill: #39d353; font-weight: 700; font-size: 13.5px; }}
    .section {{ fill: #58a6ff; font-weight: 700; font-size: 11px; letter-spacing: 0.8px; }}
    .key {{ fill: #39d353; font-weight: 700; }}
    .val {{ fill: #e6edf3; }}
    .muted {{ fill: #6e7681; }}
    .link {{ fill: #58a6ff; font-size: 10.2px; }}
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
  <text x="{width / 2:.1f}" y="17" text-anchor="middle" class="chrome-title">neofetch --user SauravVenu</text>
  <line x1="1" y1="24" x2="{width - 1}" y2="24" stroke="#21262d" stroke-width="1"/>
{chr(10).join(row_elements)}
{chr(10).join(swatch_rects)}
</svg>
"""
    return svg


def main() -> None:
    static_only = os.environ.get("STATIC", "0") == "1"
    OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    if static_only:
        OUTPUT_STATIC_SVG.write_text(render_info_card_svg(static=True), encoding="utf-8")
        print(f"[make_info_card] Wrote static info card -> {OUTPUT_STATIC_SVG}")
    else:
        OUTPUT_SVG.write_text(render_info_card_svg(static=False), encoding="utf-8")
        OUTPUT_STATIC_SVG.write_text(render_info_card_svg(static=True), encoding="utf-8")
        print(f"[make_info_card] Wrote animated & static info cards (490x450) -> {OUTPUT_SVG.parent}")


if __name__ == "__main__":
    main()
