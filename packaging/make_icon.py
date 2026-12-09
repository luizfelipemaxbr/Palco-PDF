"""Desenha o ícone (evita guardar binários no repositório)."""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPolygonF

app = QGuiApplication([])
image = QImage(256, 256, QImage.Format_ARGB32)
image.fill(Qt.transparent)
p = QPainter(image)
p.setRenderHint(QPainter.Antialiasing)
p.setPen(Qt.NoPen)
p.setBrush(QColor("#2f6fed"))
p.drawRoundedRect(8, 8, 240, 240, 48, 48)
p.setBrush(QColor("white"))
p.drawPolygon(QPolygonF([QPointF(92, 68), QPointF(92, 188), QPointF(192, 128)]))
p.end()
out = Path(__file__).parent
suffix = "icns" if sys.platform == "darwin" else "ico"
if not image.save(str(out / f"icon.{suffix}")):
    sys.exit("falha ao gravar o ícone")
