#!/usr/bin/env python3
"""Generate PhantomShade multi-size Windows icon (`desktop-win/assets/icon.ico`).

Usage:
    python desktop-win/scripts/make_icons.py

Draws the PhantomShade brand ghost emblem at 512x512 with supersampling and
writes a multi-resolution `.ico` containing 16, 24, 32, 48, 64, 128, and 256 px
frames, plus `icon.png` (256x256) for documentation/UI reference.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

# Brand colors
BG_COLOR = (15, 23, 42, 255)        # slate-900
BORDER_COLOR = (139, 92, 246, 255)  # violet-500
GHOST_COLOR = (167, 139, 250, 255)  # violet-400
GHOST_HIGHLIGHT = (196, 181, 253, 255)  # violet-300
EYE_COLOR = (15, 23, 42, 255)
GLOW_COLOR = (34, 211, 238, 255)    # cyan-400 accent dot


def render_ghost_icon(size: int = 512) -> Image.Image:
    """Render the PhantomShade brand ghost emblem at `size x size` RGBA."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    s = size / 512.0
    # Rounded square dark badge
    pad = int(20 * s)
    radius = int(112 * s)
    d.rounded_rectangle(
        (pad, pad, size - pad, size - pad),
        radius=radius,
        fill=BG_COLOR,
        outline=BORDER_COLOR,
        width=max(2, int(14 * s)),
    )

    # Ghost body: rounded head + torso + wavy bottom scallops
    left = int(124 * s)
    right = int(388 * s)
    top = int(96 * s)
    mid = int(248 * s)
    bottom = int(386 * s)
    wave_peak = int(346 * s)
    wave_bot = int(414 * s)

    d.ellipse((left, top, right, top + (right - left)), fill=GHOST_COLOR)
    d.rectangle((left, mid, right, bottom), fill=GHOST_COLOR)

    # 3-wave scalloped hem
    step = (right - left) / 6.0
    poly = [
        (left, bottom),
        (left, wave_bot),
        (int(left + step * 1), wave_peak),
        (int(left + step * 2), wave_bot),
        (int(left + step * 3), wave_peak),
        (int(left + step * 4), wave_bot),
        (int(left + step * 5), wave_peak),
        (right, wave_bot),
        (right, bottom),
    ]
    d.polygon(poly, fill=GHOST_COLOR)

    # Subtle top-left highlight arc on head
    d.ellipse(
        (int(156 * s), int(122 * s), int(218 * s), int(162 * s)),
        fill=GHOST_HIGHLIGHT,
    )

    # Expressive eyes
    eye_r = int(22 * s)
    eye_y = int(236 * s)
    left_eye_x = int(204 * s)
    right_eye_x = int(308 * s)
    d.ellipse((left_eye_x - eye_r, eye_y - eye_r, left_eye_x + eye_r, eye_y + eye_r), fill=EYE_COLOR)
    d.ellipse((right_eye_x - eye_r, eye_y - eye_r, right_eye_x + eye_r, eye_y + eye_r), fill=EYE_COLOR)

    # Tiny cyan specular sparkle in eyes
    sp_r = max(2, int(6 * s))
    d.ellipse((left_eye_x - eye_r // 2, eye_y - eye_r // 2, left_eye_x - eye_r // 2 + sp_r * 2, eye_y - eye_r // 2 + sp_r * 2), fill=GLOW_COLOR)
    d.ellipse((right_eye_x - eye_r // 2, eye_y - eye_r // 2, right_eye_x - eye_r // 2 + sp_r * 2, eye_y - eye_r // 2 + sp_r * 2), fill=GLOW_COLOR)

    return img


def generate_icons(assets_dir: Path | None = None) -> tuple[Path, Path]:
    if assets_dir is None:
        assets_dir = Path(__file__).resolve().parent.parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    master = render_ghost_icon(512)
    ico_path = assets_dir / "icon.ico"
    png_path = assets_dir / "icon.png"

    master.save(ico_path, format="ICO", sizes=ICO_SIZES)
    master.resize((256, 256), Image.Resampling.LANCZOS).save(png_path, format="PNG")
    return ico_path, png_path


def main() -> None:
    ico_path, png_path = generate_icons()
    print(f"Generated {ico_path} ({ico_path.stat().st_size} bytes)")
    print(f"Generated {png_path} ({png_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
