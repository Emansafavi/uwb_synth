#!/usr/bin/env python3
"""Report-only control-audio alignment diagnostic for the paired echo pilot.

Cross-correlates the 100 Hz RMS envelope of each take's audio against each
control (and derived speed-like series) and compares the best lag with the
lag the synth/controller are designed to introduce. Never modifies inputs.
Lag convention: positive lag = audio envelope FOLLOWS the control.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

FRAME = 480
FPS = 100
# Designed lag window (seconds). Synth Lag.kr times 0.2-0.4 s (dance.scd:55-76)
# plus controller smoothing 0.12 s (positions.py smoothing_s). The 0.35 s
# controller hold only bridges dropouts and is not a steady-state delay.
DESIGNED_LAG_MIN_S = 0.2 + 0.12
DESIGNED_LAG_MAX_S = 0.4 + 0.12
EXCESS_TOL_FRAMES = 1
# A lag is only called identifiable if p<0.05, not at the search edge, and the
# peak is sharp: <= 21 lags (0.2 s) within 95% of the peak |corr|.
PLATEAU_MAX_FRAMES = 21
PEAK_MIN_CORR = 0.2


def rms_envelope(audio, n_frames):
    """RMS per 480-sample frame (frame i = samples [480i, 480i+480))."""
    a = np.asarray(audio, dtype=np.float64)
    if a.ndim > 1:
        a = a.mean(axis=1)
    if len(a) < n_frames * FRAME:
        raise ValueError("audio shorter than control frames")
    blocks = a[: n_frames * FRAME].reshape(n_frames, FRAME)
    return np.sqrt((blocks ** 2).mean(axis=1))


def excess_frames(lag_frames, designed_min_frames, designed_max_frames):
    """0 inside the designed window, else signed distance to nearest edge."""
    if lag_frames > designed_max_frames:
        return int(lag_frames - designed_max_frames)
    if lag_frames < designed_min_frames:
        return int(lag_frames - designed_min_frames)
    return 0


def _standardize(x):
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean()
    s = x.std()
    return None if not np.isfinite(s) or s < 1e-12 else x / s


def xcorr(x, y, max_lag):
    """corr[L] = mean_t x[t]*y[t+L] for L in -max_lag..max_lag (standardized inputs)."""
    n = len(x)
    size = 1 << (2 * n - 1).bit_length()
    full = np.fft.irfft(np.conj(np.fft.rfft(x, size)) * np.fft.rfft(y, size), size)
    lags = np.arange(-max_lag, max_lag + 1)
    vals = full[lags % size]
    return lags, vals / (n - np.abs(lags))


def derived_series(controls, names):
    idx = {n: i for i, n in enumerate(names)}
    series = {n: controls[:, i].astype(np.float64) for n, i in idx.items()}
    for n in ("x_m", "y_m", "x_normalized", "y_normalized"):
        if n in idx:
            series[f"abs_d_{n}"] = np.abs(np.gradient(series[n])) * FPS
    if "x_m" in idx and "y_m" in idx:
        series["path_speed_m_s"] = np.hypot(np.gradient(series["x_m"]),
                                            np.gradient(series["y_m"])) * FPS
    return series


def analyze_series(env_std, ctrl, max_lag, n_null, rng, dmin, dmax):
    base = {"best_lag_frames": None, "best_lag_s": None, "peak_corr": None,
            "p_value": None, "null_peak_p95": None, "designed_window_frames": [dmin, dmax],
            "excess_frames": None, "excess_s": None, "excess_flag": None,
            "plateau_width_frames": None, "at_search_edge": None, "lag_identifiable": None}
    cs = _standardize(ctrl)
    if cs is None or env_std is None:
        base["note"] = "constant series; correlation undefined"
        return base, None
    lags, c = xcorr(cs, env_std, max_lag)
    k = int(np.argmax(np.abs(c)))
    lag, peak = int(lags[k]), float(c[k])
    n = len(cs)
    min_shift = max(2 * max_lag + 1, n // 10)
    if n <= 2 * min_shift:
        raise ValueError("take too short for the circular-shift null")
    null = np.empty(n_null)
    for i, s in enumerate(rng.integers(min_shift, n - min_shift + 1, size=n_null)):
        null[i] = np.abs(xcorr(cs, np.roll(env_std, int(s)), max_lag)[1]).max()
    p = (1 + int((null >= abs(peak)).sum())) / (n_null + 1)
    ex = excess_frames(lag, dmin, dmax)
    plateau = int((np.abs(c) >= 0.95 * abs(peak)).sum())
    edge = bool(abs(lag) >= max_lag - 5)
    base.update(best_lag_frames=lag, best_lag_s=lag / FPS, peak_corr=peak, p_value=float(p),
                null_peak_p95=float(np.percentile(null, 95)), excess_frames=ex,
                excess_s=ex / FPS, excess_flag=bool(abs(ex) > EXCESS_TOL_FRAMES),
                plateau_width_frames=plateau, at_search_edge=edge,
                lag_identifiable=bool(p < 0.05 and abs(peak) >= PEAK_MIN_CORR and not edge and plateau <= PLATEAU_MAX_FRAMES))
    return base, (lags, c)


def analyze_take(take_dir, max_lag_s=1.0, n_null=200, seed=0,
                 designed_min_s=DESIGNED_LAG_MIN_S, designed_max_s=DESIGNED_LAG_MAX_S,
                 keep_curves=False):
    take_dir = Path(take_dir)
    z = np.load(take_dir / "aligned_controls.npz")
    controls, valid = z["controls"], z["valid_mask"]
    names = [str(n) for n in z["channel_names"]]
    audio, sr = sf.read(take_dir / "raw" / "audio.wav", dtype="float64", always_2d=False)
    if sr != 48000:
        raise ValueError(f"{take_dir}: expected 48 kHz audio, got {sr}")
    n = controls.shape[0]
    env = rms_envelope(audio, n)
    max_lag = int(round(max_lag_s * FPS))
    dmin, dmax = int(round(designed_min_s * FPS)), int(round(designed_max_s * FPS))
    rng = np.random.default_rng(seed)
    env_std = _standardize(env)
    result = {"n_frames": int(n), "duration_s": n / FPS,
              "all_controls_valid": bool(valid.all()), "controls": {}}
    curves = {}
    for name, series in derived_series(controls, names).items():
        r, curve = analyze_series(env_std, series, max_lag, n_null, rng, dmin, dmax)
        result["controls"][name] = r
        curves[name] = curve
    result["_env"] = env
    result["_series"] = derived_series(controls, names)
    result["_curves"] = curves
    if not keep_curves:
        pass
    return result


def plot_take(take_id, res, max_lag, dmin, dmax, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(res["controls"])
    fig, axes = plt.subplots(1 + (len(names) + 1) // 2, 2, figsize=(13, 3 + 2.0 * ((len(names) + 1) // 2)))
    t = np.arange(len(res["_env"])) / FPS
    top = axes[0, 0]
    top.plot(t, res["_env"], lw=0.8)
    top.set_title(f"{take_id}: audio RMS envelope (100 Hz)")
    top.set_xlabel("s")
    ts = axes[0, 1]
    for nm in ("x_normalized", "y_normalized", "speed_m_s"):
        s = res["_series"].get(nm)
        if s is not None:
            ts.plot(t, (s - s.mean()) / (s.std() or 1), lw=0.7, label=nm)
    ts.legend(fontsize=7)
    ts.set_title("controls (z-scored)")
    ts.set_xlabel("s")
    flat = [a for row in axes[1:] for a in row]
    for ax, nm in zip(flat, names):
        cur = res["_curves"][nm]
        r = res["controls"][nm]
        ax.axvspan(dmin / FPS, dmax / FPS, color="green", alpha=0.15, label="designed")
        if cur is not None:
            ax.plot(cur[0] / FPS, cur[1], lw=0.9)
            ax.axvline(r["best_lag_s"], color="r", lw=0.8)
            ax.set_title(f"{nm}: lag {r['best_lag_s']:+.2f}s r={r['peak_corr']:+.2f} p={r['p_value']:.3f}",
                         fontsize=8)
        else:
            ax.set_title(f"{nm}: constant", fontsize=8)
        ax.set_xlim(-max_lag / FPS, max_lag / FPS)
        ax.set_xlabel("lag s (+ = audio follows control)", fontsize=7)
    for ax in flat[len(names):]:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def discover_takes(dataset):
    return sorted(p.parent for p in Path(dataset).glob("*/aligned_controls.npz")
                  if (p.parent / "raw" / "audio.wav").is_file())


def split_map(dataset):
    idx = Path(dataset) / "index.json"
    if not idx.is_file():
        return {}
    try:
        return {Path(f["path"]).parent.name: f.get("split") for f in json.loads(idx.read_text())["files"]}
    except (KeyError, ValueError, TypeError):
        return {}


def main(argv=None):
    base = Path("/home/marcello/Documents/uwb_synth/recordings/synthetic_pilot_20261216")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=base / "alignment_diag_v1")
    ap.add_argument("--max-lag-s", type=float, default=1.0)
    ap.add_argument("--n-null", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--clip-s", type=float, default=10.0, help="audio clip length per take (0 disables)")
    a = ap.parse_args(argv)
    if a.out.exists():
        print(f"refusing to overwrite existing output: {a.out}", file=sys.stderr)
        return 2
    takes = discover_takes(a.dataset)
    if not takes:
        print(f"no takes (*/aligned_controls.npz + raw/audio.wav) in {a.dataset}", file=sys.stderr)
        return 2
    results = {}
    for d in takes:
        results[d.name] = analyze_take(d, a.max_lag_s, a.n_null, a.seed)
    a.out.mkdir(parents=True)
    dmin, dmax = int(round(DESIGNED_LAG_MIN_S * FPS)), int(round(DESIGNED_LAG_MAX_S * FPS))
    splits = split_map(a.dataset)
    report = {"method": {
        "report_only": True, "modifies_data": False,
        "envelope": "RMS per 480-sample frame at 48 kHz = 100 Hz",
        "lag_convention": "positive = audio envelope follows control",
        "max_lag_s": a.max_lag_s, "n_null": a.n_null, "seed": a.seed,
        "null": "circular shifts of the envelope (shift >= max(2*max_lag, n/10) frames); "
                "statistic = max |corr| over lags; p=(1+#null>=obs)/(N+1); not corrected "
                "across controls/takes",
        "designed_lag_window_s": [DESIGNED_LAG_MIN_S, DESIGNED_LAG_MAX_S],
        "designed_lag_basis": "synth Lag.kr 0.2-0.4 s + controller smoothing 0.12 s; "
                              "hold 0.35 s is dropout bridging, not steady delay",
        "identifiable_definition": "p<0.05, |peak|>=0.2, peak not within 5 frames of search edge, <=21 lags within 95% of peak |corr|; "
                                  "excess flags on non-identifiable lags are not evidence of misalignment",
        "excess_definition": "0 inside window else signed frames to nearest edge; flag if |excess|>1 frame",
        "caveat": "envelope correlation is not onset-accurate alignment",
        "dataset": str(a.dataset)}, "takes": {}}
    for name, res in results.items():
        png = a.out / f"{name}_alignment.png"
        plot_take(name, res, int(round(a.max_lag_s * FPS)), dmin, dmax, png)
        entry = {k: v for k, v in res.items() if not k.startswith("_")}
        entry["split"] = splits.get(name)
        entry["plot"] = png.name
        if a.clip_s > 0:
            audio, sr = sf.read(a.dataset / name / "raw" / "audio.wav", dtype="int16")
            clip = a.out / f"{name}_clip.wav"
            sf.write(clip, audio[: int(a.clip_s * sr)], sr, subtype="PCM_16")
            entry["clip"] = clip.name
        report["takes"][name] = entry
    (a.out / "report.json").write_text(json.dumps(report, indent=2))
    print(f"{'take':16} {'control':20} {'lag_s':>6} {'r':>6} {'p':>6} {'excess_f':>8} flag")
    for name, e in report["takes"].items():
        for c, r in e["controls"].items():
            if r["best_lag_frames"] is None:
                print(f"{name:16} {c:20} (constant)")
                continue
            print(f"{name:16} {c:20} {r['best_lag_s']:6.2f} {r['peak_corr']:6.2f} "
                  f"{r['p_value']:6.3f} {r['excess_frames']:8d} {'EXCESS' if r['excess_flag'] else ''}"
                  f" {'ident' if r['lag_identifiable'] else 'NOT-IDENT'} w={r['plateau_width_frames']}")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
