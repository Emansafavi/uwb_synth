"""Offline UWB contact capture. Run as python -m scenarios.contact_capture --help."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
import math
import os
import shutil
import struct
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from positions import Room
from scenarios.contact_export import LATENCY, PERIOD, RATE, export
from scenarios.contact_paths import departure_walk, fixtures, replay, walks
from scenarios.contact_review import movement_page, publish
from scenarios.study_walks import disturbed_plans
from scenarios.study_report import summarize_take, publish_study

ROOT = Path(__file__).resolve().parents[1]
POST = 4
SOURCES = (
    "start",
    "dance.scd",
    "dance_contact.scd",
    "dance_voices.scd",
    "positions.py",
    "session_capture.py",
    "room.json",
    "scenarios/contact_score.scd",
    "scenarios/check_tracker.scd",
    "scenarios/contact_capture.py",
    "scenarios/contact_paths.py",
    "scenarios/contact_export.py",
    "sounds/original.scd",
    "sounds/bloom.scd",
    "sounds/bronze.scd",
    "sounds/chime.scd",
    "sounds/eclipse.scd",
    "scenarios/contact_review.py",
    "scenarios/contact_review.html",
    "scenarios/study_walks.py",
    "scenarios/study_report.py",
    "scenarios/study_index.html",
)


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance(path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    hashes = {}
    for name in SOURCES:
        dest = path / "source" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
        hashes[name] = sha(dest)
    return dict(
        git_head=git("rev-parse", "HEAD"),
        git_dirty=bool(git("status", "--porcelain")),
        sha256=hashes,
        scsynth=subprocess.check_output(["scsynth", "-v"], text=True).strip(),
        numpy=np.__version__,
        soundfile=sf.__version__,
    )


def audition(room, source):
    """G is already a post-tracking gesture. Do not filter its distance twice."""
    rows = source["samples"]
    for i, row in enumerate(rows[:-1]):
        if not math.isclose(row["t"], i / 20):
            raise ValueError("G timebase")
        voices = []
        for tag in "ab":
            x, y = row[tag + "x"], row[tag + "y"]
            prev = rows[max(0, i - 1)]
            speed = math.hypot(x - prev[tag + "x"], y - prev[tag + "y"]) * 20
            voices.append([*room.weights(x, y), 1, x / room.width, y / room.depth, min(speed, 2.5)])
        yield dict(sequence=i, control_time_s=i / 20, distance_m=row["distance"], voices=voices)


def decode(room, ticks):
    """Use the actual quantized /uwb controls. Ignore legacy /strike in contact mode."""
    for tick in ticks:
        voices = {}
        for raw in tick["osc_hex"]:
            data = bytes.fromhex(raw)
            addr = data.split(b"\0", 1)[0]
            if addr == b"/uwb/tag":
                tag, x, y, *levels = struct.unpack(">i7f", data[-32:])
                voices[tag] = levels
            elif addr == b"/uwb/motion":
                tag, x, y, speed = struct.unpack(">i3f", data[-16:])
                voices[tag].extend([x, y, min(2.5, max(0, speed))])
            elif addr == b"/uwb/pair":
                tick["distance_m"] = struct.unpack(">f", data[-4:])[0]
            elif addr == b"/uwb/sync":
                if struct.unpack(">i", data[-4:])[0] != tick["sequence"]:
                    raise ValueError("OSC sync mismatch")
        tick["voices"] = [voices[tag] for tag in room.tags]
        yield tick


def score(path, ticks, version, tail):
    controls = [[t["distance_m"], *t["voices"]] for t in ticks]
    write(path / "controls.scd", [controls, tail, version])
    env = dict(os.environ, DUET_DIR=str(path), QT_QPA_PLATFORM="offscreen")
    with (path / "controller.log").open("w") as log:
        subprocess.run(
            ["sclang", "-D", str(ROOT / "scenarios/contact_score.scd")],
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=45,
        )
    with (path / "states.csv").open() as f, (path / "ticks.jsonl").open("w") as out:
        for tick, state in zip(ticks, csv.reader(f), strict=True):
            i, valid, gong, tension, smooth, armed = state
            if int(i) != tick["sequence"] or bool(int(valid)) != (tick["distance_m"] >= 0):
                raise ValueError("SC state mismatch")
            tick.update(
                valid=bool(int(valid)),
                gong=bool(int(gong)),
                tension=float(tension),
                smooth_m=float(smooth) if int(valid) else None,
                armed=bool(int(armed)),
            )
            out.write(json.dumps(tick, allow_nan=False) + "\n")
    return [t["sequence"] for t in ticks if t["gong"]]


def render(path, tail, n):
    with (path / "scsynth.log").open("w") as log:
        subprocess.run(
            [
                "scsynth",
                "-w",
                "128",
                "-z",
                "32",
                "-o",
                "21",
                "-i",
                "0",
                "-N",
                str(path / "take.osc"),
                "_",
                str(path / "graph.wav"),
                str(RATE),
                "WAV",
                "float",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=120,
        )
    log = (path / "scsynth.log").read_text()
    if any(error in log.lower() for error in ("exception", "failure", "*** error")):
        raise RuntimeError(f"server error, inspect {path}/scsynth.log")
    audio, sr = sf.read(path / "graph.wav", dtype="float32")
    if sr != RATE or audio.shape[1] != 21 or not np.isfinite(audio).all():
        raise ValueError("invalid graph output")
    sync = audio[:, 12]
    # K2A interpolates from zero to the encoded ID over one block.
    # Its maximum is the first sample of the following block.
    marks = np.flatnonzero((sync > np.roll(sync, 1)) & (sync > np.roll(sync, -1))) - 32
    if len(marks) != n + 1 or not np.array_equal(sync[marks + 32], np.arange(1, n + 2)):
        raise ValueError(f"numbered marker coverage {len(marks)} for {n} ticks")
    if not np.all(np.diff(marks) == PERIOD) or abs(marks[0] - 960) > 32:
        raise ValueError("sample clock slip")
    with (path / "stems.wav.sync.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["sequence", "sample_frame"])
        writer.writerows(enumerate(marks[:-1]))
    end = int(marks[-1])
    raw = audio[: end + POST * RATE]
    if len(audio) < end + tail * RATE or np.max(np.abs(raw[:, :12])) >= 1:
        raise ValueError("short or clipped render")
    if np.max(abs(raw[:, 6:12]), axis=0).min() < 1e-5:
        raise ValueError("silent stem channel")
    if not np.array_equal(raw[:, 10], raw[:, 11]):
        raise ValueError("broken shared routing")
    sf.write(path / "stems.wav", raw[:, 6:12], RATE, subtype="PCM_24")
    fade = np.ones(len(raw), dtype=np.float32)
    fade[-RATE:] = np.cos(np.linspace(0, np.pi / 2, RATE)) ** 2
    sf.write(
        path / "preview.wav",
        audio[int(marks[0]) + 1440 : end + 1440 + POST * RATE, :2] * fade[int(marks[0]) :, None],
        RATE,
        subtype="PCM_24",
    )
    return audio, int(marks[0]), end


def diagnostics(audio, start, end, fires):
    key, duck, _, _, pre, _, _, onset = audio[:, 13:].T
    if not np.array_equal(np.flatnonzero(onset == 1) - 32, start + np.array(fires) * PERIOD):
        raise ValueError("gong marker and tracker disagree")
    # Compare aligned waveforms, not coincident peaks across a lookahead.
    residual = float(np.max(np.abs(audio[LATENCY:, 10] - pre[:-LATENCY])))
    event = start + fires[0] * PERIOD if fires else len(audio)
    if np.any(key[:event]) or not np.allclose(duck[start:event], 1):
        raise ValueError("premature key or duck")
    if fires and (
        not np.any(key[event : event + PERIOD]) or np.min(duck[event : event + PERIOD]) >= 0.99
    ):
        raise ValueError("missing strike or duck")
    if residual > 0.0001 and abs(pre).max() < 0.9:
        raise ValueError(f"limiter delay mismatch {residual}")
    return dict(
        pre_peak=float(np.max(abs(pre))),
        latency_aligned_max_error=residual,
        duck_min=float(duck[start:end].min()),
        room_peak=float(np.max(abs(audio[:, :2]))),
        phones_peak=float(np.max(abs(audio[:, 2:6]))),
    )


def take(out, room, source, version, review=False, checks_only=False, audition_only=False):
    path = out.resolve()
    path.mkdir(parents=True)
    started = utc()
    metadata = provenance(path)
    metadata.update(
        started_utc=started,
        scenario_name=source.get("scenario_name", "Gesture G"),
        clock="Offline simulation. UTC dates describe rendering. Control seconds are take-relative.",
    )
    write(path / "scenario.json", source)
    if not review and not math.isclose(
        source["duration_seconds"] * 20, round(source["duration_seconds"] * 20)
    ):
        raise ValueError("duration must span whole 20 Hz ticks")
    ticks = list(audition(room, source) if review else decode(room, replay(room, source)))
    tail = 30 if review else POST
    if source.get("study"):
        for tick in ticks:
            # Offline ticks have no packet send time on a wall clock.
            tick["unix_ns"] = None
            tick["render_session_utc"] = started
            tick["target_sample"] = tick["sequence"] * PERIOD
    fires = score(path, ticks, version, tail)
    if len(fires) != source.get("expected_gongs", 1) or (review and fires != [248]):
        raise ValueError(f"unexpected SC departures {fires}")
    if not review and not audition_only:
        movement_page(path, ticks, source, version, room, checks_only, started)
    audio, first, end = render(path, tail, len(ticks))
    metrics = diagnostics(audio, first, end, fires)
    if checks_only:
        return fires
    metadata.update(
        mode="contact",
        version=version,
        tag_ids=room.tags,
        split=source.get("split", "review"),
        family=source.get("family", "G"),
        seed=source.get("seed"),
        timebase=source.get("timebase", "seconds"),
        trace_sha256=sha(path / "scenario.json"),
        channels=["tag0.L", "tag0.R", "tag1.L", "tag1.R", "shared.L", "shared.R"],
        channel_ids="tag0 and tag1 denote slots in tag_ids",
        sample_rate=RATE,
        control_s=len(ticks) / 20,
        postroll_s=POST,
        intentional_still_s=source.get("intentional_still_s", []),
        fade_s=1,
        fade_scope="preview only",
        postroll="both gates invalid, no new events, existing gong rings",
        start_sample=first,
        control_end_exclusive=end,
        raw_end_exclusive=end + POST * RATE,
        ticks=len(ticks),
        gongs=len(fires),
        gong_ticks=fires,
        gong_frames=[first + i * PERIOD for i in fires],
        diagnostics=metrics,
    )
    if not review:
        metadata["disturbance"] = source.get("disturbance", {})
        metadata["waypoints"] = source.get("waypoints")
        if audition_only:
            metadata["split"] = "review"
        else:
            metadata["validation"] = export(
                path, end, source["expected_gongs"], split=source["split"]
            )
    if source.get("study"):
        metadata["motion"] = summarize_take(path, source, ticks, metadata, room)
    metadata["finished_utc"] = utc()
    write(path / "manifest.json", metadata)
    return metadata


def batch(out, room, plans, version, study=False):
    """Group whole trajectories before rendering. Keep the loader root homogeneous."""
    if not plans:
        raise ValueError("empty batch")
    grouped = {}
    for plan in plans:
        if (
            not {"timebase", "seed", "split", "family", "expected_gongs", "scenario_name"}
            <= plan.keys()
        ):
            raise ValueError("missing scenario metadata")
        split = plan["split"]
        if split not in ("train", "val", "test"):
            raise ValueError("split must be train, val or test")
        geometry = json.dumps(plan["tags"], sort_keys=True)
        for key in [("family", plan["family"]), ("geometry", geometry)]:
            if grouped.setdefault(key, split) != split:
                raise ValueError("trajectory crosses splits")
    out.mkdir(parents=True)
    if study:
        probes = out.with_name(out.name + "_instrumentation")
        probes.mkdir()
    records, links = [], []
    for i, plan in enumerate(plans, 1):
        name = f"contact{version}_curve_{i:03}"
        folder = out / "raw" / name
        record = take(folder, room, plan, version)
        if study:
            # Probe WAV includes a sequence counter above full scale. Keep it
            # outside the listening and training package on the render machine.
            (folder / "graph.wav").rename(probes / f"{name}.wav")
        shutil.copytree(folder / "paired", out / "ddsp" / name)
        records.append(dict(take=name, **record))
        write(out / "manifest.json", records)
        label = html.escape(plan["scenario_name"].replace("_", " ").capitalize())
        links.append(
            f'<p><a href="raw/{name}/index.html">{label}</a> · {plan["split"]} · {record["gongs"]} releases</p>'
        )
        print(record["finished_utc"], name, record["validation"], flush=True)
    if study:
        publish_study(out, records, utc())
        return
    (out / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Contact walks</title>'
        "<style>body{background:#101818;color:#f5efd9;font:20px/2 system-ui;margin:9vw}a{color:#8bdfc9}</style>"
        f"<h1>Contact walks · {version}</h1><p>Choose a path to hear its shared stem or room mix.</p>"
        + "".join(links)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=["contact"])
    parser.add_argument("--gong", choices=list("JABCD"), default="D")
    parser.add_argument("--out", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--departure-review", type=Path, help="G reference JSON for B/C/D plus noisy Return"
    )
    group.add_argument("--review", type=Path, help="G reference JSON, J/A/B comparison only")
    group.add_argument(
        "--rehearsal", action="store_true", help="three engineering takes, one per split"
    )
    group.add_argument(
        "--study", action="store_true", help="30 frozen D takes with simulated tag clocks"
    )
    group.add_argument("--batch", type=Path, help="directory of labelled JSON scenarios")
    group.add_argument(
        "--check", action="store_true", help="tracker and audio regression, no paired export"
    )
    group.add_argument("--fixture", help="single pilot, use after approval")
    group.add_argument("--scenario", type=Path, help="labelled JSON for one take")
    args = parser.parse_args()
    room = Room(json.loads((ROOT / "room.json").read_text()))
    if args.study:
        if args.gong != "D":
            parser.error("The frozen study uses instrument D")
        batch(args.out, room, list(disturbed_plans(room)), "D", study=True)
        return
    if args.review or args.departure_review:
        reference = args.review or args.departure_review
        source = json.loads(reference.read_text())
        versions = "BCD" if args.departure_review else "JAB"
        for version in versions:
            print(take(args.out / version, room, source, version, review=True)["diagnostics"])
        if args.departure_review:
            walk = departure_walk(room)
            for version in versions:
                result = take(
                    args.out / "return" / version, room, walk, version, audition_only=True
                )
                print(version, result["gong_ticks"])
        publish(args.out, reference.with_name("i-isolated-csharp-gong.wav"), versions)
        return
    if args.rehearsal or args.batch:
        plans = (
            walks(room)
            if args.rehearsal
            else (json.loads(f.read_text()) for f in sorted(args.batch.glob("*.json")))
        )
        batch(args.out, room, list(plans), args.gong)
        return
    paths = {p["scenario_name"]: p for p in fixtures(room)}
    if args.check:
        subprocess.run(
            ["sclang", "-D", str(ROOT / "scenarios/check_tracker.scd")],
            env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
            check=True,
            timeout=30,
        )
        report = {}
        for name, source in paths.items():
            report[name] = take(args.out / name, room, source, args.gong, checks_only=True)
            print(name, report[name])
        write(args.out / "event_ticks.json", report)
        return
    source = json.loads(args.scenario.read_text()) if args.scenario else paths[args.fixture]
    if not {"timebase", "seed", "split", "family", "expected_gongs"} <= source.keys():
        parser.error("declare timebase, seed, split, family, expected_gongs")
    print(take(args.out, room, source, args.gong)["validation"])


if __name__ == "__main__":
    main()
