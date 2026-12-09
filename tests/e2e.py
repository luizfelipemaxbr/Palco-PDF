"""Ponta a ponta: abre o exemplo, liga NDI e remoto, recebe as 4 fontes."""
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from cyndilib.audio_frame import AudioFrameSync
from cyndilib.finder import Finder
from cyndilib.receiver import Receiver
from cyndilib.video_frame import VideoFrameSync
from cyndilib.wrapper.ndi_recv import RecvBandwidth, RecvColorFormat
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from palco import render
from palco.remote import Remote
from palco.ui import MainWindow

sample, shots = Path(sys.argv[1]), Path(sys.argv[2])
app = QApplication([])
app.setStyle("Fusion")
window = MainWindow(QSettings(str(shots / "cfg.ini"), QSettings.IniFormat))
window.show()
window.open_file(str(sample))


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


window.duration = 600
window.start_ndi()
finder = Finder()
finder.open()
receivers = {}
names = {"program": "(Palco PDF - Programa)", "alpha": "(Palco PDF - Programa Alfa)",
         "next": "(Palco PDF - Proximo)", "presenter": "(Palco PDF - Apresentador)"}
for _ in range(100):
    pump(0.1)
    finder.wait_for_sources(0.05)
    found = finder.get_source_names()
    if sum(any(n.endswith(s) for n in found) for s in names.values()) == 4:
        break
for key, suffix in names.items():
    full = next(n for n in finder.get_source_names() if n.endswith(suffix))
    r = Receiver(color_format=RecvColorFormat.BGRX_BGRA, bandwidth=RecvBandwidth.highest)
    video, audio = VideoFrameSync(), AudioFrameSync()
    r.frame_sync.set_video_frame(video)
    r.frame_sync.set_audio_frame(audio)
    r.set_source(finder.get_source(full))
    receivers[key] = (r, video, audio)


def grab(key):
    r, video, _ = receivers[key]
    for _ in range(100):
        pump(0.05)
        r.frame_sync.capture_video()
        if video.xres:
            w, h = video.get_resolution()
            return np.array(video.get_array()).reshape(h, w, 4)
    raise AssertionError(f"sem quadro em {key}")


pump(1.5)
frames = {k: grab(k) for k in receivers}
for key, frame in frames.items():
    render.to_image(frame.copy()).save(str(shots / f"ndi-{key}.png"))
    print(key, frame.shape, "alfa min/max", frame[..., 3].min(), frame[..., 3].max())
assert frames["alpha"][5, 5, 3] == 0 and frames["alpha"][..., 3].max() == 255
assert frames["program"][5, 5, 0] > 240

remote = Remote(window.remote_command.emit, lambda: window.state, port=0, host="127.0.0.1")


def call(path, pin):
    result = {}

    def work():
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{remote.port}{path}",
                                         headers={"X-Pin": pin})
            with urllib.request.urlopen(req, timeout=5) as resp:
                result.update(code=resp.status, body=resp.read())
        except urllib.error.HTTPError as exc:
            result.update(code=exc.code)

    thread = threading.Thread(target=work)
    thread.start()
    while thread.is_alive():
        pump(0.02)
    pump(0.3)
    return result


assert call("/cmd/next", "errado")["code"] == 403 and window.index == 0
assert call("/cmd/next", remote.pin)["code"] == 200 and window.index == 1
state = json.loads(call("/state", remote.pin)["body"])
assert state["slide"] == 2 and "Nota do slide 2" in state["notes"], state
print("remoto ok")

assert window.media.rect, "vídeo embutido não detectado"
before = grab("program")
window.run_command("play")
peak, r, audio = 0.0, receivers["program"][0], receivers["program"][2]
for _ in range(60):
    pump(0.05)
    r.frame_sync.capture_audio(2400)
    if audio.num_samples:
        peak = max(peak, float(np.abs(np.array(audio.get_array())).max()))
playing = grab("program")
changed = (np.abs(playing[..., :3].astype(int) - before[..., :3].astype(int)).max(axis=2) > 40).mean()
print(f"vídeo mudou {changed:.0%} do quadro; pico de áudio {peak:.3f}")
assert changed > 0.15 and peak > 0.01
render.to_image(playing.copy()).save(str(shots / "ndi-video.png"))
window.grab().save(str(shots / "janela.png"))
render.to_image(grab("presenter").copy()).save(str(shots / "ndi-presenter.png"))

window.run_command("freeze")
window.run_command("next")
assert window.index == 2 and window.program_index == 1
window.run_command("freeze")
assert window.program_index == 2
window.run_command("black")
pump(0.5)
assert grab("program")[..., :3].max() < 8 and grab("alpha")[..., 3].max() < 8
print("congelar e tela preta ok")
for r, *_ in receivers.values():
    r.disconnect()
remote.stop()
finder.close()
window.close()
print("TUDO OK")
