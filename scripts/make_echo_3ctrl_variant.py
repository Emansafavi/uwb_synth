#!/usr/bin/env python3
"""Derive a 3-control variant of a paired-take aligned dataset (NEW dir only).

Modes
  ctrl3    keep x_normalized, y_normalized, speed_m_s/2.5 (drops x_m, y_m, which
           duplicate x_norm*8 and y_norm*6).
  const3   same 3 channels/layout, but every channel is replaced by a constant
           (per-channel mean over TRAIN takes) in train AND val. Control-ablation
           baseline (B1): no trajectory information remains.

Layout is copied from the source (take dirs with aligned_controls.npz,
alignment_manifest.json, raw/audio.wav). A stale index.json is never copied; a
fresh one is written by the trainer's loader (PairedTakeDataset). The source
dataset is never modified and the output dir must not exist.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

KEEP = ["x_normalized", "y_normalized", "speed_m_s"]
SCALE = {"x_normalized": 1.0, "y_normalized": 1.0, "speed_m_s": 1.0 / 2.5}


def derive_controls(controls, names):
    idx = [list(names).index(k) for k in KEEP]
    out = controls[:, idx].astype(np.float32).copy()
    for j, k in enumerate(KEEP):
        out[:, j] *= np.float32(SCALE[k])
    return out


def _take_dirs(src: Path):
    return sorted(d for d in src.iterdir() if d.is_dir() and (
        (d / "aligned_controls.npz").exists() or (d / "aligned_controls.npz").is_symlink()))


def make_variant(src, dst, mode="ctrl3"):
    src, dst = Path(src), Path(dst)
    if mode not in ("ctrl3", "const3"):
        raise ValueError(f"unknown mode {mode}")
    if dst.exists():
        raise FileExistsError(f"refusing to overwrite existing {dst}")
    if dst.resolve().is_relative_to(src.resolve()):
        raise ValueError("destination must be outside source")
    takes = _take_dirs(src)
    if not takes:
        raise ValueError(f"no takes in {src}")

    derived = {}
    manifests = {}
    audio = {}
    for t in takes:
        manifest = t / "alignment_manifest.json"
        controls = t / "aligned_controls.npz"
        if t.is_symlink() or manifest.is_symlink() or controls.is_symlink():
            raise ValueError(f"unexpected linked take input: {t}")
        m = json.loads(manifest.read_text())
        if m.get("split") not in ("train", "val"):
            raise ValueError(f"missing or invalid split for {t}")
        manifests[t.name] = m
        rel = Path(m.get("audio", {}).get("path", "audio.wav"))
        source = (t / rel).resolve()
        if (rel.is_absolute() or ".." in rel.parts or not source.is_relative_to(t.resolve())
                or not source.is_file() or rel.parts[0] in ("alignment_manifest.json", "aligned_controls.npz")):
            raise ValueError(f"invalid audio path in {t}: {rel}")
        audio[t.name] = (source, rel)
        with np.load(controls, allow_pickle=False) as archive:
            npz = dict(archive)
        derived[t.name] = (derive_controls(npz["controls"], npz["channel_names"]), npz)

    const = None
    if mode == "const3":
        tr = [derived[n][0] for n in derived if manifests[n].get("split") == "train"]
        const = np.concatenate(tr, axis=0).mean(axis=0).astype(np.float32)

    dst.mkdir(parents=True)
    for t in takes:
        ctrl, npz = derived[t.name]
        if const is not None:
            ctrl = np.tile(const, (ctrl.shape[0], 1)).astype(np.float32)
        out = dst / t.name
        out.mkdir()
        vm = npz["valid_mask"]
        idx = [list(npz["channel_names"]).index(k) for k in KEEP]
        np.savez(out / "aligned_controls.npz",
                 controls=ctrl,
                 valid_mask=vm[:, idx],
                 frame_times_s=npz["frame_times_s"],
                 channel_names=np.array(KEEP),
                 audio_sample_bounds=npz["audio_sample_bounds"])
        m = manifests[t.name]
        source, audio_rel = audio[t.name]
        (out / audio_rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, out / audio_rel)
        by_name = {c["name"]: c for c in m["channels"]}
        new_ch = []
        for i, k in enumerate(KEEP):
            c = dict(by_name[k])
            c["osc_address"] = f"/pilot/{k}"
            c["osc_arg_index"] = i
            if k == "speed_m_s":
                c["unit"] = "meters_per_second_div_2.5"
            new_ch.append(c)
        m["channels"] = new_ch
        m["n_channels"] = len(KEEP)
        if "validity" in m and "per_channel" in m["validity"]:
            m["validity"]["per_channel"] = {k: m["validity"]["per_channel"][k] for k in KEEP}
        m["variant_derivation"] = {
            "mode": mode,
            "source": str(src),
            "kept_channels": KEEP,
            "scales": SCALE,
            "constant_values": None if const is None else const.tolist(),
            "note": "derived dataset; source provenance fields refer to the original",
        }
        (out / "alignment_manifest.json").write_text(json.dumps(m, indent=2))
    return dst


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--src", required=True)
    p.add_argument("--dst", required=True, help="NEW directory (must not exist)")
    p.add_argument("--mode", default="ctrl3", choices=["ctrl3", "const3"])
    a = p.parse_args(argv)
    d = make_variant(a.src, a.dst, a.mode)
    print(f"wrote {d} (mode={a.mode}); index.json is built by the loader on first use")
    return 0


if __name__ == "__main__":
    sys.exit(main())
