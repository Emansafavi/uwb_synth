import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError as exc:
    raise unittest.SkipTest("Contact workflow requires NumPy") from exc

from ddsp_contact_workflow import contact as c


class ContactTests(unittest.TestCase):
    def test_pair_is_causal_and_ignores_all_other_channels(self):
        x = np.full((4, 9), np.nan, np.float32)
        x[:, 0] = [-1, 10, 4, 0]
        x[:, 2] = [0, 1, 1, 1]
        expected = [[0, 0], [0, 1], [.6, 1], [1, 1]]
        np.testing.assert_allclose(c.project(x), expected)
        x[:, 1] = 100
        x[3, 0] = 7
        np.testing.assert_allclose(c.project(x)[:3], expected[:3])

    def test_invalid_sensor_data(self):
        for distance, valid in [(-1, 1), (11, 1), (np.nan, 0), (0, .5)]:
            with self.assertRaises(ValueError):
                c.project(np.array([[distance, 0, valid]]))

    def test_split_contract(self):
        rows = [{"take": f"contactD_curve_{i:03}", "family": str((i-1)//3),
                 "split": "train" if i <= 18 else "val" if i <= 24 else "test"}
                for i in range(1, 31)]
        selected = c.select(rows, 1)
        self.assertEqual(len(selected), 24)
        self.assertEqual(selected[-1]["take"], "contactD_curve_024")
        for change in ({"split": "train"}, {"family": "0"}, {"take": "../x"}):
            with self.assertRaises(ValueError):
                c.select(rows[:-1] + [dict(rows[-1], **change)], 1)

    def test_reject_reuse_and_nested_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "index.json").touch()
            with self.assertRaises(FileExistsError):
                c.fresh(root, [])
            with self.assertRaises(ValueError):
                c.fresh(root / "out", [root])
            self.assertFalse((root / "out").exists())

    def test_checked_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "file").write_bytes(b"abc")
            checks = {"file": c.digest(b"abc")}
            self.assertEqual(c.checked(root, "file", checks), b"abc")
            (root / "file").write_bytes(b"x")
            with self.assertRaises(ValueError):
                c.checked(root, "file", checks)
            (root / "link").symlink_to(root / "file")
            with self.assertRaises(ValueError):
                c.checked(root, "link", {"link": c.digest(b"x")})

    def test_projection_schema_and_coverage(self):
        data = dict(controls=np.zeros((2000, 9)), valid_mask=np.ones((2000, 9), bool),
                    channel_names=np.array(c.SOURCE), frame_times_s=np.arange(2000)/100,
                    audio_sample_bounds=np.array([0, 960000]))
        data["controls"][:, 0] = -1
        result = c.convert(data)
        self.assertTrue(result["valid_mask"].all())
        self.assertFalse(result["controls"].any())
        self.assertEqual(list(result["channel_names"]), ["proximity", "valid"])
        for key in data:
            with self.subTest(key=key), self.assertRaises(ValueError):
                c.convert(dict(data, **{key: data[key][1:]}))
        data["controls"][1, [0, 2]] = 1
        with self.assertRaises(ValueError):
            c.convert(data)
        data["controls"][:, 0] = -1
        data["controls"][:, 2] = 0
        data["valid_mask"][0, 0] = False
        with self.assertRaises(ValueError):
            c.convert(data)

    def test_proof_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "proof.json"
            contract = {"seed": 1}
            report.write_text(json.dumps({"contract": contract, "passed": True,
                                          "per_val_take": [1.] * 12, "initial_loss": 1.}))
            c.verify(report, contract)
            with self.assertRaises(ValueError):
                c.verify(report, {"seed": 2})
            report.write_text(json.dumps({"contract": contract, "passed": False}))
            with self.assertRaises(ValueError):
                c.verify(report, contract)

    def test_pilot_causality_and_noise_replay(self):
        try:
            import torch
        except ImportError:
            self.skipTest("Contact pilot requires PyTorch")
        from types import SimpleNamespace
        synth = SimpleNamespace(amp_to_impulse_response=lambda bands, size: bands.mean(-1, True),
                                fft_convolve=lambda noise, impulse: noise * impulse)
        model = c.pilot(synth)
        pair = torch.rand(1, 10, 2)
        with torch.no_grad():
            torch.manual_seed(42)
            first = model(pair)
            pair[:, 5:] = 0
            torch.manual_seed(42)
            second = model(pair)
            self.assertEqual(first.shape, (1, 4800))
            self.assertTrue(torch.equal(first[:, :2400], second[:, :2400]))
            self.assertFalse(torch.equal(first[:, 2400:], second[:, 2400:]))

    @unittest.skipUnless(os.getenv("CONTACT_RECORDINGS") and os.getenv("CONTACT_DDSP"),
                         "requires both frozen collections and pinned DDSP modules")
    def test_external_proof_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp).resolve() / "proof"
            subprocess.run([sys.executable, "-B", c.__file__, "proof", "--epochs", "1",
                            "--recordings", os.environ["CONTACT_RECORDINGS"],
                            "--ddsp", os.environ["CONTACT_DDSP"], "--out", str(out)], check=True)
            c.verify(out / "proof.json", json.loads((out / "contract.json").read_text()))
            rows = json.loads((out / "splits.json").read_text())
            self.assertEqual(sum(r["split"] == "train" for r in rows), 36)
            self.assertEqual(sum(r["split"] == "val" for r in rows), 12)
            self.assertFalse(list(out.rglob("*.pt")))
            paired = out / "paired"
            self.assertEqual(sorted(p.name for p in paired.iterdir() if p.is_dir()),
                             [r["take"] for r in rows])
            for row in rows:
                self.assertNotIn(int(row["take"][-3:]), range(25, 31))
                folder = paired / row["take"]
                self.assertEqual({p.name for p in folder.iterdir()},
                                 {"audio.wav", "aligned_controls.npz", "alignment_manifest.json"})
                with np.load(folder / "aligned_controls.npz") as data:
                    self.assertEqual(list(data["channel_names"]), ["proximity", "valid"])
                    self.assertEqual(data["controls"].shape, (2000, 2))
                    self.assertTrue(data["valid_mask"].all())
