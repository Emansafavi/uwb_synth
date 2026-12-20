"""Write time-aligned, level-matched review audio and an offline listening page."""

import json
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000


def rms(a):
    return np.sqrt(np.mean(np.square(a), dtype=np.float64))


def matched_clip(out, name, signal, duration, match_seconds, fade):
    clip = signal[: round(duration * SR)].copy()
    gain = 0.1 / rms(clip[: match_seconds * SR])
    clip *= gain
    if fade:
        clip[-SR:] *= (
            np.cos(np.linspace(0, np.pi / 2, SR).reshape((-1,) + (1,) * (clip.ndim - 1))) ** 2
        )
    peak = float(np.max(abs(clip)))
    if not np.isfinite(peak) or peak >= 0.999:
        raise ValueError(f"{name} insufficient headroom")
    sf.write(out / f"{name}.wav", clip, SR, subtype="PCM_16")
    return dict(gain=float(gain), peak=peak)


def publish(out, reference, versions="JAB"):
    stats = {}
    for version in versions:
        folder = out / version
        meta = json.loads((folder / "manifest.json").read_text())
        a, sr = sf.read(folder / "graph.wav", dtype="float32")
        start = meta["start_sample"]
        a = a[start:]
        assert sr == SR
        event = meta["gong_frames"][0] - start
        # The monitor's second limiter adds 20 ms, measured from its input.
        shared = a[:, 10]
        expected = ((a[:, 6:8] + a[:, 8:10]) * 0.72 * 0.67 + a[:, 10:12] * 0.55) * 0.75 * 0.65
        if not np.allclose(a[960:, :2], expected[:-960], atol=2e-6):
            raise ValueError("room routing changed")
        for slot in (0, 1):
            hp = (a[:, 6 + slot * 2 : 8 + slot * 2] * 0.72 + a[:, 10:12] * 0.55) * 0.65
            if not np.allclose(a[960:, 2 + slot * 2 : 4 + slot * 2], hp[:-960], atol=2e-6):
                raise ValueError("headphone routing changed")
        # E4 and steady depth in the middle of the exact-zero hold.
        contact = a[round(7.32 * SR) : round(7.78 * SR)]
        spec = np.abs(np.fft.rfft(contact[:, 16] * np.hanning(len(contact)), n=SR * 4))
        pitch = float(np.argmax(spec) / 4)
        if abs(pitch - 329.63) > 0.3 or contact[:, 19].max() > 0.001 or contact[:, 18].min() < 49:
            raise ValueError("contact tone changed")
        if not (a[5 * SR, 18] < a[6 * SR, 18] < a[7 * SR, 18] < 50):
            raise ValueError("pulse acceleration changed")
        key = a[event : event + int(29.35 * SR), 13]
        length = {"C": 13, "D": 10}.get(version, 30)
        iso = np.r_[np.zeros(round(0.65 * SR)), key][: length * SR]
        if np.any(key[round((length - 0.65) * SR) :]):
            raise ValueError("isolated tail is truncated")
        stats[version] = dict(
            pitch_hz=pitch,
            duration_s=length - 0.65,
            approach_hz=a[[5 * SR, 6 * SR, 7 * SR], 18].tolist(),
            duck_99_sample=int(np.flatnonzero(a[event:, 14] < 0.99)[0]),
            duck_50_sample=int(np.flatnonzero(a[event:, 14] < 0.5)[0]),
            sub110_fraction={},
            clips={},
        )
        for i in [0, 3, 7, 16]:
            if i >= length:
                continue
            p = abs(np.fft.rfft(key[i * SR : (i + 1) * SR] * np.hanning(SR))) ** 2
            stats[version]["sub110_fraction"][i] = float(sum(p[:110]) / sum(p))
        for mode, signal in [
            ("shared", shared[480:]),
            ("room", a[1440:, :2]),
            ("solo", iso),
            ("pre", a[:, 17]),
            ("phones", a[1440:, 2:4]),
        ]:
            solo = mode == "solo"
            stats[version]["clips"][mode] = matched_clip(
                out,
                f"{version}-{mode}",
                signal,
                length if solo else 24,
                (5 if versions == "BCD" else 10) if solo else 20,
                not solo,
            )
    source = json.loads((out / versions[0] / "scenario.json").read_text())
    if versions == "BCD":
        source["second"] = publish_return(out, versions, stats)
    else:
        ref, sr = sf.read(reference)
        assert sr == SR
        ref *= 0.1 / rms(ref[: 10 * SR])
        if abs(ref).max() >= 1:
            raise ValueError("reference would clip")
        sf.write(out / "I-solo.wav", ref, SR, subtype="PCM_16")
        stats["reference"] = dict(
            stereo_rms=rms(ref[: 10 * SR]), fold_rms=rms(ref[: 10 * SR].mean(axis=1))
        )
    (out / "levels.json").write_text(json.dumps(stats, indent=2))
    source = json.dumps(source)
    template = Path(__file__).with_name("contact_review.html").read_text()
    (out / "index.html").write_text(template.replace("TRACE_DATA", source.replace("<", r"\u003c")))


def publish_return(out, versions, stats):
    """Use one measured, filtered path for comparison, never the isolated G key."""
    baseline = None
    for version in versions:
        folder = out / "return" / version
        meta = json.loads((folder / "manifest.json").read_text())
        tick_log = (folder / "ticks.jsonl").read_text()
        if baseline is None:
            baseline = tick_log
        elif tick_log != baseline:
            raise ValueError("Return controls differ across sounds")
        audio, sr = sf.read(folder / "graph.wav", dtype="float32", start=meta["start_sample"])
        assert sr == SR
        stats[version]["return_gong_ticks"] = meta["gong_ticks"]
        for mode, signal in [("walk", audio[480:, 10]), ("walkroom", audio[1440:, :2])]:
            stats[version]["clips"][mode] = matched_clip(
                out, f"{version}-{mode}", signal, 24, 20, True
            )
    ticks = [json.loads(row) for row in baseline.splitlines()]
    return dict(
        frames=tracked_frames(ticks, meta["tag_ids"]),
        plan=meta["waypoints"],
        ids=meta["tag_ids"],
        events=[i / 20 for i in meta["gong_ticks"]],
    )


def tracked_frames(ticks, ids):
    frames = []
    for tick in ticks:
        row = dict(distance=tick["distance_m"])
        for tag, key in zip(ids, "ab", strict=True):
            pos = tick["tracking"][str(tag)]["position_m"]
            row[key + "x"], row[key + "y"] = pos or (None, None)
        frames.append(row)
    return frames


def movement_page(folder, ticks, source, version, room, silent, started=None):
    frames = tracked_frames(ticks, room.tags)
    events = [t["sequence"] / 20 for t in ticks if t["gong"]]
    detail = (
        "Releases at " + ", ".join(f"{e:.2f} s" for e in events)
        if events
        else "No confirmed release"
    )
    data = dict(
        frames=frames,
        plan=[[round(x,2) for x in mark] for mark in source.get("waypoints", [])],
        rendered=started,
        study=source.get("study"),
        ids=room.tags,
        version=version,
        events=events,
        duration=len(ticks) / 20,
        silent=silent,
        title=source["scenario_name"].replace("_", " ").capitalize(),
        phase=source["split"].upper() + "   /   TRACKED POSITIONS",
        note=detail + ". The lines show the filtered tag paths. A missing pair resets the trigger.",
    )
    template = Path(__file__).with_name("contact_review.html").read_text()
    (folder / "index.html").write_text(
        template.replace("TRACE_DATA", json.dumps(data).replace("<", r"\u003c"))
    )
