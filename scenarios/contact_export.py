"""Portable paired_take_v1 state bundle plus sample-accurate contact events."""

import csv
import hashlib
import json
import math
import re
import tempfile
import wave
from pathlib import Path

import numpy as np

RATE, PERIOD, BLOCK, HOP = 48000, 2400, 32, 480
LATENCY = 480  # danceContactPair Limiter, twice the 5 ms lookahead
E4 = 440 * 2 ** (-5 / 12)
UNITS = dict(
    distance_m="m",
    smooth_m="m",
    valid="boolean",
    gate="boolean",
    pitch_hz="hz",
    close_hold="boolean",
    tension="normalized",
    armed="boolean",
    gong_decay="normalized",
)


def _number(x):
    return type(x) in (float, int) and math.isfinite(x)


def _states(path, end, expected):
    ticks = [json.loads(line) for line in (path / "ticks.jsonl").read_text().splitlines()]
    with (path / "stems.wav.sync.csv").open(newline="") as src:
        reader = csv.reader(src)
        if next(reader, None) != ["sequence", "sample_frame"]:
            raise ValueError("invalid marker header")
        markers = [(int(seq), int(frame)) for seq, frame in reader]
    if not ticks or len(ticks) != len(markers):
        raise ValueError("incomplete sync")
    first = markers[0][1]
    if first < 0 or end <= first or abs(end - first - len(ticks) * PERIOD) > BLOCK:
        raise ValueError("invalid sample range")
    states, samples, gongs = [], [], []
    close = False
    for i, (tick, (seq, frame)) in enumerate(zip(ticks, markers)):
        if (
            type(tick["sequence"]) is not int
            or tick["sequence"] != seq
            or seq != markers[0][0] + i
            or seq < 0
        ):
            raise ValueError(f"sequence mismatch at tick {i}")
        following = markers[i + 1][1] if i + 1 < len(markers) else end
        if abs(following - frame - PERIOD) > BLOCK or abs(frame - first - i * PERIOD) > BLOCK:
            raise ValueError(f"marker spacing or drift at {seq}")
        d, smooth, tension = tick["distance_m"], tick["smooth_m"], tick["tension"]
        valid, armed, gong = tick["valid"], tick["armed"], tick["gong"]
        if (
            not all(type(x) is bool for x in (valid, armed, gong))
            or not _number(tension)
            or not 0 <= tension <= 1
            or not _number(d)
            or (valid and (d < 0 or not _number(smooth) or smooth < 0))
            or (not valid and (d != -1 or smooth is not None or tension or armed or gong))
        ):
            raise ValueError(f"invalid state at {seq}")
        close = valid and (d <= 1.2 or (close and d < 1.5))
        samples.append(frame - first)
        if gong:
            gongs.append(frame - first)
        # Causal 5 s e-folding release state survives loss. Sample onsets stay separate.
        decay = math.exp(-(frame - first - gongs[-1]) / (5 * RATE)) if gongs else 0
        states.append([d, smooth if valid else -1, valid, valid, E4, close, tension, armed, decay])
    if len(gongs) != expected:
        raise ValueError(f"expected {expected} gong events, got {len(gongs)}")
    return first, np.array(samples), np.asarray(states, dtype=np.float32), gongs


def _audio(path, first, end):
    with wave.open(str(path / "stems.wav"), "rb") as wav:
        if wav.getparams()[:3] != (6, 3, RATE) or wav.getnframes() < end + LATENCY:
            raise ValueError("expected six-channel 48 kHz PCM24 with limiter postroll")
        total = wav.getnframes()
        peaks = np.zeros(6, dtype=np.int32)
        mono = np.empty(end - first, dtype="<i2")
        for start in range(0, total, RATE):
            count = min(RATE, total - start)
            raw = np.frombuffer(wav.readframes(count), np.uint8).reshape(count, 6, 3)
            # Sign-extend the high byte before shifting. Never reinterpret as int16.
            x = raw[:, :, 2].view(np.int8).astype(np.int32) << 16
            x |= raw[:, :, 1].astype(np.int32) << 8
            x |= raw[:, :, 0]
            if not np.array_equal(x[:, 4], x[:, 5]):
                raise ValueError("shared channels differ")
            if np.any((x == -(1 << 23)) | (x == (1 << 23) - 1)):
                raise ValueError("clipped stem")
            offset = start - first - LATENCY
            lo, hi = max(0, offset), min(len(mono), offset + count)
            if hi > lo:
                part = x[lo - offset : hi - offset]
                peaks = np.maximum(peaks, np.abs(part).max(axis=0))
                mono[lo:hi] = np.rint(part[:, 4] / 256).clip(-32768, 32767)
        if not peaks.all() or not mono.any():
            raise ValueError("silent stem")
        return total, mono, (peaks / 2**23).tolist()


def _sha(file):
    digest = hashlib.sha256()
    with file.open("rb") as src:
        for chunk in iter(lambda: src.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export(path: Path, end_frame: int, expected_gongs: int, split="review"):
    """Validate a rendered take. end_frame excludes postroll, in raw marker time."""
    path = path.resolve()
    target = path / "paired"
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    for filename in ("ticks.jsonl", "stems.wav", "stems.wav.sync.csv"):
        if path not in (path / filename).resolve().parents:
            raise ValueError(f"{filename} escapes take directory")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", path.name) or ".." in path.name:
        raise ValueError("invalid paired take ID")
    first, samples, states, gongs = _states(path, end_frame, expected_gongs)
    total, mono, peaks = _audio(path, first, end_frame)
    n, trailing = divmod(len(mono), HOP)
    grid = np.arange(n) * HOP
    values = states[np.searchsorted(samples, grid, side="right") - 1]
    onset = np.zeros(n, dtype=np.uint8)
    onset[np.searchsorted(grid, gongs)] = 1
    summary = dict(
        channel_peaks=peaks,
        raw_frames=total,
        ticks=len(samples),
        first_marker=first,
        end_frame=end_frame,
        limiter_latency=LATENCY,
        audio_start=first + LATENCY,
        audio_end=end_frame + LATENCY,
        gong_samples=gongs,
        gongs=len(gongs),
        n_frames=n,
        invalid_frames=int((values[:, 2] == 0).sum()),
    )
    spec = dict(
        format="wide_periodic_csv",
        timestamp_column="timestamp",
        timestamp_unit="seconds",
        timestamp_origin="recording_start",
        timestamp_meaning="scsynth_marker_relative_to_first",
        same_time_policy="reject",
        unrepresentable_event_policy="reject",
        max_gap_s=None,
    )
    channels = [
        dict(
            name=k,
            column=k,
            osc_address="/contact/" + k,
            osc_arg_index=0,
            unit=u,
            semantics="state",
            initial_value=None,
        )
        for k, u in UNITS.items()
    ]
    policy = "drop_trailing_partial"
    take = dict(
        schema_version="paired_take_v1",
        take_id=path.name,
        profile="mono_48k_100hz_v1",
        audio=dict(path="audio.wav"),
        controls=dict(path="controls.csv", **spec),
        channels=channels,
        clock=dict(mode="shared_clock", offset_s=0.0),
        alignment=dict(
            partial_frame_policy=policy, window_s=None, require_full_coverage=True, reject_gaps=True
        ),
    )
    with tempfile.TemporaryDirectory(dir=path) as staging:
        out = Path(staging)
        with wave.open(str(out / "audio.wav"), "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            wav.writeframes(mono.tobytes())
        with (out / "controls.csv").open("w", newline="") as src:
            writer = csv.writer(src)
            writer.writerow(["timestamp", *UNITS])
            for t, row in zip(samples, states):
                writer.writerow([t / RATE, *row])
        (out / "take.json").write_text(json.dumps(take, indent=2))
        bounds = [0, n * HOP]
        # All states are observed, including explicit tracking loss. The portable
        # validity mask describes CSV coverage. Use 'valid' for sensor validity.
        np.savez_compressed(
            out / "aligned_controls.npz",
            controls=values,
            valid_mask=np.ones_like(values, dtype=bool),
            frame_times_s=grid / RATE,
            channel_names=list(UNITS),
            audio_sample_bounds=np.array(bounds, np.int64),
        )
        np.savez_compressed(
            out / "events.npz", gong_samples=np.array(gongs, np.int64), gong_onset=onset
        )
        coverage = dict(
            valid_frames=n,
            total_frames=n,
            valid_fraction=1.0,
            initial_filled_frames=0,
            uncovered_leading_frames=0,
            gap_stale_frames=0,
            same_time_overwrites=0,
            event_count=len(samples),
        )
        manifest = dict(
            split="val" if split == "validation" else split,
            schema_version="paired_take_aligned_v1",
            source_schema_version=take["schema_version"],
            dataset_role="portable_paired_take_aligned_v1_not_sentire_trainer_ready",
            take_id=path.name,
            profile=take["profile"],
            sample_rate_hz=RATE,
            audio_sample_width_bytes=2,
            frame_rate_hz=100,
            block_size_samples=HOP,
            frame_sampling_convention="frame_start_zoh",
            n_frames=n,
            n_channels=len(UNITS),
            audio_sample_bounds=bounds,
            raw_audio_samples=len(mono),
            dropped_trailing_samples=trailing,
            partial_frame_policy=policy,
            channels=channels,
            controls_spec=spec,
            clock=dict(
                mode="shared_clock",
                slope=1.0,
                intercept_s=0.0,
                verification_residual_s=None,
                max_verification_residual_s=None,
                anchor_audio_min_s=None,
                anchor_audio_max_s=None,
            ),
            validity=dict(
                overall_valid_fraction=1.0, all_valid=True, per_channel={k: coverage for k in UNITS}
            ),
            source_provenance=dict(
                manifest_filename="take.json",
                manifest_sha256=_sha(out / "take.json"),
                audio_relpath="audio.wav",
                audio_sha256=_sha(out / "audio.wav"),
                controls_relpath="controls.csv",
                controls_sha256=_sha(out / "controls.csv"),
            ),
            contact=dict(
                **summary,
                source="shared channel 5 of 6, verified equal to channel 6",
                tracking="valid=gate=0 means both distances are -1. Pitch is the fixed E4 bell carrier.",
                events="events.npz gong_samples relative to audio.wav, gong_onset at next or equal frame start",
                events_sha256=_sha(out / "events.npz"),
                raw_sha256={
                    k: _sha(path / k) for k in ("ticks.jsonl", "stems.wav", "stems.wav.sync.csv")
                },
            ),
        )
        (out / "alignment_manifest.json").write_text(json.dumps(manifest, indent=2))
        out.rename(target)
    return summary
