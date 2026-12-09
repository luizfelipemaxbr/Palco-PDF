"""Gera um PPTX de exemplo com notas e um vídeo embutido (precisa de ffmpeg)."""
import subprocess
import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu, Inches, Pt

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
video = out / "video.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=5",
                "-f", "lavfi", "-i", "sine=f=440:d=5", "-pix_fmt", "yuv420p", "-shortest",
                str(video)], check=True)
deck = Presentation()
deck.slide_width, deck.slide_height = Emu(12192000), Emu(6858000)
for number, title in enumerate(["Abertura do evento", "Vídeo institucional", "Encerramento"], 1):
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(0.5), Inches(11), Inches(1.2))
    box.text_frame.text = title
    box.text_frame.paragraphs[0].font.size = Pt(54)
    slide.notes_slide.notes_text_frame.text = f"Nota do slide {number}: lembrar de agradecer."
    if number == 2:
        slide.shapes.add_movie(str(video), Inches(3), Inches(2.2), Inches(7.3), Inches(4.1),
                               mime_type="video/mp4")
deck.save(out / "exemplo.pptx")
