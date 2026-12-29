#!/usr/bin/env python3
"""Prepare profile/avatar.png for high-clarity monochrome ASCII art on a dark terminal.

Steps:
1. Tightly crop head-and-shoulders region preserving facial proportions.
2. Remove background using optional `rembg` or OpenCV GrabCut, compositing onto pure black
   so the dark terminal background remains clean and noise-free.
3. Apply edge-preserving bilateral denoising + CLAHE contrast enhancement.
4. Save grayscale result to assets/avatar_prepped.png (never modifies profile/avatar.png).
"""

from __future__ import annotations

import os
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT_DIR / "profile" / "avatar.png"
DEFAULT_OUTPUT = ROOT_DIR / "assets" / "avatar_prepped.png"


def _remove_bg_rembg(pil_img: Image.Image) -> Image.Image | None:
    try:
        from rembg import remove  # type: ignore
    except ImportError:
        return None
    return remove(pil_img)


def _extract_foreground_mask(rgb: np.ndarray) -> np.ndarray:
    """Extract foreground alpha mask [0..1] using OpenCV GrabCut."""
    h, w = rgb.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    bgd_model = np.zeros((1, 65), np.float64)
    fgd_model = np.zeros((1, 65), np.float64)

    rect = (int(w * 0.10), int(h * 0.05), int(w * 0.80), int(h * 0.93))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    cv2.grabCut(bgr, mask, rect, bgd_model, fgd_model, 6, cv2.GC_INIT_WITH_RECT)

    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 1.0, 0.0).astype(np.float32)
    # Morphological close to fill small holes in hair/beard, then gentle feather
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, kernel)
    fg = cv2.GaussianBlur(fg, (7, 7), 0)
    return fg


def prepare_photo(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    use_bg_removal: bool = True,
) -> Path:
    if not input_path.exists():
        raise FileNotFoundError(f"Source avatar not found: {input_path}")

    img = Image.open(input_path).convert("RGB")
    w, h = img.size

    # Tight head-and-shoulders crop so facial features have maximum ASCII resolution
    left = int(w * 0.22)
    right = int(w * 0.78)
    top = int(h * 0.22)
    bottom = int(h * 0.64)
    cropped = img.crop((left, top, right, bottom))
    cropped.thumbnail((640, 640), Image.Resampling.LANCZOS)

    rgb = np.array(cropped)
    fg_mask = np.ones(rgb.shape[:2], dtype=np.float32)

    if use_bg_removal:
        rembg_out = _remove_bg_rembg(cropped)
        if rembg_out is not None:
            rgba = np.array(rembg_out.convert("RGBA"))
            fg_mask = rgba[:, :, 3].astype(np.float32) / 255.0
            rgb = rgba[:, :, :3]
        else:
            fg_mask = _extract_foreground_mask(rgb)

    # Convert to grayscale and denoise while keeping facial edges sharp
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    smooth = cv2.bilateralFilter(gray, d=7, sigmaColor=45, sigmaSpace=45)

    # Apply CLAHE for clear facial structure (eyes, brows, nose, beard)
    clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
    enhanced = clahe.apply(smooth).astype(np.float32)

    # Composite subject onto pure black (0) so dark terminal background is clean
    composited = enhanced * fg_mask
    # Suppress faint background noise below threshold
    composited[fg_mask < 0.15] = 0.0

    result = np.clip(composited, 0, 255).astype(np.uint8)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(result).save(output_path)
    return output_path


if __name__ == "__main__":
    skip_bg = os.environ.get("SKIP_BG_REMOVAL", "0") == "1"
    out = prepare_photo(use_bg_removal=not skip_bg)
    print(f"[prep_photo] Prepared portrait saved to {out}")
