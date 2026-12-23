"""Export the Gesture Studio logo (assets/logo.png) to icon files.

Usage:  .\\.venv\\Scripts\\python.exe tools\\export_icon.py
Writes assets/gesture-studio.ico (16-256 px) and PNGs (16-512 px).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LOGO = ASSETS / "logo.png"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
PNG_SIZES = (16, 32, 48, 64, 128, 256, 512)


def main() -> None:
    logo = Image.open(LOGO).convert("RGBA")
    images = {s: logo.resize((s, s), Image.LANCZOS) for s in sorted(set(ICO_SIZES) | set(PNG_SIZES))}
    for s in PNG_SIZES:
        images[s].save(ASSETS / f"gesture-studio-{s}.png")
    images[256].save(ASSETS / "gesture-studio.ico", sizes=[(s, s) for s in ICO_SIZES],
                     append_images=[images[s] for s in ICO_SIZES if s != 256])
    print(f"Icon written to {ASSETS}")


if __name__ == "__main__":
    main()
