#!/usr/bin/env python3
"""Convert marked UWB takes to a whole-take-split PairedTakeDataset pilot."""
import argparse
import csv
import hashlib
import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

PREPARE = Path("/home/marcello/Documents/interactive_ddsp/prepare_paired_take.py")
NAMES = ("x_m", "y_m", "x_normalized", "y_normalized", "speed_m_s")
UNITS = ("meters", "meters", "dimensionless", "dimensionless", "meters_per_second")


def decode_osc(packet):
    """Decode the numeric OSC datagrams emitted by positions.py, rejecting malformed data."""
    def string(offset):
        end = packet.find(b"\0", offset)
        if end < 0:
            raise ValueError("unterminated OSC string")
        next_offset = (end + 4) & ~3
        if next_offset > len(packet) or any(packet[end:next_offset]):
            raise ValueError("invalid OSC padding")
        return packet[offset:end].decode("ascii"), next_offset
    address, offset = string(0)
    types, offset = string(offset)
    if not address.startswith("/") or not types.startswith(",") or any(t not in "if" for t in types[1:]):
        raise ValueError("unsupported OSC packet")
    fmt = ">" + types[1:]
    if len(packet) - offset != struct.calcsize(fmt):
        raise ValueError("invalid OSC payload length")
    return address, struct.unpack(fmt, packet[offset:])


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def convert_take(source, dest, tag, split, max_gap_s):
    audio_path = source / "tag_1_mono.wav"
    ticks_path = source / "ticks.jsonl"
    sync_path = source / "stems.wav.sync.csv"
    info = sf.info(audio_path)
    if info.samplerate != 48000 or info.channels != 1 or info.subtype != "FLOAT":
        raise ValueError(f"{audio_path}: expected mono 48 kHz FLOAT WAV")
    ticks = {}
    with ticks_path.open() as f:
        for line in f:
            tick = json.loads(line)
            seq = tick["sequence"]
            if not isinstance(seq, int) or isinstance(seq, bool) or seq in ticks or (ticks and seq <= next(reversed(ticks))):
                raise ValueError("tick sequences must be unique and strictly increasing")
            packets = [decode_osc(bytes.fromhex(p)) for p in tick["osc_hex"]]
            selected = {}
            if "send_error" in tick or not packets or packets[-1] != ("/uwb/sync", (seq,)):
                selected["_invalid"] = "incomplete_submission"
            for address, args in packets:
                if address in ("/uwb/tag", "/uwb/motion"):
                    expected = 8 if address == "/uwb/tag" else 4
                    if len(args) != expected:
                        raise ValueError("unexpected control argument count")
                    if not isinstance(args[0], int) or any(not isinstance(x, float) for x in args[1:]):
                        raise ValueError("unexpected control argument types")
                    if args[0] == tag:
                        if address in selected:
                            raise ValueError("duplicate tag packet")
                        selected[address] = args
            ticks[seq] = selected
    with sync_path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or rows[0]["event"] != "start" or rows[0]["sequence"] or int(rows[0]["frame"]) != 0:
        raise ValueError("missing frame-zero start marker")
    frames, sequences = [], []
    for row in rows:
        if int(row["sample_rate"]) != 48000 or int(row["block_size"]) <= 0:
            raise ValueError("invalid sync sample rate or block size")
        if row["block_size"] != rows[0]["block_size"]:
            raise ValueError("sync block size changed")
        if row is rows[0]:
            continue
        if row["event"] != "tick":
            raise ValueError("unexpected sync event")
        seq, frame = int(row["sequence"]), int(row["frame"])
        if seq not in ticks or (sequences and (seq <= sequences[-1] or frame <= frames[-1])):
            raise ValueError("marker sequence/frame missing, duplicated or unordered")
        if frame < 0 or frame > info.frames or frame % int(row["block_size"]):
            raise ValueError("marker outside audio or off server block grid")
        sequences.append(seq)
        frames.append(frame)
    if len(frames) < 2:
        raise ValueError("insufficient markers")
    marker_frames = dict(zip(sequences, frames))
    exclusions = {}
    candidates = []
    current = []
    def exclude(reason):
        exclusions[reason] = exclusions.get(reason, 0) + 1
    def close():
        if len(current) >= 2:
            a = ((current[0][1] + 479) // 480) * 480
            b = (current[-1][1] // 480) * 480
            if b > a:
                candidates.append((a, b, list(current)))
        current.clear()
    previous_seq = None
    for seq, selected in ticks.items():
        if previous_seq is not None and seq != previous_seq + 1:
            exclude("missing_tick_sequence")
            close()
        previous_seq = seq
        if seq not in marker_frames:
            exclude("missing_marker")
            close()
            continue
        frame = marker_frames[seq]
        if current and frame - current[-1][1] > max_gap_s * 48000:
            exclude("marker_gap")
            close()
        reason = selected.get("_invalid")
        if reason is None and "/uwb/tag" not in selected:
            reason = "missing_tag"
        if reason is None and selected["/uwb/tag"][7] != 1.0:
            reason = "inactive_tag"
        if reason is None and "/uwb/motion" not in selected:
            reason = "missing_motion"
        if reason:
            exclude(reason)
            close()
            continue
        t, m = selected["/uwb/tag"], selected["/uwb/motion"]
        v = (t[1], t[2], m[1], m[2], m[3])
        if not all(math.isfinite(x) for x in v):
            exclude("nonfinite_control")
            close()
            continue
        current.append((seq, frame, v))
    close()
    if not candidates:
        raise ValueError("no fully covered active 480-sample segment")
    start, end, chosen = max(candidates, key=lambda x: (x[1] - x[0], -x[0]))
    frames = [x[1] for x in chosen]
    values = [x[2] for x in chosen]
    positions = np.arange(start, end, 480)
    indices = np.searchsorted(frames, positions, side="right") - 1
    controls = np.asarray(values, dtype=np.float32)[indices]
    with sf.SoundFile(audio_path) as f:
        f.seek(start)
        audio = f.read(end - start, dtype="float32")
    if len(audio) != end - start or not np.isfinite(audio).all() or np.max(np.abs(audio)) > 1:
        raise ValueError("invalid, clipped or incomplete input audio")
    dest.mkdir()
    raw = dest / "raw"
    raw.mkdir()
    sf.write(raw / "audio.wav", audio, 48000, subtype="PCM_16")
    channels = [dict(name=name, osc_address=f"/pilot/{name}", osc_arg_index=i,
                     unit=unit, semantics="state", initial_value=None)
                for i, (name, unit) in enumerate(zip(NAMES, UNITS))]
    with (raw / "controls.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", *NAMES])
        for i, row in enumerate(controls):
            writer.writerow([i / 100, *map(float, row)])
    manifest = dict(schema_version="paired_take_v1", take_id=dest.name,
                    profile="mono_48k_100hz_v1", audio={"path": "audio.wav"},
                    controls=dict(path="controls.csv", format="wide_periodic_csv",
                                  timestamp_unit="seconds", timestamp_origin="cropped_recording_start",
                                  timestamp_meaning="marker_frame_zoh_sampled_at_frame_start"),
                    channels=channels, clock=dict(mode="shared_clock", offset_s=0.0),
                    alignment=dict(partial_frame_policy="reject", require_full_coverage=True))
    (raw / "take.json").write_text(json.dumps(manifest, indent=2))
    # The checkout's package initializer imports absent model.py/data.py.
    # Run the unmodified CLI with a package shell, so its real paired_take module
    # is still imported normally without triggering unrelated broken imports.
    bootstrap = ("import runpy,sys,types; p=types.ModuleType('engine_ddsp'); "
                 "p.__path__=[sys.argv[1]]; sys.modules['engine_ddsp']=p; "
                 "sys.argv=sys.argv[2:]; runpy.run_path(sys.argv[0],run_name='__main__')")
    subprocess.run([sys.executable, "-c", bootstrap, str(PREPARE.parent / "engine_ddsp"),
                    str(PREPARE), "--manifest", str(raw / "take.json"),
                    "--out", str(dest / "aligned")], check=True)
    for name in ("alignment_manifest.json", "aligned_controls.npz"):
        (dest / "aligned" / name).rename(dest / name)
    (dest / "aligned").rmdir()
    aligned_path = dest / "alignment_manifest.json"
    aligned = json.loads(aligned_path.read_text())
    aligned["split"] = split
    aligned["audio"] = {"path": "raw/audio.wav"}
    aligned["pilot_derivation"] = {
        "source": str(source.resolve()), "source_sha256": {p.name: digest(p) for p in (audio_path, ticks_path, sync_path)},
        "source_sample_bounds": [start, end], "tag_id": tag, "max_marker_gap_s": max_gap_s,
        "source_audio_samples": info.frames,
        "excluded_audio_sample_ranges": [[0, start], [end, info.frames]],
        "selected_marker_sequences": [chosen[0][0], chosen[-1][0]],
        "selected_marker_frames": [frames[0], frames[-1]],
        "exclusion_counts": exclusions,
        "candidate_sample_bounds": [[a, b] for a, b, _ in candidates],
        "selection": "longest inward-aligned continuous valid segment; earliest on ties",
        "at_least_10_seconds": end - start >= 480000,
        "timing_limit": "marker is server block handling time after OSC submission, not exact control or audible onset",
        "control_method": "ZOH most recent complete marker at each cropped 100 Hz frame start",
    }
    aligned_path.write_text(json.dumps(aligned, indent=2))
    with np.load(dest / "aligned_controls.npz", allow_pickle=False) as data:
        if data["controls"].shape != controls.shape or not np.isfinite(data["controls"]).all() or not data["valid_mask"].all():
            raise ValueError("aligned output failed verification")


def convert_dataset(train, val, out, tag, max_gap_s=.2):
    sources = [Path(p).resolve(strict=True) for p in [*train, *val]]
    if not train or not val or len(set(sources)) != len(sources):
        raise ValueError("distinct nonempty whole-take train and val lists required")
    if not math.isfinite(max_gap_s) or max_gap_s <= 0:
        raise ValueError("max gap must be positive and finite")
    out = Path(out).absolute()
    if any(out == p or out.is_relative_to(p) or p.is_relative_to(out) for p in sources):
        raise ValueError("output must be separate from input takes")
    out.mkdir(parents=False, exist_ok=False)
    try:
        for i, source in enumerate(sources):
            convert_take(source, out / f"tag1_curve_{i:03d}", tag,
                         "train" if i < len(train) else "val", max_gap_s)
    except BaseException:
        shutil.rmtree(out)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", nargs="+", required=True, type=Path)
    parser.add_argument("--val", nargs="+", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--tag-id", required=True, type=int)
    parser.add_argument("--max-gap-s", type=float, default=.2)
    args = parser.parse_args()
    convert_dataset(args.train, args.val, args.out, args.tag_id, args.max_gap_s)


if __name__ == "__main__":
    main()
