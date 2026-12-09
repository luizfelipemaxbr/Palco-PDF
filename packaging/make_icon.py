"""Gera o ícone a partir de palco/assets/logo.png ou do desenho padrão."""
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from palco import theme

app = QGuiApplication([])
out = Path(__file__).parent
suffix = "icns" if sys.platform == "darwin" else "ico"
if not theme.logo(256).save(str(out / f"icon.{suffix}")):
    sys.exit("falha ao gravar o ícone")
