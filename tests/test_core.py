import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pypdfium2 as pdfium

from palco import render
from palco.document import Deck
from palco.remote import Remote


class DeckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "a.pdf"
        doc = pdfium.PdfDocument.new()
        doc.new_page(960, 540)
        doc.new_page(720, 540)
        doc.save(self.path)
        doc.close()
        self.deck = Deck(self.path)

    def tearDown(self):
        self.deck.close()
        self.tmp.cleanup()

    def test_render_and_alpha(self):
        self.assertEqual(self.deck.render(0).shape, (1080, 1920, 4))
        self.assertEqual(self.deck.render(1)[540, 10].tolist(), [0, 0, 0, 255])  # barra 4:3
        self.assertEqual(self.deck.render(1, transparent=True)[540, 960, 3], 0)
        keyed = render.key_background(self.deck.render(0), self.deck.content_rect(0))
        self.assertEqual(keyed[540, 960, 3], 0)

    def test_attached_media_is_saved(self):
        clip = Path(self.tmp.name) / "v.mp4"
        clip.write_bytes(b"x")
        self.deck.attach_media(1, clip)
        again = Deck(self.path)
        self.assertEqual(len(again.media(1)), 1)
        again.close()


class RemoteTest(unittest.TestCase):
    def test_pin(self):
        got = []
        remote = Remote(got.append, lambda: {"slide": 1}, port=0, host="127.0.0.1")
        base = f"http://127.0.0.1:{remote.port}"
        try:
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(base + "/cmd/next?pin=x")
            urllib.request.urlopen(f"{base}/cmd/next?pin={remote.pin}")
            with urllib.request.urlopen(f"{base}/state?pin={remote.pin}") as r:
                self.assertEqual(json.load(r), {"slide": 1})
            self.assertEqual(got, ["next"])
        finally:
            remote.stop()


if __name__ == "__main__":
    unittest.main()
