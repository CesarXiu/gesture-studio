"""Export the Gesture Studio lion icon (drawn by code in ui/common.py) to files.

Usage:  .\\.venv\\Scripts\\python.exe tools\\export_icon.py
Writes assets/gesture-studio.ico (16-256 px) and PNGs (16-512 px).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gesture_studio.ui.common import draw_lion  # noqa: E402

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
PNG_SIZES = (16, 32, 48, 64, 128, 256, 512)


def render(size: int) -> Image.Image:
    img = QImage(size, size, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    draw_lion(p, size)
    p.end()
    return Image.frombytes("RGBA", (size, size), bytes(img.constBits()), "raw", "RGBA", img.bytesPerLine())


def main() -> None:
    QApplication.instance() or QApplication([])
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    images = {s: render(s) for s in sorted(set(ICO_SIZES) | set(PNG_SIZES))}
    for s in PNG_SIZES:
        images[s].save(out / f"gesture-studio-{s}.png")
    images[256].save(out / "gesture-studio.ico", sizes=[(s, s) for s in ICO_SIZES],
                     append_images=[images[s] for s in ICO_SIZES if s != 256])
    print(f"Icon written to {out}")


if __name__ == "__main__":
    main()
