"""Offline mono export tests: no audio device or SuperCollider required."""

import contextlib
import io
import struct
import tempfile
import unittest
import wave
from pathlib import Path

import export_mono


def sample(value):
    return value.to_bytes(3, "little", signed=True)


def make_wav(path, frames, channels=6, rate=48000, extensible=False):
    data = b"".join(sample(x) for frame in frames for x in frame)
    if extensible:
        fmt = struct.pack("<HHIIHHHHI", 0xFFFE, channels, rate, rate * channels * 3,
                          channels * 3, 24, 22, 24, 0)
        fmt += bytes.fromhex("0100000000001000800000aa00389b71")
        chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt
        chunks += b"JUNK" + struct.pack("<I", 1) + b"x\0"
        chunks += b"data" + struct.pack("<I", len(data)) + data
        path.write_bytes(b"RIFF" + struct.pack("<I", len(chunks) + 4) + b"WAVE" + chunks)
    else:
        with wave.open(str(path), "wb") as w:
            w.setparams((channels, 3, rate, 0, "NONE", "not compressed"))
            w.writeframes(data)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.take = Path(self.tmp.name)
        self.source = self.take / "stems.wav"

    def test_mapping_extremes_alignment_and_chunk_boundaries(self):
        frames = [(-8388608, -8388608, 8388607, 8388607, -1, 0),
                  (-8388608, 8388607, 1, 2, -3, -2),
                  (11, 13, -11, -13, 100, -100)] * 5
        make_wav(self.source, frames, extensible=True)
        original = self.source.read_bytes()
        export_mono.export(self.take, chunk_frames=2)
        for pair, name in enumerate(export_mono.OUTPUT_NAMES):
            raw = (self.take / name).read_bytes()
            self.assertEqual(raw[:4], b"RIFF")
            self.assertEqual(struct.unpack_from("<I", raw, 4)[0], len(raw) - 8)
            self.assertEqual(raw[8:16], b"WAVEfmt ")
            self.assertEqual(struct.unpack_from("<IHHIIHH", raw, 16),
                             (16, 3, 1, 48000, 192000, 4, 32))
            self.assertEqual(raw[36:40], b"data")
            self.assertEqual(struct.unpack_from("<I", raw, 40)[0], len(frames) * 4)
            got = struct.unpack_from(f"<{len(frames)}f", raw, 44)
            expected = [(f[pair*2] + f[pair*2+1]) / (2 * 2**23) for f in frames]
            self.assertEqual(got, tuple(expected))
        self.assertEqual(self.source.read_bytes(), original)

    def test_non_48k_rejected_before_outputs_created(self):
        make_wav(self.source, [(0,) * 6], rate=44100)
        original = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, r"48.*[kK]|48000"):
            export_mono.export(self.take)
        self.assertFalse(any((self.take / n).exists() for n in export_mono.OUTPUT_NAMES))
        self.assertEqual(self.source.read_bytes(), original)

    def test_existing_output_never_overwritten_or_removed(self):
        make_wav(self.source, [(0,) * 6])
        existing = self.take / "tag_2_mono.wav"
        existing.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            export_mono.export(self.take)
        self.assertEqual(existing.read_bytes(), b"keep")
        self.assertFalse((self.take / "tag_1_mono.wav").exists())

    def test_truncated_input_fails_without_outputs(self):
        make_wav(self.source, [(0,) * 6] * 4)
        self.source.write_bytes(self.source.read_bytes()[:-2])
        with self.assertRaises(ValueError):
            export_mono.export(self.take)
        self.assertFalse(any((self.take / n).exists() for n in export_mono.OUTPUT_NAMES))

    def test_invalid_format_and_partial_frame(self):
        make_wav(self.source, [(0,) * 2], channels=2)
        with self.assertRaises(ValueError):
            export_mono.export(self.take)
        make_wav(self.source, [(0,) * 6])
        raw = bytearray(self.source.read_bytes())
        struct.pack_into("<I", raw, 40, 17)
        self.source.write_bytes(raw)
        with self.assertRaises(ValueError):
            export_mono.export(self.take)

    def test_failure_after_output_creation_cleans_owned_files(self):
        make_wav(self.source, [(0,) * 6])
        from unittest.mock import patch
        with patch("export_mono.mix_chunk", side_effect=RuntimeError("fail")):
            with self.assertRaises(RuntimeError):
                export_mono.export(self.take)
        self.assertFalse(any((self.take / n).exists() for n in export_mono.OUTPUT_NAMES))

    def test_cli_requires_explicit_confirmation(self):
        make_wav(self.source, [(0,) * 6])
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertNotEqual(export_mono.main([str(self.take)]), 0)
        self.assertFalse(any((self.take / n).exists() for n in export_mono.OUTPUT_NAMES))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(export_mono.main([str(self.take), "--finalized"]), 0)


if __name__ == "__main__":
    unittest.main()
