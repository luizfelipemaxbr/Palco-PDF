"""Abre PDF/PPTX e renderiza os slides em BGRA. Usar só na thread principal."""
import json
import tempfile
from collections import OrderedDict
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from . import office

FULL_PAGE = (0.0, 0.0, 1.0, 1.0)


class Deck:
    CACHE_SIZE = 16

    def __init__(self, path):
        self.source = Path(path).resolve()
        self._tmp = tempfile.TemporaryDirectory(prefix="palco-")
        tmp = Path(self._tmp.name)
        self._notes, self._media = [], []
        suffix = self.source.suffix.lower()
        if suffix in (".pptx", ".ppsx", ".ppt", ".odp"):
            pdf_path = office.to_pdf(self.source, tmp)
            if suffix in (".pptx", ".ppsx"):
                self._notes, self._media = office.read_extras(self.source, tmp)
        else:
            pdf_path = self.source
        # Lê para a memória: o arquivo fica livre para ser salvo de novo.
        self.pdf = pdfium.PdfDocument(Path(pdf_path).read_bytes())
        if not len(self.pdf):
            raise RuntimeError("O documento não tem páginas.")
        self._cache = OrderedDict()
        width, height = self.pdf[0].get_size()
        self.side_notes = width / height > 2.5  # Beamer "notes on second screen"
        self._sidecar = self.source.with_name(self.source.name + ".palco.json")
        self._attached = self._load_attached()

    def __len__(self):
        return len(self.pdf)

    def render(self, index, width=1920, height=1080, transparent=False, notes_half=False):
        """Slide centralizado num quadro (altura, largura, 4) BGRA."""
        key = (index, width, height, transparent, notes_half, self.side_notes)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        page = self.pdf[index]
        page_w, page_h = page.get_size()
        crop = (0, 0, 0, 0)  # esquerda, baixo, direita, topo
        if self.side_notes:
            page_w /= 2
            crop = (page_w, 0, 0, 0) if notes_half else (0, 0, page_w, 0)
        scale = min(width / page_w, height / page_h)
        fill = (0, 0, 0, 0) if transparent else (255, 255, 255, 255)
        bitmap = page.render(scale=scale, crop=crop, fill_color=fill, maybe_alpha=transparent)
        pixels = bitmap.to_numpy()
        h, w = min(pixels.shape[0], height), min(pixels.shape[1], width)

        frame = np.zeros((height, width, 4), np.uint8)
        if not transparent:
            frame[..., 3] = 255
        y, x = (height - h) // 2, (width - w) // 2
        channels = pixels.shape[2]
        frame[y:y + h, x:x + w, :min(channels, 4 if transparent else 3)] = \
            pixels[:h, :w, :4 if transparent else 3][..., :channels]
        if transparent and channels == 3:
            frame[y:y + h, x:x + w, 3] = 255

        self._cache[key] = frame
        while len(self._cache) > self.CACHE_SIZE:
            self._cache.popitem(last=False)
        return frame

    def content_rect(self, index, width=1920, height=1080):
        page_w, page_h = self.pdf[index].get_size()
        if self.side_notes:
            page_w /= 2
        scale = min(width / page_w, height / page_h)
        w, h = page_w * scale, page_h * scale
        return ((width - w) / 2, (height - h) / 2, w, h)

    def notes(self, index):
        parts = []
        if index < len(self._notes) and self._notes[index]:
            parts.append(self._notes[index])
        page = self.pdf[index]
        for i in range(pdfium_c.FPDFPage_GetAnnotCount(page)):
            annot = pdfium_c.FPDFPage_GetAnnot(page, i)
            try:
                if pdfium_c.FPDFAnnot_GetSubtype(annot) != pdfium_c.FPDF_ANNOT_TEXT:
                    continue
                text = _annot_contents(annot)
                if text:
                    parts.append(text)
            finally:
                pdfium_c.FPDFPage_CloseAnnot(annot)
        return "\n\n".join(parts)

    # --- mídia ---------------------------------------------------------
    def media(self, index):
        """[(arquivo, retângulo relativo ao slide)]: embutida no PPTX + anexada."""
        embedded = self._media[index] if index < len(self._media) else []
        attached = [(p, FULL_PAGE) for p in self._attached.get(str(index), []) if Path(p).exists()]
        return list(embedded) + attached

    def attach_media(self, index, path):
        self._attached.setdefault(str(index), []).append(str(Path(path).resolve()))
        self._save_attached()

    def detach_media(self, index):
        self._attached.pop(str(index), None)
        self._save_attached()

    def _load_attached(self):
        try:
            data = json.loads(self._sidecar.read_text(encoding="utf-8"))["media"]
            folder = self.source.parent
            return {k: [str(folder / p) for p in v] for k, v in data.items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def _save_attached(self):
        folder = self.source.parent

        def portable(p):  # relativo quando possível, para copiar a pasta inteira
            return str(Path(p).relative_to(folder)) if Path(p).is_relative_to(folder) else p

        data = {k: [portable(p) for p in v] for k, v in self._attached.items()}
        try:
            self._sidecar.write_text(json.dumps({"media": data}, indent=1), encoding="utf-8")
        except OSError:
            pass  # pasta somente leitura: vale só nesta sessão

    def close(self):
        self._cache.clear()
        self.pdf.close()
        self._tmp.cleanup()


def _annot_contents(annot):
    import ctypes
    key = b"Contents"
    size = pdfium_c.FPDFAnnot_GetStringValue(annot, key, None, 0)
    if size <= 2:
        return ""
    buffer = ctypes.create_string_buffer(size)
    pdfium_c.FPDFAnnot_GetStringValue(
        annot, key, ctypes.cast(buffer, ctypes.POINTER(pdfium_c.FPDF_WCHAR)), size)
    return buffer.raw[:size - 2].decode("utf-16-le", "replace").strip()
