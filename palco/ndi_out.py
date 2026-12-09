"""Quatro fontes NDI numa thread própria."""
import queue
import threading
import time
from fractions import Fraction

import numpy as np

# chave: (nome da fonte, quadros por segundo, tem alfa)
OUTPUTS = {
    "program": ("Programa", 30, False),
    "alpha": ("Programa Alfa", 30, True),
    "next": ("Proximo", 10, False),
    "presenter": ("Apresentador", 10, False),
}
SAMPLE_RATE = 48000
CHUNK = 4800


class NdiOutputs:
    def __init__(self, width=1920, height=1080, enabled=tuple(OUTPUTS), prefix="Palco PDF"):
        self.width, self.height = width, height
        self.enabled = [k for k in OUTPUTS if k in enabled]
        self.prefix = prefix
        self.error = None
        self.connections = {}
        self._frames = {}
        self._lock = threading.Lock()
        self._audio = queue.Queue(maxsize=50)
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        self._ready.wait(10)
        if self.error:
            raise RuntimeError(self.error)

    def stop(self):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(5)

    def set_frame(self, key, frame):
        """frame: (altura, largura, 4) BGRA. Não modificar depois de entregar."""
        if frame.shape != (self.height, self.width, 4):
            raise ValueError(f"quadro {frame.shape} difere de {self.width}x{self.height}")
        with self._lock:
            self._frames[key] = np.ascontiguousarray(frame).reshape(-1)

    def push_audio(self, samples):
        """samples: float32 (2, n) a 48 kHz."""
        try:
            self._audio.put_nowait(samples)
        except queue.Full:
            pass  # rede atrasada: descarta em vez de acumular atraso

    def _open(self):
        from cyndilib.audio_frame import AudioSendFrame
        from cyndilib.sender import Sender
        from cyndilib.video_frame import VideoSendFrame
        from cyndilib.wrapper.ndi_structs import FourCC

        senders = {}
        for key in self.enabled:
            name, fps, has_alpha = OUTPUTS[key]
            sender = Sender(f"{self.prefix} - {name}", clock_video=False, clock_audio=False)
            video = VideoSendFrame()
            video.set_resolution(self.width, self.height)
            video.set_frame_rate(Fraction(fps, 1))
            video.set_fourcc(FourCC.BGRA if has_alpha else FourCC.BGRX)
            sender.set_video_frame(video)
            if key in ("program", "alpha"):
                audio = AudioSendFrame(max_num_samples=CHUNK)
                audio.sample_rate = SAMPLE_RATE
                audio.num_channels = 2
                sender.set_audio_frame(audio)
            sender.open()
            senders[key] = sender
        return senders

    def _run(self):
        senders = {}
        try:
            senders = self._open()
        except Exception as exc:  # biblioteca NDI ausente ou incompatível
            self.error = f"Não foi possível iniciar o NDI: {exc}"
        self._ready.set()
        if self.error:
            return
        due = {key: time.monotonic() for key in senders}
        last_count = 0.0
        try:
            while not self._stop.is_set():
                while not self._audio.empty():
                    samples = self._audio.get_nowait()
                    for key in ("program", "alpha"):
                        if key in senders:
                            for start in range(0, samples.shape[1], CHUNK):
                                senders[key].write_audio(
                                    np.ascontiguousarray(samples[:, start:start + CHUNK]))
                now = time.monotonic()
                for key, sender in senders.items():
                    if now < due[key]:
                        continue
                    period = 1 / OUTPUTS[key][1]
                    due[key] = max(due[key] + period, now)
                    with self._lock:
                        frame = self._frames.get(key)
                    if frame is not None:
                        sender.write_video(frame)
                if now - last_count > 1:
                    last_count = now
                    self.connections = {k: s.get_num_connections(0) for k, s in senders.items()}
                time.sleep(0.003)
        except Exception as exc:
            self.error = f"A saída NDI parou: {exc}"
        finally:
            for sender in senders.values():
                sender.close()
