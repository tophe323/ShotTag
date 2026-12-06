"""Draws assets/shottag.ico: a photo with a tag on it, at every size Windows asks for.
Usage: python tools/make_icon.py"""
import struct
from pathlib import Path
from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF

SIZES = (256, 128, 64, 48, 32, 24, 16)
ROOT = Path(__file__).resolve().parents[1]


def draw(n):
    img = QImage(n, n, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = n / 256
    photo = QPainterPath()
    photo.addRoundedRect(QRectF(20 * s, 40 * s, 200 * s, 160 * s), 22 * s, 22 * s)
    p.fillPath(photo, QColor("#2f6fb3"))
    hills = QPolygonF([QPointF(36 * s, 184 * s), QPointF(100 * s, 104 * s), QPointF(140 * s, 150 * s),
                       QPointF(168 * s, 122 * s), QPointF(204 * s, 184 * s)])
    p.setBrush(QColor("#9fd3ff"))
    p.setPen(Qt.NoPen)
    p.drawPolygon(hills)
    p.setBrush(QColor("#ffd257"))
    p.drawEllipse(QPointF(170 * s, 80 * s), 18 * s, 18 * s)
    tag = QPolygonF([QPointF(150 * s, 150 * s), QPointF(206 * s, 150 * s), QPointF(244 * s, 188 * s),
                     QPointF(206 * s, 226 * s), QPointF(150 * s, 226 * s)])
    p.setBrush(QColor("#f26b3a"))
    p.setPen(QPen(QColor("white"), max(1.0, 6 * s)))
    p.drawPolygon(tag)
    p.setBrush(QColor("white"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(206 * s, 188 * s), 9 * s, 9 * s)
    p.end()
    return img


def png_bytes(img):
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def main():
    QGuiApplication([])
    pngs = [png_bytes(draw(n)) for n in SIZES]
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, data = b"", b""
    for n, png in zip(SIZES, pngs):
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    out = ROOT / "assets" / "shottag.ico"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(head + entries + data)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
