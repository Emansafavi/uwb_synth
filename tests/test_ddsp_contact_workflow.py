import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_sealed_family_collision(self):
        families = {}
        rows = [{"take": f"contactD_curve_{i:03}", "family": str(i),
                 "split": "train" if i <= 18 else "val" if i <= 24 else "test"}
                for i in range(1, 31)]
        c.select(rows, 1, families)
        other = [{"take": f"contactD_curve_{i:03}", "family": str(i),
                  "split": "val" if i in (33, 34, 37, 38, 53, 54) else "train"}
                 for i in range(31, 55)]
        other[0]["family"] = "25"
        with self.assertRaisesRegex(ValueError, "family"):
            c.select(other, 2, families)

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
            report = Path(tmp).resolve() / "proof.json"
            contract = {"seed": 1}
            report.write_text(json.dumps({"contract": contract, "passed": True,
                                          "per_val_take": [1.] * 12, "initial_loss": 1.}))
            c.verify(report, contract)
            link = report.parent / "other"
            link.mkdir()
            (link / "proof.json").symlink_to(report)
            with self.assertRaises(ValueError):
                c.verify(link / "proof.json", contract)
            with self.assertRaises(ValueError):
                c.verify(report, contract, [report.parent])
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
        self.assertLess(float(model.centres.min()), 34.65)
        self.assertTrue(torch.all(model.centres[1:] / model.centres[:-1] < np.exp(.48)))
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

    def test_ablations_preserve_source(self):
        original = np.array([[0, 0], [.2, 1], [.8, 1], [1, 1]], dtype=np.float32)
        pair = original.copy()
        np.testing.assert_array_equal(c.ablate(pair, "constant"),
                                      [[0, 0], [.5, 1], [.5, 1], [.5, 1]])
        np.testing.assert_array_equal(c.ablate(pair, "shift"), original[[2, 3, 0, 1]])
        np.testing.assert_array_equal(pair, original)

    @unittest.skipUnless(os.getenv("CONTACT_DDSP"), "requires pinned DDSP modules")
    def test_synthetic_optimizer_checkpoint_and_rescore(self):
        import torch
        api = c.upstream(Path(os.environ["CONTACT_DDSP"]).resolve())
        with tempfile.TemporaryDirectory() as tmp, torch.random.fork_rng(devices=[]):
            out = Path(tmp)
            torch.manual_seed(7)
            model = c.pilot(api.synth)
            before = model.head.weight.detach().clone()
            pair = np.ones((2000, 2), dtype=np.float32)
            pair[:, 0] = np.linspace(0, 1, 2000)
            audio = np.sin(np.arange(960000) * .03).astype(np.float32) * .01
            datasets = {"train": [dict(controls=pair, audio=audio)],
                        "val": [dict(controls=pair[::-1].copy(), audio=audio)]}
            contract = {"epochs": 1}
            c.train(api, model, datasets, "cpu", out, contract)
            self.assertFalse(torch.equal(before, model.head.weight))
            stats = json.loads((out / "metrics.jsonl").read_text())
            checks = json.loads((out / "diagnostics.json").read_text())
            for name in ("best", "final"):
                checkpoint = torch.load(out / f"{name}.pt", weights_only=True)
                self.assertEqual(checkpoint["contract"], contract)
                self.assertEqual(checks[name]["aligned"], stats["per_val_take"])
                for key in ("constant", "shift"):
                    self.assertTrue(np.isfinite(checks[name][key]).all())
                    self.assertNotEqual(checks[name][key], checks[name]["aligned"])
            path = out / "best.pt"
            saved = path.read_bytes()
            files = set(out.iterdir())
            with patch("torch.save", side_effect=OSError("interrupted")), self.assertRaises(OSError):
                c.save_checkpoint({}, path)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(set(out.iterdir()), files)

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
            self.assertEqual([r["batch"] for r in rows],
                             [name for name in c.BATCHES for _ in range(24)])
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
