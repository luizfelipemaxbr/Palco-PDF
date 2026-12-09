"""Cores, ícones e estilo da interface."""
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer

RED = "#A81616"
LOGO_FILE = Path(__file__).parent / "assets" / "logo.png"

ICONS = {
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "screen": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M12 16v4M8 20h8"/>',
    "phone": '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
    "sliders": ('<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/>'
                '<circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>'),
}


def icon(name, color="#f2f4f7"):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="2" stroke-linecap="round" '
           f'stroke-linejoin="round">{ICONS[name]}</svg>')
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return QIcon(pixmap)


def draw_logo(device, size):
    """Ícone padrão (usado enquanto não houver assets/logo.png)."""
    p = QPainter(device)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(RED))
    p.drawRoundedRect(0, 0, size, size, size / 4, size / 4)
    p.setBrush(QColor("white"))
    s = size / 28
    p.drawPolygon(QPolygonF([QPointF(11 * s, 8 * s), QPointF(11 * s, 20 * s),
                             QPointF(20 * s, 14 * s)]))
    p.end()


def logo(size):
    if LOGO_FILE.exists():
        return QPixmap(str(LOGO_FILE)).scaled(size, size, Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    draw_logo(pixmap, size)
    return pixmap


STYLE = """
QWidget { background: #0f1115; color: #f2f4f7; font-size: 14px; }
QLabel { background: transparent; }
QFrame#topbar { background: #181b21; border-bottom: 1px solid #2a2f38; }
QFrame#topbar QLabel { background: transparent; }
QFrame#card { background: #181b21; border: 1px solid #2a2f38; border-radius: 12px; }
QFrame#card QLabel { border: 0; }
QFrame#drop { background: #181b21; border: 2px dashed #3a414d; border-radius: 16px; }
QFrame#drop QLabel { border: 0; }
QLabel#muted { color: #9aa4b2; }
QLabel#section { color: #9aa4b2; font-size: 13px; font-weight: 600; }
QLabel#brand { font-size: 16px; font-weight: 700; }
QLabel#title { font-size: 34px; font-weight: 700; }
QLabel#timer { font-size: 44px; font-weight: 700; }
QLabel#remaining { color: #7dd58f; font-size: 13px; }
QLabel#remaining[late="true"] { color: #ff8a80; }
QLabel#badge { background: #2a2f38; border-radius: 6px; padding: 4px 12px;
               font-size: 12px; font-weight: 700; }
QLabel#badge[state="air"] { background: #d92d20; color: white; }
QLabel#badge[state="frozen"] { background: #f2b134; color: #16181d; }
QPushButton { background: #181b21; border: 1px solid #3a414d; border-radius: 10px;
              padding: 0 14px; min-height: 42px; }
QPushButton:hover { background: #232830; }
QPushButton:pressed { background: #2a2f38; }
QPushButton:checked { background: #f2f4f7; color: #16181d; font-weight: 700; }
QPushButton#primary { background: #A81616; border: 0; color: white; font-weight: 700; }
QPushButton#primary:hover { background: #bd1d1d; }
QPushButton#primary:pressed { background: #8c1111; }
QPushButton#big { min-height: 58px; font-size: 15px; }
QPushButton#bigPrimary { min-height: 60px; font-size: 18px; font-weight: 700;
                         background: #A81616; border: 0; color: white; }
QPushButton#bigPrimary:hover { background: #bd1d1d; }
QPushButton#bigPrimary:pressed { background: #8c1111; }
QPushButton#ndi:checked { background: #12291b; border: 1px solid #2e7d46; color: #9be3ae; }
QPushButton#recent { text-align: left; background: transparent; border-color: #2a2f38; }
QPushButton#recent:hover { background: #181b21; }
QPlainTextEdit { background: transparent; border: 0; font-size: 16px; }
QMenu { background: #181b21; border: 1px solid #3a414d; padding: 6px; }
QMenu::item { padding: 7px 28px 7px 24px; }
QMenu::item:selected { background: #A81616; color: white; }
QSplitter::handle { background: transparent; }
"""
