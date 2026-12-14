"""Verify capture metadata, tick persistence, and fresh-session protection."""

import json
import tempfile
import unittest
from pathlib import Path

from session_capture import Capture


class SessionCaptureTests(unittest.TestCase):
    """Exercise the context manager using temporary directories."""

    def test_records_metadata_and_multiple_ticks(self):
        """A session keeps its geometry and exact submitted OSC bytes."""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "take"
            ticks = [{"sequence": 0, "osc_hex": ["00ff"]}, {"sequence": 1, "osc_hex": []}]
            with Capture(path, {"width_m": 10}, True) as capture:
                for tick in ticks:
                    capture.record_tick(tick)
            metadata = json.loads((path / "session.json").read_text())
            self.assertEqual(metadata["schema_version"], 1)
            self.assertEqual(metadata["mode"], "demo")
            self.assertEqual(metadata["room"], {"width_m": 10})
            self.assertGreater(metadata["started_monotonic_ns"], 0)
            self.assertEqual(
                [json.loads(row) for row in (path / "ticks.jsonl").read_text().splitlines()],
                ticks,
            )

    def test_refuses_to_overwrite_an_existing_take(self):
        """Reusing a capture directory preserves previous control data."""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            with Capture(path, {}, False):
                pass
            with self.assertRaises(FileExistsError):
                with Capture(path, {}, True):
                    self.fail("An existing take was opened")
            self.assertEqual(json.loads((path / "session.json").read_text())["mode"], "live")

    def test_disabled_capture_accepts_ticks_without_opening_a_stream(self):
        """Omitting capture keeps the normal playback path available."""
        with Capture(None, {}, False) as capture:
            capture.record_tick({"osc_hex": []})
            self.assertIsNone(capture.stream)
