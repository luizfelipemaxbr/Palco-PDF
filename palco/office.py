"""PowerPoint: conversão para PDF, notas e mídia."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

POWERPOINT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject PowerPoint.Application
$deck = $app.Presentations.Open($env:PALCO_IN, -1, 0, 0)
try { $deck.SaveAs($env:PALCO_OUT, 32) }
finally { $deck.Close(); if ($app.Presentations.Count -eq 0) { $app.Quit() } }
"""


def find_soffice():
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    candidates = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ]
    return next((c for c in candidates if os.path.exists(c)), None)


def to_pdf(source: Path, outdir: Path) -> Path:
    """Converte com o PowerPoint (Windows) ou, se não houver, com o LibreOffice."""
    target = outdir / (source.stem + ".pdf")
    if sys.platform == "win32":
        env = dict(os.environ, PALCO_IN=str(source), PALCO_OUT=str(target))
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", POWERPOINT_SCRIPT],
                env=env, check=True, capture_output=True, timeout=180,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if target.exists():
                return target
        except (subprocess.SubprocessError, OSError):
            pass  # sem PowerPoint: tenta o LibreOffice
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError(
            "Para abrir PowerPoint é preciso ter o LibreOffice (gratuito) "
            "ou, no Windows, o Microsoft PowerPoint instalado.")
    profile = (outdir / "perfil-lo").as_uri()  # não conflita com um LibreOffice aberto
    subprocess.run(
        [soffice, f"-env:UserInstallation={profile}", "--headless",
         "--convert-to", "pdf", "--outdir", str(outdir), str(source)],
        check=True, capture_output=True, timeout=300)
    if not target.exists():
        raise RuntimeError("A conversão do PowerPoint não gerou o PDF.")
    return target


def read_extras(source: Path, outdir: Path):
    """Notas e mídias por slide visível: ([nota], [[(arquivo, (x, y, l, a))]])."""
    from pptx import Presentation

    deck = Presentation(str(source))
    width, height = deck.slide_width, deck.slide_height
    notes, media = [], []
    for slide in deck.slides:
        if slide._element.get("show") == "0":  # slides ocultos não vão para o PDF
            continue
        text = ""
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            text = slide.notes_slide.notes_text_frame.text
        notes.append(text.strip())

        items = []
        for pic in slide._element.iter("{*}pic"):
            rid = None
            for node in pic.iter("{*}videoFile", "{*}audioFile"):
                rid = next((v for k, v in node.attrib.items() if k.endswith("}link")), None)
            if not rid or rid not in slide.part.rels:
                continue
            rel = slide.part.rels[rid]
            if rel.is_external:  # mídia vinculada, não embutida
                continue
            part = rel.target_part
            index = len(notes)
            path = outdir / f"slide{index}-{len(items)}{Path(str(part.partname)).suffix}"
            path.write_bytes(part.blob)
            off, ext = pic.find(".//{*}xfrm/{*}off"), pic.find(".//{*}xfrm/{*}ext")
            rect = (0.0, 0.0, 1.0, 1.0)
            if off is not None and ext is not None:
                rect = (int(off.get("x")) / width, int(off.get("y")) / height,
                        int(ext.get("cx")) / width, int(ext.get("cy")) / height)
            items.append((str(path), rect))
        media.append(items)
    return notes, media
