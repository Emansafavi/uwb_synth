"""Synthetic regression fixtures for the offline contact exporter."""

import json
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from scenarios.contact_export import export


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sync = self.root / "stems.wav.sync.csv"
        self.ticks = self.root / "ticks.jsonl"
        self.first = 960
        self.end = self.first + 8 * 2400
        self.samples = [self.first + 2400 * i for i in range(8)]
        self.samples[4] += 32
        self.rows = [
            dict(
                sequence=i,
                valid=d >= 0,
                distance_m=d,
                smooth_m=d if d >= 0 else None,
                gong=i == 4,
                armed=i in (2, 3),
                tension=0.4 if i < 6 else 0,
            )
            for i, d in enumerate([0.5, 0.5, 0.5, 0.8, 1.3, 1.6, -1, 2.0])
        ]
        self.logs()
        self.audio = np.zeros((self.end + 480, 6), dtype=np.int32)
        self.audio[self.first + 480, :4] = [1000, 2000, 3000, 4000]
        self.audio[self.first + 479, 4:] = 1234567
        self.audio[self.first + 480, 4:] = 0x1234F0
        self.audio[self.samples[4] + 480, 4:] = -0x3456F0
        self.audio[-1, 4:] = -256
        self.wav()

    def logs(self):
        self.sync.write_text(
            "sequence,sample_frame\n" + "".join(f"{i},{x}\n" for i, x in enumerate(self.samples))
        )
        self.ticks.write_text("".join(json.dumps(row) + "\n" for row in self.rows))

    def wav(self):
        # Independent little-endian fixture packer.
        with wave.open(str(self.root / "stems.wav"), "wb") as w:
            w.setparams((6, 3, 48000, 0, "NONE", "NONE"))
            w.writeframes(
                b"".join(int(x).to_bytes(3, "little", signed=True) for x in self.audio.flat)
            )

    def test_alignment(self):
        summary = export(self.root, self.end, 1)
        self.assertEqual(summary["invalid_frames"], 5)
        out = self.root / "paired"
        with wave.open(str(out / "audio.wav"), "rb") as w:
            self.assertEqual(w.getparams()[:4], (1, 2, 48000, 19200))
            x = np.frombuffer(w.readframes(19200), "<i2")
        self.assertEqual(np.flatnonzero(x).tolist(), [0, 9632, 19199])
        self.assertEqual(x[x != 0].tolist(), [0x1235, -0x3457, -1])
        with np.load(out / "events.npz") as e:
            self.assertEqual(e["gong_samples"].tolist(), [9632])
            self.assertEqual(np.flatnonzero(e["gong_onset"]).tolist(), [21])
        with np.load(out / "aligned_controls.npz") as a:
            c = dict(zip(a["channel_names"], a["controls"].T))
            self.assertEqual(a["audio_sample_bounds"].tolist(), [0, 19200])
            self.assertTrue(a["valid_mask"].all())
            np.testing.assert_allclose(c["pitch_hz"], 329.62756)
            np.testing.assert_allclose(c["distance_m"][20:22], [0.8, 1.3])
            self.assertEqual(np.flatnonzero(c["close_hold"]).tolist(), list(range(25)))
            self.assertEqual(np.flatnonzero(c["valid"] == 0).tolist(), list(range(30, 35)))
            np.testing.assert_array_equal(c["gate"], c["valid"])
            self.assertTrue((c["smooth_m"][30:35] == -1).all())
            self.assertNotIn("gong", c)
        manifest = json.loads((out / "alignment_manifest.json").read_text())
        self.assertEqual(manifest["contact"]["audio_start"], 1440)
        with self.assertRaises(FileExistsError):
            export(self.root, self.end, 1)

    def test_no_gong_partial_frame(self):
        self.rows[4]["gong"] = False
        self.logs()
        export(self.root, self.end - 32, 0)
        out = self.root / "paired"
        with np.load(out / "events.npz") as e:
            self.assertEqual(e["gong_samples"].size, 0)
            self.assertEqual(e["gong_onset"].tolist(), [0] * 39)
        manifest = json.loads((out / "alignment_manifest.json").read_text())
        self.assertEqual(manifest["dropped_trailing_samples"], 448)

    def rejected(self, expected=1):
        with self.assertRaises(ValueError):
            export(self.root, self.end, expected)
        self.assertFalse((self.root / "paired").exists())

    def test_reject_bad_markers(self):
        for i, frame in [(0, -1), (2, 0), (3, self.samples[3] + 64), (7, self.end)]:
            old = self.samples[i]
            self.samples[i] = frame
            self.logs()
            self.rejected()
            self.samples[i] = old
        self.samples.pop()
        self.logs()
        self.rejected()

    def test_reject_bad_states(self):
        self.rejected(expected=0)
        for key, value in [
            ("valid", 0),
            ("sequence", 5),
            ("tension", float("nan")),
            ("armed", True),
            ("smooth_m", 0.5),
            ("distance_m", 1),
        ]:
            old = self.rows[6][key]
            self.rows[6][key] = value
            self.logs()
            self.rejected()
            self.rows[6][key] = old

    def test_reject_bad_audio(self):
        for channel, sample in [(0, 0), (2, -8388608), (3, 8388607), (5, 1)]:
            old = self.audio[1440, channel]
            self.audio[1440, channel] = sample
            self.wav()
            self.rejected()
            self.audio[1440, channel] = old
        self.audio = self.audio[:-1]
        self.wav()
        self.rejected()
