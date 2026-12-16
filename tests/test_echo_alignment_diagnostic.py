import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import echo_alignment_diagnostic as ead  # noqa: E402

NAMES = ["x_m", "y_m", "x_normalized", "y_normalized", "speed_m_s"]
FRAME = 480


def smooth_walk(rng, n, width=8):
    w = rng.standard_normal(n + width)
    k = np.ones(width) / width
    return np.convolve(w, k, "valid")[:n]


def make_take(root, name, lag_frames, n=3000, seed=0, independent=False):
    rng = np.random.default_rng(seed)
    ctrl = np.stack([smooth_walk(rng, n) for _ in range(5)], axis=1)
    drive = ctrl[:, 0]
    drive = (drive - drive.min()) / np.ptp(drive) + 0.1
    if independent:
        drive = (lambda d: (d - d.min()) / np.ptp(d) + 0.1)(smooth_walk(rng, n))
    amp = np.roll(drive, lag_frames)
    if lag_frames > 0:
        amp[:lag_frames] = amp[lag_frames]
    amp_samples = np.repeat(amp, FRAME)
    audio = (0.5 * amp_samples / amp_samples.max()) * rng.standard_normal(n * FRAME)
    d = Path(root) / name
    (d / "raw").mkdir(parents=True)
    sf.write(d / "raw" / "audio.wav", audio.astype(np.float32), 48000, subtype="PCM_16")
    np.savez(d / "aligned_controls.npz", controls=ctrl.astype(np.float32),
             valid_mask=np.ones((n, 5), bool), frame_times_s=np.arange(n) / 100.0,
             channel_names=np.array(NAMES), audio_sample_bounds=np.array([0, n * FRAME]))
    return d


class AlignmentDiagnosticTests(unittest.TestCase):
    def test_rms_envelope_frames(self):
        x = np.concatenate([np.full(FRAME, 0.5), np.zeros(FRAME)])
        env = ead.rms_envelope(x, 2)
        self.assertTrue(np.allclose(env, [0.5, 0.0]))

    def test_recovers_injected_lag(self):
        for lag in (0, 12, 35):
            with tempfile.TemporaryDirectory() as t:
                d = make_take(t, "take", lag, seed=lag)
                res = ead.analyze_take(d, max_lag_s=1.0, n_null=100, seed=1)
                r = res["controls"]["x_m"]
                self.assertLessEqual(abs(r["best_lag_frames"] - lag), 1, (lag, r))
                self.assertGreater(r["peak_corr"], 0.5)
                self.assertTrue(r["lag_identifiable"], r)
                self.assertLess(r["p_value"], 0.05)
                self.assertEqual(r["best_lag_s"], r["best_lag_frames"] / 100.0)

    def test_excess_lag_vs_designed(self):
        with tempfile.TemporaryDirectory() as t:
            inside = ead.analyze_take(make_take(t, "a", 40, seed=3), 1.0, 50, 1)["controls"]["x_m"]
            self.assertEqual(inside["excess_frames"], 0)
            self.assertFalse(inside["excess_flag"])
            late = ead.analyze_take(make_take(t, "b", 80, seed=4), 1.0, 50, 1)["controls"]["x_m"]
            self.assertGreater(late["excess_frames"], 1)
            self.assertTrue(late["excess_flag"])
            early = ead.analyze_take(make_take(t, "c", 5, seed=5), 1.0, 50, 1)["controls"]["x_m"]
            self.assertLess(early["excess_frames"], -1)
            self.assertTrue(early["excess_flag"])

    def test_flat_correlation_not_identifiable(self):
        # Slow common trend only: correlation plateau across all lags.
        n = 3000
        t = np.linspace(0, 1, n)
        env = (1 + t) / 2 + 1e-4 * np.random.default_rng(0).standard_normal(n)
        r, _ = ead.analyze_series(ead._standardize(env), t, 100, 50, np.random.default_rng(0), 32, 52)
        self.assertFalse(r["lag_identifiable"])

    def test_excess_arithmetic(self):
        self.assertEqual(ead.excess_frames(40, 32, 52), 0)
        self.assertEqual(ead.excess_frames(60, 32, 52), 8)
        self.assertEqual(ead.excess_frames(-3, 32, 52), -35)

    def test_null_behaviour_independent_series(self):
        ps = []
        with tempfile.TemporaryDirectory() as t:
            for s in range(6):
                d = make_take(t, f"t{s}", 20, seed=100 + s, independent=True)
                r = ead.analyze_take(d, 1.0, 100, s)["controls"]["y_m"]
                ps.append(r["p_value"])
                self.assertGreaterEqual(r["p_value"], 1 / 101 - 1e-12)
                self.assertGreaterEqual(r["null_peak_p95"], 0.0)
        # Unrelated smooth series must not be systematically 'significant'.
        self.assertGreater(np.median(ps), 0.1)

    def test_does_not_modify_inputs(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_take(t, "take", 10)
            before = {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}
            ead.analyze_take(d, 1.0, 20, 1)
            after = {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}
            self.assertEqual(before, after)

    def test_constant_control_is_nan_safe(self):
        with tempfile.TemporaryDirectory() as t:
            d = make_take(t, "take", 10)
            z = dict(np.load(d / "aligned_controls.npz"))
            z["controls"][:, 4] = 1.0
            np.savez(d / "aligned_controls.npz", **z)
            r = ead.analyze_take(d, 1.0, 20, 1)["controls"]["speed_m_s"]
            self.assertIsNone(r["best_lag_frames"])
            self.assertIsNone(r["p_value"])

    def test_cli_writes_report_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            ds = Path(t) / "ds"
            ds.mkdir()
            make_take(ds, "tag1_curve_000", 30, n=1500)
            out = Path(t) / "out"
            cmd = [sys.executable, str(ROOT / "scripts" / "echo_alignment_diagnostic.py"),
                   "--dataset", str(ds), "--out", str(out), "--n-null", "20"]
            r = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            rep = json.loads((out / "report.json").read_text())
            self.assertIn("tag1_curve_000", rep["takes"])
            self.assertTrue(list(out.glob("*.png")))
            self.assertIn("report_only", rep["method"])
            marker = out / "marker.txt"
            marker.write_text("keep")
            r2 = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(r2.returncode, 0)
            self.assertEqual(marker.read_text(), "keep")

    def test_cli_refuses_empty_existing_dir(self):
        with tempfile.TemporaryDirectory() as t:
            ds = Path(t) / "ds"
            ds.mkdir()
            make_take(ds, "tk", 5, n=1200)
            out = Path(t) / "out"
            out.mkdir()
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "echo_alignment_diagnostic.py"),
                                "--dataset", str(ds), "--out", str(out)], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
