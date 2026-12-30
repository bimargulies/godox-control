"""Draw the app icon (a video light) to src/godox_control/gui/icon.png.

Run from the repo root after `uv sync --extra gui`:  uv run python scripts/draw-icon.py
The PNG is checked in; rerun this only to change the design.
"""

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

SIZE = 1024
OUT = Path(__file__).resolve().parent.parent / "src/godox_control/gui/icon.png"


def draw(p: QPainter) -> None:
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # macOS-style rounded square with margin, dark blue background.
    tile = QRectF(100, 100, 824, 824)
    bg = QLinearGradient(tile.topLeft(), tile.bottomLeft())
    bg.setColorAt(0, QColor("#2b3a55"))
    bg.setColorAt(1, QColor("#10172a"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(tile, 185, 185)

    # Glow behind the lamp head.
    cx, cy = 512.0, 430.0
    glow = QRadialGradient(QPointF(cx, cy), 330)
    glow.setColorAt(0, QColor(255, 240, 200, 170))
    glow.setColorAt(1, QColor(255, 240, 200, 0))
    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(tile, 185, 185)
    p.setClipPath(clip)
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), 330, 330)
    p.restore()

    # Reflector shade: a truncated cone, widening downward.
    shade = QPainterPath()
    shade.moveTo(cx - 165, cy - 215)
    shade.lineTo(cx + 165, cy - 215)
    shade.lineTo(cx + 250, cy + 60)
    shade.lineTo(cx - 250, cy + 60)
    shade.closeSubpath()
    shade_grad = QLinearGradient(cx - 250, cy - 215, cx + 250, cy + 60)
    shade_grad.setColorAt(0, QColor("#3a4150"))
    shade_grad.setColorAt(0.5, QColor("#5a6478"))
    shade_grad.setColorAt(1, QColor("#2a3140"))
    p.setBrush(shade_grad)
    p.setPen(QPen(QColor("#1a2030"), 10))
    p.drawPath(shade)

    # Fresnel ring: a lighter inner band.
    ring = QPainterPath()
    ring.moveTo(cx - 140, cy - 195)
    ring.lineTo(cx + 140, cy - 195)
    ring.lineTo(cx + 200, cy + 30)
    ring.lineTo(cx - 200, cy + 30)
    ring.closeSubpath()
    ring_grad = QLinearGradient(cx - 200, cy - 195, cx + 200, cy + 30)
    ring_grad.setColorAt(0, QColor("#fff3d0"))
    ring_grad.setColorAt(0.5, QColor("#ffe49a"))
    ring_grad.setColorAt(1, QColor("#ffd166"))
    p.setBrush(ring_grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawPath(ring)

    # The light source: a warm disc at the shade's bottom.
    disc = QRectF(cx - 150, cy + 55, 300, 34)
    disc_grad = QRadialGradient(QPointF(cx, cy + 70), 180)
    disc_grad.setColorAt(0, QColor("#fff8e0"))
    disc_grad.setColorAt(0.6, QColor("#ffe9b0"))
    disc_grad.setColorAt(1, QColor("#f5b52e"))
    p.setBrush(disc_grad)
    p.setPen(QPen(QColor("#c98f1e"), 6))
    p.drawRoundedRect(disc, 17, 17)

    # Stand neck: a short trapezoid.
    neck = QPainterPath()
    neck.moveTo(cx - 55, cy + 100)
    neck.lineTo(cx + 55, cy + 100)
    neck.lineTo(cx + 40, cy + 220)
    neck.lineTo(cx - 40, cy + 220)
    neck.closeSubpath()
    p.setBrush(QColor("#3a4150"))
    p.setPen(QPen(QColor("#1a2030"), 8))
    p.drawPath(neck)

    # Stand base: a wide rounded bar.
    base = QRectF(cx - 150, cy + 220, 300, 44)
    base_grad = QLinearGradient(base.topLeft(), base.bottomLeft())
    base_grad.setColorAt(0, QColor("#5a6478"))
    base_grad.setColorAt(1, QColor("#2a3140"))
    p.setBrush(base_grad)
    p.setPen(QPen(QColor("#1a2030"), 8))
    p.drawRoundedRect(base, 22, 22)


def main() -> None:
    app = QGuiApplication(sys.argv)  # noqa: F841 - QPainter needs a Gui application for fonts/pens
    img = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    draw(p)
    p.end()
    img.save(str(OUT))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
