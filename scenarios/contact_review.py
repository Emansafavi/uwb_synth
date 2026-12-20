"""Write time-aligned, level-matched review audio and an offline listening page."""

import json
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000


def rms(a):
    return np.sqrt(np.mean(np.square(a), dtype=np.float64))


def publish(out, reference):
    stats = {}
    for version in ("J", "A", "B"):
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
        iso = np.r_[np.zeros(round(0.65 * SR)), key]
        stats[version] = dict(
            pitch_hz=pitch,
            approach_hz=a[[5 * SR, 6 * SR, 7 * SR], 18].tolist(),
            duck_99_sample=int(np.flatnonzero(a[event:, 14] < 0.99)[0]),
            duck_50_sample=int(np.flatnonzero(a[event:, 14] < 0.5)[0]),
            sub110_fraction={},
            clips={},
        )
        for i in [0, 3, 7, 16]:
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
            clip = signal[: (30 if solo else 24) * SR].copy()
            gain = 0.1 / rms(clip[: (10 if solo else 20) * SR])
            clip *= gain
            if not solo:
                clip[-SR:] *= (
                    np.cos(np.linspace(0, np.pi / 2, SR).reshape((-1,) + (1,) * (clip.ndim - 1)))
                    ** 2
                )
            if np.max(abs(clip)) >= 0.999:
                raise ValueError(f"{mode} insufficient headroom")
            sf.write(out / f"{version}-{mode}.wav", clip, SR, subtype="PCM_16")
            stats[version]["clips"][mode] = dict(gain=float(gain), peak=float(np.max(abs(clip))))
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
    source = (out / "J/scenario.json").read_text()
    template = Path(__file__).with_name("contact_review.html").read_text()
    (out / "index.html").write_text(template.replace("TRACE_DATA", source.replace("<", r"\u003c")))


def movement_page(folder, ticks, source, version, room, silent):
    frames = []
    for tick in ticks:
        row = dict(distance=tick["distance_m"])
        for tag, key in zip(room.tags, "ab", strict=True):
            pos = tick["tracking"][str(tag)]["position_m"]
            row[key + "x"], row[key + "y"] = pos or (None, None)
        frames.append(row)
    events = [t["sequence"] / 20 for t in ticks if t["gong"]]
    detail = (
        "Releases at " + ", ".join(f"{e:.2f} s" for e in events)
        if events
        else "No confirmed release"
    )
    data = dict(
        frames=frames,
        plan=source.get("waypoints", []),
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
