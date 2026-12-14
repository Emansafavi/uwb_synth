"""Tests for the manual IDE recording workflow without audio or hardware."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import record_take


class RecordTakeTests(unittest.TestCase):
    def test_sc_string_escapes_paths(self):
        self.assertEqual(record_take.sc_string('a "b"\\c'), '"a \\"b\\"\\\\c"')
        with self.assertRaises(ValueError):
            record_take.sc_string("bad\npath")

    def test_invalid_ids_do_not_create_take(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = json.loads(record_take.DEFAULT_ROOM.read_text())
            config["tag_ids"] = [True, 1]
            room = Path(tmp) / "room.json"
            room.write_text(json.dumps(config))
            take = Path(tmp) / "take"
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertNotEqual(record_take.main([str(take), "--room", str(room)]), 0)
            self.assertFalse(take.exists())

    def test_decline_does_not_launch_and_preserves_existing_take(self):
        with tempfile.TemporaryDirectory() as tmp:
            take = Path(tmp) / "take"
            with patch("builtins.input", return_value="no"), patch("record_take.subprocess.run") as run:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertNotEqual(record_take.main([str(take), "--demo"]), 0)
                run.assert_not_called()
            self.assertTrue((take / "room.json").exists())
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertNotEqual(record_take.main([str(take), "--demo"]), 0)

    def test_confirmation_launches_with_snapshot_and_finalization_instructions(self):
        with tempfile.TemporaryDirectory() as tmp:
            take = Path(tmp) / 'take "one"'
            output = io.StringIO()
            with patch("builtins.input", return_value="RECORDING"), \
                    patch("record_take.subprocess.run") as run, contextlib.redirect_stdout(output):
                run.return_value.returncode = 0
                self.assertEqual(record_take.main([str(take), "--demo", "--osc-port", "6000"]), 0)
            command = run.call_args.args[0]
            self.assertIn("--demo", command)
            self.assertIn(str(take / "room.json"), command)
            self.assertIn("6000", command)
            self.assertIn("~danceStopCapture.value", output.getvalue())
            self.assertIn("export_mono.py", output.getvalue())
            self.assertIn("--finalized", output.getvalue())
            self.assertIn('\\"one\\"', output.getvalue())

    def test_interrupt_still_instructs_finalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = io.StringIO()
            with patch("builtins.input", return_value="RECORDING"), \
                    patch("record_take.subprocess.run", side_effect=KeyboardInterrupt), \
                    contextlib.redirect_stdout(output):
                record_take.main([str(Path(tmp) / "take")])
            self.assertIn("Finalized", output.getvalue())


if __name__ == "__main__":
    unittest.main()
