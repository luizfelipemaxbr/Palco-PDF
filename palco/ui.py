"""Janela do operador e ligação entre documento, mídia, NDI e controle remoto."""
import sys
import time
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QIcon, QKeySequence, QPainter
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from . import APP_NAME, VENDOR, VENDOR_ABOUT, VENDOR_SITE, __version__, render, theme
from .document import Deck
from .media import Media
from .ndi_out import OUTPUTS, NdiOutputs
from .remote import Remote

NDI_CREDIT = ('<a style="color:#8db4ff" href="https://ndi.video">ndi.video</a> · '
              'NDI® is a registered trademark of Vizrt NDI AB')
OUTPUT_LABELS = {
    "program": "Programa (slide limpo, com áudio)",
    "alpha": "Programa Alfa (fundo transparente)",
    "next": "Próximo slide",
    "presenter": "Tela do apresentador",
}
FILE_FILTER = "Apresentações (*.pdf *.pptx *.ppsx *.ppt *.odp)"


def clock_text(seconds):
    sign, seconds = ("-" if seconds < 0 else ""), int(abs(seconds))
    return f"{sign}{seconds // 3600:d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


class SlideView(QWidget):
    """Mostra um quadro mantendo a proporção; arrastar o mouse = apontador."""
    pointer = Signal(object)

    def __init__(self, interactive=False):
        super().__init__()
        self.frame = None
        self.interactive = interactive
        self.content = None  # área do slide dentro do quadro
        self.setMinimumSize(240, 135)

    def show_frame(self, frame, content=None):
        self.frame, self.content = frame, content
        self.update()

    def target(self):
        h, w = self.frame.shape[:2]
        scale = min(self.width() / w, self.height() / h)
        return QRectF((self.width() - w * scale) / 2, (self.height() - h * scale) / 2,
                      w * scale, h * scale)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("black"))
        if self.frame is not None:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(self.target(), render.to_image(self.frame))

    def mousePressEvent(self, event):
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if not (self.interactive and self.frame is not None and self.content):
            return
        box, (cx, cy, cw, ch) = self.target(), self.content
        scale = box.width() / self.frame.shape[1]
        x = ((event.position().x() - box.x()) / scale - cx) / cw
        y = ((event.position().y() - box.y()) / scale - cy) / ch
        self.pointer.emit((x, y) if 0 <= x <= 1 and 0 <= y <= 1 else None)

    def mouseReleaseEvent(self, _):
        if self.interactive:
            self.pointer.emit(None)


def label(text="", name=None, **props):
    widget = QLabel(text, **props)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, slot, name=None, icon=None, checkable=False):
    widget = QPushButton(text)
    if name:
        widget.setObjectName(name)
    if icon:
        widget.setIcon(theme.icon(icon, "#ffffff" if name == "primary" else "#f2f4f7"))
    widget.setCheckable(checkable)
    widget.setFocusPolicy(Qt.NoFocus)  # espaço/enter continuam passando slides
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(lambda _=False: slot())
    return widget


def frame(name):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def restyle(widget, **props):
    """Reaplica o estilo quando uma propriedade usada no QSS muda."""
    if any(widget.property(k) != v for k, v in props.items()):
        for key, value in props.items():
            widget.setProperty(key, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class NdiDialog(QDialog):
    def __init__(self, settings, parent):
        super().__init__(parent)
        self.setWindowTitle("Saídas NDI®")
        layout = QVBoxLayout(self)
        enabled = settings.value("ndi/enabled", list(OUTPUTS))
        self.boxes = {}
        for key, label in OUTPUT_LABELS.items():
            box = self.boxes[key] = QCheckBox(label)
            box.setChecked(key in enabled)
            layout.addWidget(box)
        layout.addWidget(QLabel("Resolução"))
        self.resolution = QComboBox()
        self.resolution.addItems(["1920x1080", "1280x720"])
        self.resolution.setCurrentText(settings.value("ndi/resolution", "1920x1080"))
        layout.addWidget(self.resolution)
        self.key = QCheckBox("Alfa: remover a cor de fundo do slide")
        self.key.setChecked(settings.value("ndi/key", True, bool))
        layout.addWidget(self.key)
        link = QLabel(NDI_CREDIT)
        link.setOpenExternalLinks(True)
        layout.addWidget(link)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self, settings):
        settings.setValue("ndi/enabled", [k for k, b in self.boxes.items() if b.isChecked()])
        settings.setValue("ndi/resolution", self.resolution.currentText())
        settings.setValue("ndi/key", self.key.isChecked())


class MainWindow(QMainWindow):
    remote_command = Signal(str)  # vem da thread HTTP

    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 800)
        self.setMinimumSize(960, 560)
        self.setStyleSheet(theme.STYLE)
        self.setWindowIcon(QIcon(theme.logo(256)))
        self.setAcceptDrops(True)
        self.settings = settings or QSettings("PalcoPDF", "PalcoPDF")
        self.deck = None
        self.index = 0
        self.program_index = 0
        self.black = False
        self.pointer = None
        self.frozen = False
        self.ndi = None
        self.remote = None
        self.media_index = 0
        self.on_air = None
        self.base = {}  # quadros do slide no programa, sem sobreposições
        self.elapsed_before, self.started_at, self.duration = 0.0, None, 0
        self.state = {}

        self.media = Media(self)
        self.media.frame_changed.connect(self.update_program)
        self.media.audio.connect(lambda s: self.ndi and not self.black and self.ndi.push_audio(s))
        self.remote_command.connect(self.run_command)
        self._build()

        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.tick)
        self.ticker.start(200)
        self.projector = SlideView()
        self.projector.setWindowTitle(f"{APP_NAME} - Projeção")
        escape = QAction(self.projector, shortcut=QKeySequence("Escape"))
        escape.triggered.connect(self.projector.close)
        self.projector.addAction(escape)

    # --- interface ------------------------------------------------------
    def _build(self):
        self._build_menus()
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_topbar())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_start())
        self.pages.addWidget(self._build_stage())
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)

    def _build_topbar(self):
        bar = frame("topbar")
        bar.setFixedHeight(64)
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(10)
        mark = label()
        mark.setPixmap(theme.logo(28))
        row.addWidget(mark)
        row.addWidget(label(APP_NAME, "brand"))
        row.addWidget(button("Abrir arquivo", self.choose_file, "primary", "folder"))
        self.file_label = label("", "muted")
        self.file_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.file_label, 1)
        row.addWidget(button("Projetor", self.toggle_projector, icon="screen"))
        row.addWidget(button("Controle remoto", self.remote_action.trigger, icon="phone"))
        self.ndi_button = button("NDI® desligado", self.ndi_action.trigger, "ndi", checkable=True)
        self.ndi_button.setToolTip("Ligar ou desligar a transmissão NDI® (Ctrl+N) - ndi.video")
        row.addWidget(self.ndi_button)
        settings = button("", self.show_menu, icon="sliders")
        settings.setToolTip("Mais opções")
        settings.setAccessibleName("Mais opções")
        row.addWidget(settings)
        return bar

    def _build_start(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 10, 24, 10)
        outer.addStretch()
        column = QWidget()
        column.setFixedWidth(640)
        inner = QVBoxLayout(column)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(6)
        mark = label(alignment=Qt.AlignCenter)
        mark.setPixmap(theme.logo(56))
        inner.addWidget(mark)
        inner.addWidget(label(f"{APP_NAME}®", "title", alignment=Qt.AlignCenter))
        inner.addWidget(label("Apresentações com saída NDI® para transmissão ao vivo",
                              "muted", alignment=Qt.AlignCenter))
        drop = frame("drop")
        box = QVBoxLayout(drop)
        box.setContentsMargins(24, 18, 24, 14)
        open_button = button("Abrir apresentação", self.choose_file, "bigPrimary")
        open_button.setMinimumWidth(280)
        box.addWidget(open_button, 0, Qt.AlignCenter)
        box.addWidget(label("ou arraste um PDF ou PowerPoint para cá", "muted",
                            alignment=Qt.AlignCenter))
        inner.addSpacing(6)
        inner.addWidget(drop)
        self.recent_box = QVBoxLayout()
        inner.addLayout(self.recent_box)
        outer.addWidget(column, 0, Qt.AlignHCenter)
        outer.addStretch()
        footer = label(f'Desenvolvido por {VENDOR} · <a style="color:#8db4ff" '
                       f'href="https://{VENDOR_SITE}">{VENDOR_SITE}</a> · versão {__version__}'
                       f'<br>{NDI_CREDIT}', "muted", alignment=Qt.AlignCenter)
        footer.setOpenExternalLinks(True)
        outer.addWidget(footer)
        self.show_recent()
        return page

    def _build_stage(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(16, 12, 16, 16)
        row.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(10)
        head = QHBoxLayout()
        self.badge = label("SLIDE ATUAL", "badge")
        self.position_label = label("", "muted")
        self.status_label = label("", "muted")
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        head.addWidget(self.badge)
        head.addSpacing(8)
        head.addWidget(self.status_label, 1)
        head.addWidget(self.position_label)
        left.addLayout(head)
        self.current = SlideView(interactive=True)
        self.current.pointer.connect(self.set_pointer)
        left.addWidget(self.current, 1)

        self.media_bar = QWidget()
        media_row = QHBoxLayout(self.media_bar)
        media_row.setContentsMargins(0, 0, 0, 0)
        media_row.addWidget(label("Este slide tem mídia", "muted"))
        media_row.addStretch()
        media_row.addWidget(button("Tocar / pausar", lambda: self.run_command("play")))
        media_row.addWidget(button("Parar", lambda: self.run_command("stop")))
        media_row.addWidget(button("Outra mídia", self.cycle_media))
        self.media_bar.hide()
        left.addWidget(self.media_bar)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        previous = button("◀  Anterior", lambda: self.run_command("prev"), "big")
        following = button("Próximo slide  ▶", lambda: self.run_command("next"), "bigPrimary")
        self.black_button = button("Tela preta", lambda: self.run_command("black"),
                                   "big", checkable=True)
        self.freeze_button = button("Congelar", lambda: self.run_command("freeze"),
                                    "big", checkable=True)
        controls.addWidget(previous)
        controls.addWidget(following, 1)
        controls.addWidget(self.black_button)
        controls.addWidget(self.freeze_button)
        left.addLayout(controls)
        row.addLayout(left, 1)

        side = QWidget()
        side.setFixedWidth(320)
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(label("A seguir", "section"))
        self.upcoming = SlideView()
        self.upcoming.setMinimumSize(160, 90)
        self.upcoming.setMaximumHeight(180)
        column.addWidget(self.upcoming, 2)

        card = frame("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 8, 14, 10)
        box.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(label("Cronômetro", "section"))
        top.addStretch()
        self.remaining_label = label("", "remaining")
        top.addWidget(self.remaining_label)
        box.addLayout(top)
        self.timer_label = label("0:00:00", "timer")
        box.addWidget(self.timer_label)
        buttons = QHBoxLayout()
        self.timer_button = button("Iniciar", lambda: self.run_command("timer"))
        self.duration_button = button("Duração", self.duration_dialog)
        buttons.addWidget(self.timer_button, 1)
        buttons.addWidget(button("Zerar", lambda: self.run_command("reset")), 1)
        buttons.addWidget(self.duration_button, 1)
        box.addLayout(buttons)
        column.addWidget(card)

        notes_card = frame("card")
        notes_box = QVBoxLayout(notes_card)
        notes_box.setContentsMargins(10, 8, 10, 8)
        notes_box.addWidget(label("Notas do slide", "section"))
        self.notes = QPlainTextEdit(readOnly=True, placeholderText="Sem notas neste slide")
        self.notes.setFocusPolicy(Qt.NoFocus)
        self.notes.setMinimumHeight(40)
        self.notes_view = SlideView()
        self.notes_view.setMinimumSize(100, 40)
        notes_box.addWidget(self.notes, 1)
        notes_box.addWidget(self.notes_view, 1)
        self.notes_view.hide()
        column.addWidget(notes_card, 3)
        row.addWidget(side)
        return page

    def _build_menus(self):
        """Todas as funções e atalhos; no Windows aparecem pelo botão de opções."""
        def action(menu, text, slot, *keys):
            item = QAction(text, self)
            item.setShortcuts([QKeySequence(k) for k in keys])
            item.triggered.connect(lambda _=False: slot())
            menu.addAction(item)
            self.addAction(item)
            return item

        def command(menu, text, name, *keys):
            action(menu, text, lambda: self.run_command(name), *keys)

        self.menu = QMenu(self)
        bar = self.menuBar()

        def submenu(title):
            menu = bar.addMenu(title)
            self.menu.addMenu(menu)
            return menu

        file = submenu("&Arquivo")
        action(file, "Abrir...", self.choose_file, "Ctrl+O")
        action(file, "Sair", self.close, "Ctrl+Q")
        show = submenu("A&presentação")
        command(show, "Próximo", "next", "Right", "Down", "PgDown", "Space", "Return")
        command(show, "Anterior", "prev", "Left", "Up", "PgUp", "Backspace")
        command(show, "Primeiro", "first", "Home")
        command(show, "Último", "last", "End")
        action(show, "Ir para slide...", self.go_to_dialog, "G")
        command(show, "Tela preta", "black", "B", ".")
        command(show, "Congelar saída", "freeze", "F")
        command(show, "Iniciar/pausar cronômetro", "timer", "T")
        command(show, "Zerar cronômetro", "reset", "R")
        action(show, "Duração prevista...", self.duration_dialog)
        action(show, "Tela cheia no projetor", self.toggle_projector, "F5")
        self.side_action = action(show, "Notas na metade direita (Beamer)", self.toggle_side_notes)
        self.side_action.setCheckable(True)
        media = submenu("&Mídia")
        command(media, "Tocar/pausar", "play", "P")
        command(media, "Parar", "stop", "S")
        action(media, "Próxima mídia do slide", self.cycle_media, "M")
        action(media, "Anexar vídeo/áudio a este slide...", self.attach_media)
        action(media, "Remover anexos deste slide", self.detach_media)
        self.monitor_action = action(media, "Ouvir neste computador", self.toggle_monitor)
        self.monitor_action.setCheckable(True)
        output = submenu("&Saídas")
        self.ndi_action = action(output, "Transmitir NDI®", self.toggle_ndi, "Ctrl+N")
        self.ndi_action.setCheckable(True)
        action(output, "Configurar NDI®...", self.configure_ndi)
        self.remote_action = action(output, "Controle remoto", self.toggle_remote)
        self.remote_action.setCheckable(True)
        help_menu = submenu("A&juda")
        action(help_menu, "Sobre", self.about)
        if sys.platform != "darwin":  # no Mac a barra fica no topo da tela
            bar.hide()

    def show_menu(self):
        self.menu.popup(QCursor.pos())

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle(f"Sobre o {APP_NAME}")
        box.setIconPixmap(theme.logo(64))
        box.setTextFormat(Qt.RichText)
        box.setText(
            f"<h2>{APP_NAME}®</h2>Versão {__version__}<br><br>"
            f"<b>Fornecedor:</b> {VENDOR}<br><b>Site:</b> "
            f'<a style="color:#8db4ff" href="https://{VENDOR_SITE}">{VENDOR_SITE}</a>'
            f"<p>{VENDOR_ABOUT}</p><p>{NDI_CREDIT}</p>"
            "<p>Licenças de terceiros acompanham o programa.</p>")
        box.exec()

    # --- recentes -----------------------------------------------------------
    def recent_files(self):
        value = self.settings.value("recent", [])
        files = [value] if isinstance(value, str) else list(value or [])
        return [f for f in files if Path(f).exists()]

    def remember(self, path):
        path = str(Path(path).resolve())
        files = [path] + [f for f in self.recent_files() if f != path]
        self.settings.setValue("recent", files[:3])
        self.show_recent()

    def show_recent(self):
        while self.recent_box.count():
            widget = self.recent_box.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        files = self.recent_files()
        if files:
            self.recent_box.addWidget(label("Abertos recentemente", "section"))
        for path in files:
            item = button(Path(path).name, lambda p=path: self.open_file(p), "recent")
            item.setToolTip(path)
            self.recent_box.addWidget(item)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.open_file(event.mimeData().urls()[0].toLocalFile())

    # --- documento --------------------------------------------------------
    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir apresentação", "", FILE_FILTER)
        if path:
            self.open_file(path)

    def open_file(self, path):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            deck = Deck(path)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, APP_NAME, f"Não foi possível abrir o arquivo.\n\n{exc}")
            return
        QApplication.restoreOverrideCursor()
        self.media.unload()
        if self.deck:
            self.deck.close()
        self.deck, self.index, self.program_index = deck, 0, 0
        self.black = self.frozen = False
        self.side_action.setChecked(deck.side_notes)
        self.setWindowTitle(f"{Path(path).name} - {APP_NAME}")
        self.file_label.setText(Path(path).name)
        self.pages.setCurrentIndex(1)
        self.remember(path)
        self.refresh(program_changed=True)

    def go_to(self, index):
        if not self.deck:
            return
        index = max(0, min(index, len(self.deck) - 1))
        if index == self.index:
            return
        self.index = index
        if not self.frozen:
            self.program_index = index
        self.refresh(program_changed=not self.frozen)

    def size_out(self):
        text = self.settings.value("ndi/resolution", "1920x1080")
        return tuple(int(v) for v in text.split("x"))

    def refresh(self, program_changed):
        """Atualiza tudo que depende do slide; só chamar quando algo mudar."""
        if not self.deck:
            return
        deck, (w, h) = self.deck, self.size_out()
        if program_changed:
            self.pointer = None
            self.media_index = 0
            self.load_media()
            n = self.program_index
            alpha = deck.render(n, w, h, transparent=True)
            if self.settings.value("ndi/key", True, bool):
                alpha = render.key_background(alpha, deck.content_rect(n, w, h))
            self.base = {"program": deck.render(n, w, h), "alpha": alpha}
            self.update_program()
        i = self.index
        following = deck.render(i + 1, w, h) if i + 1 < len(deck) else None
        self.upcoming.show_frame(following if following is not None else self.blank())
        if self.ndi and "next" in self.ndi.enabled:  # segue o que está no ar
            n = self.program_index + 1
            self.ndi.set_frame("next", deck.render(n, w, h) if n < len(deck) else self.blank())
        if self.frozen:  # operador navega sem mexer no programa
            self.current.show_frame(deck.render(i, w, h))
        self.notes_view.setVisible(deck.side_notes)
        self.notes.setVisible(not deck.side_notes)
        if deck.side_notes:
            self.notes_view.show_frame(deck.render(i, w, h, notes_half=True))
        else:
            self.notes.setPlainText(deck.notes(i))
        self.tick()

    def blank(self):
        import numpy as np
        w, h = self.size_out()
        frame = np.zeros((h, w, 4), np.uint8)
        frame[..., 3] = 255
        return frame

    def update_program(self):
        if not self.deck or not self.base:
            return
        w, h = self.size_out()
        content = self.deck.content_rect(self.program_index, w, h)
        extras = dict(video=self.media.image, video_rect=self.media.rect,
                      pointer=self.pointer, content=content)
        program = render.overlay(self.base["program"], **extras)
        alpha = render.overlay(self.base["alpha"], **extras)
        if self.black:
            program, alpha = self.blank(), self.blank()
            alpha[..., 3] = 0  # no canal alfa, "preto" = sem sobreposição
        self.on_air = program
        if not self.frozen:
            self.current.show_frame(program, content)
        self.projector.show_frame(program)
        if self.ndi:
            for key, frame in (("program", program), ("alpha", alpha)):
                if key in self.ndi.enabled:
                    self.ndi.set_frame(key, frame)

    def set_pointer(self, point):
        if not self.frozen:
            self.pointer = point
            self.update_program()

    # --- comandos ---------------------------------------------------------
    def run_command(self, name):
        if name in ("next", "prev"):
            self.go_to(self.index + (1 if name == "next" else -1))
        elif name == "first":
            self.go_to(0)
        elif name == "last" and self.deck:
            self.go_to(len(self.deck) - 1)
        elif name == "black":
            self.black = not self.black
            if self.black:
                self.media.player.pause()
            self.update_program()
        elif name == "freeze" and self.deck:
            self.frozen = not self.frozen
            if not self.frozen:
                changed = self.program_index != self.index
                self.program_index = self.index
                self.refresh(program_changed=changed)
                self.update_program()
        elif name == "play" and self.media.rect:
            self.media.toggle()
            if self.started_at is None and not self.elapsed_before:
                self.toggle_timer()
        elif name == "stop":
            self.media.stop()
        elif name == "timer":
            self.toggle_timer()
        elif name == "reset":
            self.elapsed_before, self.started_at = 0.0, None
        self.tick()

    def toggle_timer(self):
        if self.started_at is None:
            self.started_at = time.monotonic()
        else:
            self.elapsed_before, self.started_at = self.elapsed(), None

    def elapsed(self):
        running = time.monotonic() - self.started_at if self.started_at is not None else 0
        return self.elapsed_before + running

    def go_to_dialog(self):
        if self.deck:
            number, ok = QInputDialog.getInt(self, APP_NAME, "Ir para o slide:",
                                             self.index + 1, 1, len(self.deck))
            if ok:
                self.go_to(number - 1)

    def duration_dialog(self):
        minutes, ok = QInputDialog.getInt(self, APP_NAME, "Duração prevista (minutos):",
                                          self.duration // 60, 0, 600)
        if ok:
            self.duration = minutes * 60
            self.tick()

    def toggle_side_notes(self):
        if self.deck:
            self.deck.side_notes = self.side_action.isChecked()
            self.refresh(program_changed=True)

    def projector_visible(self):
        projector = getattr(self, "projector", None)
        return projector is not None and projector.isVisible()

    def toggle_projector(self):
        if self.projector.isVisible():
            self.projector.close()
            return
        screens = QApplication.screens()
        other = next((s for s in screens if s != self.screen()), screens[0])
        self.projector.setGeometry(other.geometry())
        self.projector.showFullScreen()

    # --- mídia --------------------------------------------------------------
    def load_media(self):
        items = self.deck.media(self.program_index)
        if items:
            self.media.load(*items[self.media_index % len(items)])
        else:
            self.media.unload()

    def cycle_media(self):
        if self.deck:
            self.media_index += 1
            self.load_media()

    def attach_media(self):
        if not self.deck:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Anexar mídia", str(self.deck.source.parent),
            "Mídia (*.mp4 *.mov *.m4v *.webm *.mkv *.avi *.wmv *.gif *.mp3 *.wav *.m4a *.ogg)")
        if path:
            self.deck.attach_media(self.program_index, path)
            self.media_index = len(self.deck.media(self.program_index)) - 1
            self.load_media()

    def detach_media(self):
        if self.deck:
            self.deck.detach_media(self.program_index)
            self.load_media()

    def toggle_monitor(self):
        self.media.monitor.setMuted(not self.monitor_action.isChecked())

    # --- saídas -------------------------------------------------------------
    def toggle_ndi(self):
        if self.ndi_action.isChecked():
            self.start_ndi()
        else:
            self.stop_ndi()

    def start_ndi(self):
        enabled = self.settings.value("ndi/enabled", list(OUTPUTS))
        ndi = NdiOutputs(*self.size_out(), enabled=enabled)
        try:
            ndi.start()
        except RuntimeError as exc:
            self.ndi_action.setChecked(False)
            QMessageBox.critical(self, APP_NAME, str(exc))
            return
        self.ndi = ndi
        self.ndi_action.setChecked(True)
        self.refresh(program_changed=False)
        self.update_program()

    def stop_ndi(self):
        if self.ndi:
            self.ndi.stop()
            self.ndi = None
        self.ndi_action.setChecked(False)

    def configure_ndi(self):
        dialog = NdiDialog(self.settings, self)
        if not dialog.exec():
            return
        was_on = self.ndi is not None
        self.stop_ndi()
        dialog.save(self.settings)
        self.refresh(program_changed=True)
        if was_on:
            self.start_ndi()

    def toggle_remote(self):
        if not self.remote_action.isChecked():
            if self.remote:
                self.remote.stop()
                self.remote = None
            return
        try:
            self.remote = Remote(self.remote_command.emit, lambda: self.state)
        except OSError as exc:
            self.remote_action.setChecked(False)
            QMessageBox.critical(self, APP_NAME, f"Não foi possível abrir a porta 8765.\n{exc}")
            return
        QMessageBox.information(
            self, "Controle remoto",
            f"No celular (mesma rede), abra:\n{self.remote.url}\n\nPIN: {self.remote.pin}\n\n"
            f"Stream Deck / Companion:\n{self.remote.url}cmd/next?pin={self.remote.pin}")

    # --- relógio ------------------------------------------------------------
    def tick(self):
        elapsed = self.elapsed()
        remaining = clock_text(self.duration - elapsed) if self.duration else ""
        position = f"Slide {self.index + 1} de {len(self.deck)}" if self.deck else ""
        self.timer_label.setText(clock_text(elapsed))
        self.position_label.setText(position)
        late = remaining.startswith("-")
        self.remaining_label.setText(
            "" if not remaining else
            f"Passou {remaining[1:]}" if late else f"Restam {remaining}")
        restyle(self.remaining_label, late=late)
        self.timer_button.setText("Pausar" if self.started_at is not None else "Iniciar")
        self.duration_button.setText(f"{self.duration // 60} min" if self.duration else "Duração")
        self.black_button.setChecked(self.black)
        self.freeze_button.setChecked(self.frozen)
        self.media_bar.setVisible(bool(self.media.rect))

        on_air = self.ndi is not None or self.projector_visible()
        if self.frozen:
            text, state = "PRÉVIA · SAÍDA CONGELADA", "frozen"
        elif self.black:
            text, state = "TELA PRETA", ""
        else:
            text, state = ("NO AR", "air") if on_air else ("SLIDE ATUAL", "")
        self.badge.setText(text)
        restyle(self.badge, state=state)

        connections = sum(self.ndi.connections.values()) if self.ndi else 0
        self.ndi_button.setChecked(self.ndi is not None)
        self.ndi_button.setText(f"NDI® ligado · {connections}" if self.ndi else "NDI® desligado")
        notes = []
        if self.ndi and self.ndi.error:
            notes.append(self.ndi.error)
        if self.remote:
            notes.append(f"Remoto: PIN {self.remote.pin}")
        self.status_label.setText("  ·  ".join(notes))

        self.state = {
            "slide": self.index + 1, "total": len(self.deck) if self.deck else 0,
            "elapsed": clock_text(elapsed), "black": self.black, "frozen": self.frozen,
            "notes": self.notes.toPlainText(),
        }
        if self.ndi and "presenter" in self.ndi.enabled and self.deck:
            self.send_presenter(elapsed, remaining)

    def send_presenter(self, elapsed, remaining):
        """Mostra o que está no ar, mesmo que o operador esteja navegando congelado."""
        deck, i, (w, h) = self.deck, self.program_index, self.size_out()
        view = render.presenter_view(
            self.on_air,
            deck.render(i + 1, w, h) if i + 1 < len(deck) else None,
            deck.notes(i),
            deck.render(i, w, h, notes_half=True) if deck.side_notes else None,
            f"{i + 1} / {len(deck)}", clock_text(elapsed), remaining, time.strftime("%H:%M"))
        if (w, h) != (1920, 1080):
            image = render.to_image(view).scaled(w, h, Qt.IgnoreAspectRatio,
                                                 Qt.SmoothTransformation)
            view = render.to_array(image)
        self.ndi.set_frame("presenter", view)

    def closeEvent(self, event):
        self.ticker.stop()
        self.media.unload()
        self.stop_ndi()
        if self.remote:
            self.remote.stop()
        self.projector.close()
        if self.deck:
            self.deck.close()
            self.deck = None
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLE)  # também nos diálogos e menus
    window = MainWindow()
    window.show()
    if "--selftest" in sys.argv:  # usado pelo build para validar o pacote
        sys.exit(selftest(window))
    files = [a for a in sys.argv[1:] if not a.startswith("-")]
    if files:
        window.open_file(files[0])
    sys.exit(app.exec())


def selftest(window):
    """Confere que PDF, mídia e NDI carregam dentro do programa empacotado."""
    import pypdfium2
    import pptx  # noqa: F401
    pdfium_doc = pypdfium2.PdfDocument.new()
    pdfium_doc.new_page(960, 540)
    ndi = NdiOutputs(320, 180, enabled=("program",), prefix="Palco selftest")
    try:
        ndi.start()
    except RuntimeError as exc:
        print(exc)
        return 1
    ndi.stop()
    window.close()
    print("selftest ok")
    return 0
