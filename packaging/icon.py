"""Compile the existing vector mark into the Windows icon container."""

from io import BytesIO
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice, QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

assets = Path(__file__).resolve().parents[1] / "src/reverse/ui/assets"
mark = QSvgRenderer((assets / "logo.svg").read_bytes().replace(b"#a8b7cb", b"#00ddf5"))
assert mark.isValid()
image = QImage(256, 256, QImage.Format_ARGB32)
image.fill(0)
p = QPainter(image)
p.setRenderHint(QPainter.Antialiasing)
p.setBrush(QColor("#0b1120"))
p.drawRoundedRect(QRectF(2, 2, 252, 252), 51, 51)
mark.render(p, QRectF(20, 20, 216, 216))
p.end()
buf = QBuffer()
buf.open(QIODevice.WriteOnly)
assert image.save(buf, "PNG")
Image.open(BytesIO(buf.data().data())).save(
    assets / "reverse.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
)
