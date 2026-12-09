"""Composição dos quadros enviados às saídas."""
import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter


def to_image(frame):
    """numpy BGRA -> QImage (compartilha a memória; mantenha o array vivo)."""
    h, w = frame.shape[:2]
    return QImage(frame.data, w, h, w * 4, QImage.Format_ARGB32)


def to_array(image):
    image = image.convertToFormat(QImage.Format_ARGB32)
    data = np.frombuffer(image.constBits(), np.uint8)
    return data.reshape(image.height(), image.width(), 4).copy()


def key_background(frame, rect, tolerance=12, softness=40):
    """Torna transparente a cor de fundo, amostrada no canto do slide."""
    x, y = int(rect[0]) + 2, int(rect[1]) + 2
    corner = frame[y, x]
    if corner[3] == 0:  # o PDF já tem fundo transparente
        return frame
    diff = np.abs(frame[..., :3].astype(np.int16) - corner[:3].astype(np.int16)).max(axis=2)
    ramp = np.clip((diff - tolerance) * 255 // softness, 0, 255).astype(np.uint8)
    out = frame.copy()
    out[..., 3] = np.minimum(frame[..., 3], ramp)
    return out


def overlay(frame, video=None, video_rect=None, pointer=None, content=None):
    """Desenha vídeo e apontador laser sobre uma cópia do slide."""
    if video is None and pointer is None:
        return frame
    out = frame.copy()
    canvas = to_image(out)  # precisa viver até painter.end()
    painter = QPainter(canvas)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    cx, cy, cw, ch = content
    if video is not None:
        x, y, w, h = video_rect
        box = QRectF(cx + x * cw, cy + y * ch, w * cw, h * ch)
        size = video.size().scaled(box.size().toSize(), Qt.KeepAspectRatio)
        target = QRectF(box.center().x() - size.width() / 2,
                        box.center().y() - size.height() / 2, size.width(), size.height())
        painter.drawImage(target, video)
    if pointer is not None:
        painter.setPen(Qt.NoPen)
        for radius, alpha in ((22, 70), (11, 255)):
            painter.setBrush(QColor(255, 30, 30, alpha))
            px, py = cx + pointer[0] * cw, cy + pointer[1] * ch
            painter.drawEllipse(QRectF(px - radius, py - radius, radius * 2, radius * 2))
    painter.end()
    return out


def presenter_view(current, upcoming, notes, notes_image, position, elapsed, remaining, clock):
    """Tela do apresentador em 1920x1080 para a saída NDI."""
    image = QImage(1920, 1080, QImage.Format_ARGB32)
    image.fill(QColor("#101215"))
    p = QPainter(image)
    p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)

    def text(rect, value, size, color="#f2f2f2", flags=Qt.AlignLeft | Qt.AlignVCenter, bold=False):
        font = QFont("Arial")
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(rect, int(flags), value)

    text(QRectF(40, 20, 600, 40), "ATUAL", 30, "#8a9099")
    p.drawImage(QRectF(40, 70, 1200, 675), to_image(current))
    text(QRectF(1280, 20, 600, 40), "PRÓXIMO", 30, "#8a9099")
    next_box = QRectF(1280, 70, 600, 337.5)
    if upcoming is not None:
        p.drawImage(next_box, to_image(upcoming))
    else:
        text(next_box, "Fim da apresentação", 36, "#8a9099", Qt.AlignCenter)

    notes_box = QRectF(1280, 440, 600, 610)
    if notes_image is not None:
        p.drawImage(QRectF(1280, 440, 600, 337.5), to_image(notes_image))
    else:
        text(notes_box, notes or "Sem notas neste slide", 32,
             "#f2f2f2" if notes else "#8a9099", Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)

    text(QRectF(40, 790, 700, 180), elapsed, 150, bold=True)
    text(QRectF(40, 980, 700, 60), remaining, 48,
         "#ff6b6b" if remaining.startswith("-") else "#8ad18a")
    text(QRectF(740, 800, 500, 90), clock, 70, "#c9ced6", Qt.AlignRight | Qt.AlignVCenter)
    text(QRectF(740, 900, 500, 90), position, 70, "#c9ced6", Qt.AlignRight | Qt.AlignVCenter)
    p.end()
    return to_array(image)
