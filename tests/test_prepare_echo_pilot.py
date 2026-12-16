import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from positions import osc_message
from scripts.prepare_echo_pilot import convert_dataset, decode_osc


class PilotTests(unittest.TestCase):
    def fixture(self, root, name):
        take = root / name
        take.mkdir()
        sf.write(take / "tag_1_mono.wav", np.zeros(48000, dtype=np.float32), 48000, subtype="FLOAT")
        rows = []
        with (take / "ticks.jsonl").open("w") as f:
            for i in range(20):
                packets = [osc_message("/uwb/tag", 37, 1.0, 2.0, 1., 0., 0., 0., 1.),
                           osc_message("/uwb/motion", 37, .1, .2, .3),
                           osc_message("/uwb/sync", i)]
                f.write(json.dumps({"sequence": i, "osc_hex": [p.hex() for p in packets]}) + "\n")
                rows.append(["tick", i, i * 2432, 48000, 64])
        with (take / "stems.wav.sync.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["event", "sequence", "frame", "sample_rate", "block_size"])
            writer.writerow(["start", "", 0, 48000, 64])
            writer.writerows(rows)
        return take

    def test_decoder_and_truncation(self):
        self.assertEqual(decode_osc(osc_message("/uwb/sync", 42)), ("/uwb/sync", (42,)))
        with self.assertRaises(ValueError):
            decode_osc(b"/uwb/tag")

    def test_dataset_loader_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = self.fixture(root, "a"), self.fixture(root, "b")
            out = root / "out"
            convert_dataset([a], [b], out, 37, max_gap_s=.2)
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "paired_data_under_test", "/home/marcello/Documents/interactive_ddsp/engine_ddsp/paired_data.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            PairedTakeDataset = module.PairedTakeDataset
            for split in ("train", "val"):
                ds = PairedTakeDataset(str(out), split, chunk_s=.1, train=False)
                item = ds[0]
                self.assertEqual(item["controls"].shape, (10, 5))
                self.assertTrue(np.isfinite(item["controls"]).all())
                self.assertEqual(item["channel_names"], ["x_m", "y_m", "x_normalized", "y_normalized", "speed_m_s"])
            with self.assertRaises(FileExistsError):
                convert_dataset([a], [b], out, 37, max_gap_s=.2)

    def test_missing_marker_splits_segment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = self.fixture(root, "a"), self.fixture(root, "b")
            p = a / "stems.wav.sync.csv"
            lines = p.read_text().splitlines()
            p.write_text("\n".join(lines[:7] + lines[8:]) + "\n")
            convert_dataset([a], [b], root / "out", 37, max_gap_s=.2)
            provenance = json.loads((root / "out/tag1_curve_000/alignment_manifest.json").read_text())["pilot_derivation"]
            self.assertGreater(provenance["source_sample_bounds"][0], 0)
            self.assertEqual(provenance["exclusion_counts"]["missing_marker"], 1)

    def test_missing_motion_splits_and_longest_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = self.fixture(root, "a"), self.fixture(root, "b")
            p = a / "ticks.jsonl"
            ticks = [json.loads(line) for line in p.read_text().splitlines()]
            ticks[8]["osc_hex"].pop(1)
            p.write_text("".join(json.dumps(t) + "\n" for t in ticks))
            convert_dataset([a], [b], root / "out", 37)
            provenance = json.loads((root / "out/tag1_curve_000/alignment_manifest.json").read_text())["pilot_derivation"]
            self.assertEqual(provenance["selected_marker_sequences"], [9, 19])
            self.assertEqual(provenance["exclusion_counts"]["missing_motion"], 1)

    def test_inactive_tick_and_marker_gap_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = self.fixture(root, "a"), self.fixture(root, "b")
            p = a / "ticks.jsonl"
            ticks = [json.loads(line) for line in p.read_text().splitlines()]
            ticks[3]["osc_hex"][0] = osc_message("/uwb/tag", 37, 0., 0., 0., 0., 0., 0., 0.).hex()
            p.write_text("".join(json.dumps(t) + "\n" for t in ticks))
            p = a / "stems.wav.sync.csv"
            lines = p.read_text().splitlines()
            # A missing marker also guarantees a marker gap larger than this threshold.
            p.write_text("\n".join(lines[:12] + lines[13:]) + "\n")
            convert_dataset([a], [b], root / "out", 37, max_gap_s=.075)
            x = json.loads((root / "out/tag1_curve_000/alignment_manifest.json").read_text())["pilot_derivation"]
            self.assertEqual(x["exclusion_counts"]["inactive_tag"], 1)
            self.assertEqual(x["exclusion_counts"]["missing_marker"], 1)
            self.assertEqual(x["selected_marker_sequences"], [11, 19])

    def test_gap_without_missing_marker_splits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = self.fixture(root, "a"), self.fixture(root, "b")
            p = a / "stems.wav.sync.csv"
            with p.open() as f:
                rows = list(csv.reader(f))
            # Compress the first 10 intervals, leaving a single longer interval.
            for i, row in enumerate(rows[2:12]):
                row[2] = str(i * 1216)
            with p.open("w", newline="") as f:
                csv.writer(f).writerows(rows)
            convert_dataset([a], [b], root / "out", 37, max_gap_s=.075)
            x = json.loads((root / "out/tag1_curve_000/alignment_manifest.json").read_text())["pilot_derivation"]
            self.assertEqual(x["exclusion_counts"]["marker_gap"], 1)
            self.assertEqual(x["selected_marker_sequences"], [10, 19])
