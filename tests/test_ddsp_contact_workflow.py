import json
import importlib.util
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
        synth = SimpleNamespace(fft_convolve=lambda noise, impulse: noise * impulse)
        if os.getenv("CONTACT_DDSP"):
            synth = c.upstream(Path(os.environ["CONTACT_DDSP"]).resolve()).synth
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

    @unittest.skipUnless(os.getenv("CONTACT_DDSP"), "requires pinned DDSP modules")
    def test_real_fir_spectrum_and_block_edges(self):
        import torch
        synth = c.upstream(Path(os.environ["CONTACT_DDSP"]).resolve()).synth
        bands = torch.zeros(1, 4, 65)
        bands[..., :12] = 1
        taps = c.causal_fir(bands)[0, 0]
        self.assertEqual(taps.argmax().item(), 64)
        response = torch.fft.rfft(taps, n=4096).abs()
        self.assertLess(float((response[:256] - 1).abs().max()), .005)
        self.assertLess(float(response[640:].max()), .001)
        white = torch.zeros(1, 4, 480)
        white[0, 0, -1] = 1
        white[0, 2, 0] = -.7
        filtered = c.filtered_noise(synth, bands, white)
        expected = np.convolve(white.flatten().numpy(), taps.numpy())[:white.numel()]
        np.testing.assert_allclose(filtered.flatten().numpy(), expected, atol=1e-6)
        # A filter change must retain the previous block's excitation and
        # interpolate outputs of the two filters on the same input history.
        bands[:, 1:] = 0
        changed = c.filtered_noise(synth, bands, white)
        np.testing.assert_allclose(changed[0, 1].numpy(),
                                   expected[480:960] * (1 - np.arange(480)/480), atol=1e-6)
        self.assertLess(float(changed[:, 2:].abs().max()), 1e-6)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "requires torch")
    def test_ramp_reduces_zipper_and_preserves_phase_gradient(self):
        import torch
        levels = torch.tensor([0., 1.] * 10 + [0.]).reshape(1, -1, 1)
        ramp = c.ramp(levels, 480).flatten()
        held = levels.flatten().repeat_interleave(480)
        self.assertEqual(ramp[480], 0)
        self.assertEqual(ramp[960], 1)
        carrier = torch.cos(torch.arange(len(ramp)) * (2*np.pi*1000/48000))
        def high_energy(envelope):
            return torch.fft.rfft(carrier * envelope)[800:].abs().square().sum()
        self.assertLess(high_energy(ramp), high_energy(held) * .01)
        hz = torch.full((1, 3, 1), 110., requires_grad=True)
        phase = c.oscillator_phase(hz, 480)
        phase[0, 2, 0, 0].backward()
        torch.testing.assert_close(hz.grad.flatten(), torch.tensor([.01, .01, 0.]))

    @unittest.skipUnless(importlib.util.find_spec("torch"), "requires torch")
    def test_group_clipping_protects_small_heads(self):
        import torch
        model = c.pilot(None)
        for param in model.parameters():
            param.grad = torch.zeros_like(param)
        model.head.bias.grad[0] = 500
        model.head.bias.grad[24] = .25
        model.head.bias.grad[48] = .5
        model.gru.bias_ih_l0.grad[0] = 10
        stats = c.gradient_stats(model, clip=True)
        self.assertGreater(stats["total"], 500)
        self.assertEqual(stats["tuning"], 500)
        self.assertAlmostEqual(float(model.head.bias.grad[0]), 5, places=5)
        self.assertAlmostEqual(float(model.gru.bias_ih_l0.grad[0]), 5, places=5)
        self.assertEqual(model.head.bias.grad[24], .25)
        self.assertEqual(model.head.bias.grad[48], .5)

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
            norms = json.loads((out / "gradients.jsonl").read_text())["preclip"]
            for key in ("total", "shared", "tuning", "amplitude", "noise"):
                self.assertGreater(norms[key], 0)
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
            norms = json.loads((out / "proof.json").read_text())["preclip"]
            self.assertAlmostEqual(norms["total"], np.linalg.norm(
                [norms[k] for k in ("shared", "tuning", "amplitude", "noise")]))
            self.assertFalse((out / "gradients.jsonl").exists())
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
