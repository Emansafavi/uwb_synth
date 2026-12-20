"""Portable movement evidence and offline listening index for a contact study."""

import csv
import hashlib
import html
import json
import math
from collections import Counter
from datetime import datetime, timezone

import numpy as np
import soundfile as sf

from positions import PERIOD_S


def table(path, rows):
    with path.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def summarize_take(folder, source, ticks, record, room):
    """Retain gaps explicitly. Neither speeds nor steps span a lost pair."""
    rows, steps, ages, errors = [], [], [], []
    previous = previous_raw = None
    ids = list(map(str, room.tags))
    for tick in ticks:
        i = tick["sequence"]
        d = tick["distance_m"] if tick["valid"] else None
        row = dict(
            take=folder.name,
            render_utc=record["started_utc"],
            sequence=i,
            t_s=i / 20,
            target_sample=tick["target_sample"],
            raw_sample=record["start_sample"] + tick["target_sample"],
            pair_valid=int(tick["valid"]),
            pair_m=d,
            median_m=tick["smooth_m"],
            separation_rate_m_s=None
            if previous is None or d is None
            else (d - previous) / PERIOD_S,
            legacy_tier=tick["proximity"]["mode"],
            tension=tick["tension"],
            armed=int(tick["armed"]),
            gong=int(tick["gong"]),
        )
        previous = d
        ages.extend(r["age_s"] for r in tick["raw_readings"].values())
        raw = []
        for j, tag in enumerate(ids):
            info = tick["tracking"][tag]
            pos = info["position_m"]
            fix = info["candidate_m"]
            plan = source["tags"][f"tag_{tag}"][i]
            xy = [plan["x"], plan["y"]]
            if fix is not None and info["reason"] in (
                "valid",
                "first_fix",
                "awaiting_anchor_refresh",
            ):
                raw.append(fix)
                errors.append(math.dist(fix, xy))
            row.update(
                {
                    f"tag{j}_{k}": v
                    for k, v in dict(
                        id=tag,
                        state=info["state"],
                        reason=info["reason"],
                        planned_x_m=xy[0],
                        planned_y_m=xy[1],
                        measured_x_m=fix and fix[0],
                        measured_y_m=fix and fix[1],
                        filtered_x_m=pos and pos[0],
                        filtered_y_m=pos and pos[1],
                        speed_m_s=info["speed_m_s"],
                        residual_m=info["residual_m"],
                    ).items()
                }
            )
        raw_d = math.dist(*raw) if len(raw) == 2 else None
        if raw_d is not None and previous_raw is not None:
            steps.append(abs(raw_d - previous_raw))
        previous_raw = raw_d
        rows.append(row)
    table(folder / "movement.csv", rows)
    tracks = [np.array([[v["x"], v["y"]] for v in group]) for group in source["tags"].values()]
    speeds = np.array([np.linalg.norm(np.diff(a, axis=0), axis=1) / PERIOD_S for a in tracks])
    if speeds.max() > 1.55 or np.linalg.norm(tracks[0] - tracks[1], axis=1).min() < 0.38:
        raise ValueError("Unrealistic planned walking speed or separation")
    distances = [row["pair_m"] for row in rows if row["pair_valid"]]
    audio, sr = sf.read(folder / "paired/audio.wav")
    if len(audio) != sr * record["control_s"]:
        raise ValueError("Target length")
    return dict(
        tag0_path_m=float(speeds[0].sum() * PERIOD_S),
        tag1_path_m=float(speeds[1].sum() * PERIOD_S),
        peak_planned_m_s=float(speeds.max()),
        min_planned_m=float(np.linalg.norm(tracks[0] - tracks[1], axis=1).min()),
        min_pair_m=min(distances),
        max_pair_m=max(distances),
        valid_ticks=len(distances),
        invalid_ticks=len(rows) - len(distances),
        close_s=sum(d <= 0.7 for d in distances) / 20,
        p95_raw_step_m=float(np.percentile(steps, 95)),
        max_raw_step_m=max(steps),
        p95_raw_position_error_m=float(np.percentile(errors, 95)),
        median_range_age_ms=float(np.median(ages) * 1000),
        target_peak_dbfs=float(20 * np.log10(abs(audio).max())),
        target_rms_dbfs=float(10 * np.log10(np.mean(audio**2))),
    )


def diagram(rows):
    paths = []
    for i, color in enumerate(("#73e2c3", "#ffc480")):
        coords = []
        start = True
        for r in rows:
            x, y = (r[f"tag{i}_filtered_{axis}_m"] for axis in "xy")
            if not x or not y:
                start = True
                continue
            coords.append(f"{'M' if start else 'L'}{float(x) * 40:.1f},{240 - float(y) * 40:.1f}")
            start = False
        paths.append(
            f'<path d="{" ".join(coords)}" stroke="{color}" stroke-width="2.3" fill="none"/>'
        )
    return (
        '<svg viewBox="0 0 320 240" aria-label="Filtered paths in metres">'
        + "".join(paths)
        + "</svg>"
    )


def publish_study(out, records, utc):
    """Keep summary tables and diagrams outside the upstream dataset root."""
    if (
        len(records) != 30
        or len({r["git_head"] for r in records}) != 1
        or any(r["git_dirty"] for r in records)
    ):
        raise ValueError("Study requires 30 takes on one clean revision")
    stats, cards, events = [], [], []
    for rec in records:
        name = rec["take"]
        folder = out / "raw" / name
        with (folder / "movement.csv").open() as f:
            rows = list(csv.DictReader(f))
        times = [s / 20 for s in rec["gong_ticks"]]
        for t, frame in zip(times, rec["validation"]["gong_samples"], strict=True):
            events.append(
                dict(
                    take=name,
                    render_utc=rec["started_utc"],
                    split=rec["split"],
                    t_s=t,
                    target_sample=frame,
                    raw_gong_sample=rec["start_sample"] + frame,
                    raw_shared_sample=rec["validation"]["audio_start"] + frame,
                )
            )
        stats.append(
            dict(
                take=name,
                scenario=rec["scenario_name"],
                split=rec["split"],
                family=rec["family"],
                started_utc=rec["started_utc"],
                finished_utc=rec["finished_utc"],
                seed=rec["seed"],
                gongs=len(times),
                gong_times_s=" ".join(map(str, times)),
                **rec["motion"],
            )
        )
        title = html.escape(rec["scenario_name"].replace("_", " ").capitalize())
        cue = " / ".join(f"{t:.2f} s" for t in times) or "No release"
        cards.append(f'''<a href="raw/{name}/index.html" data-split="{rec["split"]}" data-count="{len(times)}">
            <small>{name[-3:]} · {rec["split"].upper()}</small><b>{title}</b>
            {diagram(rows)}<span>{cue}</span></a>''')
    table(out / "movement_stats.csv", stats)
    table(out / "events.csv", events)
    summary = dict(
        rendered_utc=utc,
        started_utc=records[0]["started_utc"],
        synthetic=True,
        instrument="D",
        git_head=records[0]["git_head"],
        takes=len(records),
        splits=Counter(r["split"] for r in records),
        families=len({r["family"] for r in records}),
        target_seconds=sum(r["control_s"] for r in records),
        ticks=sum(r["ticks"] for r in records),
        gong_events=len(events),
        invalid_control_frames=sum(r["validation"]["invalid_frames"] for r in records),
        frames_100hz=sum(r["validation"]["n_frames"] for r in records),
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    template = (
        out / "raw" / records[0]["take"] / "source" / "scenarios" / "study_index.html"
    ).read_text()
    (out / "index.html").write_text(
        template.replace("<!--CARDS-->", "\n".join(cards))
        .replace("STAMP", utc[:19].replace("T", " ") + " UTC")
        .replace("RELEASES", str(len(events)))
    )


def seal(out):
    """Inventory all original file timestamps and hash every portable file."""
    entries = []
    sums = []
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name not in ("timestamps.csv", "SHA256SUMS"):
            name = p.relative_to(out).as_posix()
            stat = p.stat()
            entries.append(
                dict(
                    path=name,
                    size_bytes=stat.st_size,
                    modified_utc=datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                )
            )
            with p.open("rb") as f:
                sums.append(f"{hashlib.file_digest(f, 'sha256').hexdigest()}  {name}\n")
    table(out / "timestamps.csv", entries)
    sums.append(
        hashlib.sha256((out / "timestamps.csv").read_bytes()).hexdigest() + "  timestamps.csv\n"
    )
    (out / "SHA256SUMS").write_text("".join(sums))
