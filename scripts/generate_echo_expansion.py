#!/usr/bin/env python3
"""Generate a synthetic expansion set of real-time dance.scd captures on a portless JACK graph.

Derived from the run_01 pilot generator, with more varied seeded trajectory families:
slow_drift, fast_dart, circling, stop_and_go, bell_approach, two_tag_interaction.

    python3 scripts/generate_echo_expansion.py /ABS/NEW/output_dir [--takes 12] [--seed 20261216]
    python3 scripts/generate_echo_expansion.py /ABS/NEW/output_dir --plan-only

Trajectory generation is pure numpy and deterministic in (family, seed, duration).
Audio capture is real time (total duration of all takes) and needs JACK2, JACK-linked
SuperCollider (scsynth/sclang), numpy and soundfile. It only starts a separately
named dummy JACK server with no device ports and aborts if any system/physical
port or any connection exists, so nothing can reach the user's audio hardware.
The output directory must not exist.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import positions  # noqa: E402

PERIOD = positions.PERIOD_S
SAMPLE_RATE = 48000
MARGIN = 0.15
FAMILIES = ("slow_drift", "fast_dart", "circling", "stop_and_go",
            "bell_approach", "two_tag_interaction")
MIN_DURATION, MAX_DURATION = 60, 90


# ---------------------------------------------------------------- trajectories

def make_plan(takes, base_seed):
    """Return one deterministic plan entry per take; families cycle, seeds are recorded."""
    if takes < 1:
        raise ValueError("takes must be >= 1")
    plan = []
    for i in range(takes):
        seed = base_seed + i
        duration = int(np.random.default_rng([seed, 99]).integers(MIN_DURATION, MAX_DURATION + 1))
        plan.append(dict(take=i + 1, family=FAMILIES[i % len(FAMILIES)], seed=seed, duration_s=duration))
    return plan


def fold(x, lo, hi):
    """Reflect values into [lo, hi] (continuous, unlike clipping)."""
    span = hi - lo
    y = np.mod(np.asarray(x) - lo, 2 * span)
    return lo + np.where(y > span, 2 * span - y, y)


def _smoothstep(u):
    u = np.clip(u, 0.0, 1.0)
    return u * u * u * (10 + u * (6 * u - 15))


def _sines(rng, t, lo_hz, hi_hz, count=3):
    out = np.zeros_like(t)
    amps = rng.uniform(0.4, 1.0, count)
    amps /= amps.sum()
    for a in amps:
        out += a * np.sin(2 * np.pi * rng.uniform(lo_hz, hi_hz) * t + rng.uniform(0, 2 * np.pi))
    return out


def _waypoints(rng, n, w, d, start, hold, move_speed, max_leg):
    """Hold/min-jerk-move sequence; zero velocity at every waypoint."""
    out = np.empty((n, 2))
    pos = np.asarray(start, float)
    i = 0
    while i < n:
        h = int(rng.uniform(*hold) / PERIOD)
        out[i:i + h] = pos
        i += h
        if i >= n:
            break
        for _ in range(20):
            tgt = np.array([rng.uniform(MARGIN + .2, w - MARGIN - .2), rng.uniform(MARGIN + .2, d - MARGIN - .2)])
            if np.linalg.norm(tgt - pos) > .5 and np.linalg.norm(tgt - pos) <= max_leg:
                break
        else:
            tgt = np.array([w / 2, d / 2])
        m = max(2, int(np.linalg.norm(tgt - pos) / rng.uniform(*move_speed) / PERIOD))
        u = _smoothstep(np.arange(1, m + 1) / m)[:, None]
        seg = pos + (tgt - pos) * u
        k = min(m, n - i)
        out[i:i + k] = seg[:k]
        i += k
        pos = tgt
    return out


def _slow_drift(rng, t, w, d):
    p = np.empty((len(t), 2))
    p[:, 0] = w / 2 + 0.45 * w * _sines(rng, t, .02, .08)
    p[:, 1] = d / 2 + 0.45 * d * _sines(rng, t, .02, .08)
    return p


def _circle(rng, t, w, d):
    r = rng.uniform(.8, 2.0)
    c = np.array([rng.uniform(r + .4, w - r - .4), rng.uniform(min(r + .4, d / 2), max(d - r - .4, d / 2))])
    omega = rng.choice([-1, 1]) * rng.uniform(.25, .9)
    wobble = 1 + .35 * np.sin(2 * np.pi * rng.uniform(.03, .1) * t + rng.uniform(0, 6.28))
    phase = rng.uniform(0, 2 * np.pi) + np.cumsum(omega * wobble) * PERIOD
    radius = r * (1 + .2 * np.sin(2 * np.pi * rng.uniform(.02, .06) * t))
    return c + np.stack([radius * np.cos(phase), radius * np.sin(phase)], axis=1)


def _bell_pair(rng, t, w, d, bell, gong):
    """Tag 2 hovers; tag 1 is placed at scheduled separations (far -> bell -> gong -> ...)."""
    n = len(t)
    anchor = np.array([w / 2, d / 2]) + np.stack(
        [.7 * _sines(rng, t, .02, .06) * (w / 8), .7 * _sines(rng, t, .02, .06) * (d / 6)], axis=1)
    far = lambda: rng.uniform(bell + 1.1, bell + 2.2)   # noqa: E731
    bellv = lambda: rng.uniform(gong + .3, bell - .2)   # noqa: E731
    gongv = lambda: rng.uniform(.3, gong - .15)         # noqa: E731
    targets = [far(), bellv(), gongv(), bellv(), far()]  # guaranteed full cycle first
    while len(targets) * 4 < n * PERIOD:
        targets += [far(), [bellv, gongv][rng.integers(2)](), far()]
    sep = np.empty(n)
    # Evenly pace the targets across the take; transitions are smoothstep, holds are flat.
    seg = n / len(targets)
    for k, tgt in enumerate(targets):
        a, b = int(k * seg), int((k + 1) * seg) if k + 1 < len(targets) else n
        prev = targets[k - 1] if k else tgt
        ramp = min(b - a, int(2.5 / PERIOD))
        sep[a:b] = tgt
        sep[a:a + ramp] = prev + (tgt - prev) * _smoothstep(np.arange(1, ramp + 1) / ramp)
    ang = math.atan2(d / 2 - anchor[0, 1], w / 2 - anchor[0, 0]) + rng.uniform(-.4, .4) \
        + .5 * np.sin(2 * np.pi * rng.uniform(.01, .03) * t + rng.uniform(0, 6.28))
    direction = np.stack([np.cos(ang), np.sin(ang)], axis=1)
    # Keep tag 1 inside the room without distorting the schedule more than necessary.
    with np.errstate(divide="ignore", invalid="ignore"):
        lim = np.full(n, np.inf)
        for axis, size in ((0, w), (1, d)):
            for edge in (MARGIN, size - MARGIN):
                s = (edge - anchor[:, axis]) / direction[:, axis]
                lim = np.where(s > 0, np.minimum(lim, s), lim)
    sep = np.minimum(sep, lim * .98)
    return np.stack([anchor + direction * sep[:, None], anchor], axis=1)


def _interaction(rng, t, w, d):
    n = len(t)
    leader = _slow_drift(rng, t, w, d) if rng.random() < .5 else \
        _waypoints(rng, n, w, d, (w / 2, d / 2), (.5, 3.0), (.5, 1.1), 3.5)
    lag = int(rng.uniform(1.0, 3.0) / PERIOD)
    delayed = np.concatenate([np.repeat(leader[:1], lag, axis=0), leader[:-lag]])
    center = np.array([w / 2, d / 2])
    modes = []  # per-sample candidate positions for tag 2
    off = rng.uniform(.6, 1.5) * np.array([math.cos(a := rng.uniform(0, 6.28)), math.sin(a)])
    modes.append(delayed + off)                                                   # shadowing
    phase = rng.uniform(0, 6.28) + np.cumsum(rng.choice([-1, 1]) * rng.uniform(.4, .9) * np.ones(n)) * PERIOD
    modes.append(leader + rng.uniform(1.0, 1.8) * np.stack([np.cos(phase), np.sin(phase)], axis=1))  # orbiting
    modes.append(center + .6 * (center - leader))                                  # mirrored, contracted
    seq, i = [], 0
    while i < n:
        k = int(rng.uniform(10, 20) / PERIOD)
        seq.append((i, min(n, i + k), int(rng.integers(3))))
        i += k
    weights = np.zeros((3, n))
    for a, b, m in seq:
        weights[m, a:b] = 1
    smoothing = np.ones(int(2.0 / PERIOD)) / int(2.0 / PERIOD)
    weights = np.stack([np.convolve(np.pad(x, (len(smoothing),) * 2, mode="edge"), smoothing, "same")[len(smoothing):-len(smoothing)]
                        for x in weights])
    weights /= np.maximum(weights.sum(axis=0), 1e-9)
    follower = sum(weights[m][:, None] * modes[m] for m in range(3))
    return np.stack([leader, follower], axis=1)


def trajectory(family, seed, duration_s, width_m, depth_m, bell_m=None, gong_m=None):
    """Return (ticks, 2 tags, xy) metres at PERIOD resolution, bounded inside the room."""
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family}")
    bell_m = 1.8 if bell_m is None else bell_m
    gong_m = .75 if gong_m is None else gong_m
    n = round(duration_s / PERIOD)
    t = np.arange(n) * PERIOD
    rngs = [np.random.default_rng([seed, k]) for k in (0, 1)]
    w, d = width_m, depth_m
    if family == "slow_drift":
        pair = [_slow_drift(r, t, w, d) for r in rngs]
        pair = np.stack(pair, axis=1)
    elif family == "fast_dart":
        pair = np.stack([_waypoints(r, n, w, d, (w * (.3 + .4 * k), d / 2), (.3, 1.2), (1.2, 2.2), 12)
                         for k, r in enumerate(rngs)], axis=1)
    elif family == "circling":
        pair = np.stack([_circle(r, t, w, d) for r in rngs], axis=1)
    elif family == "stop_and_go":
        pair = np.stack([_waypoints(r, n, w, d, (w * (.3 + .4 * k), d / 2), (2.0, 7.0), (.5, 1.0), 3.5)
                         for k, r in enumerate(rngs)], axis=1)
    elif family == "bell_approach":
        pair = _bell_pair(rngs[0], t, w, d, bell_m, gong_m)
    else:
        pair = _interaction(rngs[0], t, w, d)
    return np.stack([fold(pair[..., 0], MARGIN, w - MARGIN), fold(pair[..., 1], MARGIN, d - MARGIN)], axis=-1)


def ranges(room, path, i):
    """Anchor ranges (as the receiver would report them) for tick i of a take path."""
    out = {}
    for tag, (x, y) in zip(room.tags, path[i], strict=True):
        for name, anchor in zip(positions.ANCHORS, room.anchors, strict=True):
            mm = round(1000 * math.dist((x, y, 0), anchor))
            out[f"{name}-{tag}"] = dict(anchor=name, tag=tag, seq=i % 256, raw_mm=mm,
                                        distance_m=mm / 1000, stale=False, age_s=0.0)
    return out


# --------------------------------------------------------------------- capture

SC = r'''
(
var server;
server = Server(\pilot, NetAddr("127.0.0.1", "PILOT_SERVER_PORT".getenv.asInteger));
server.options.blockSize = 64;
Server.default = server;
~danceGUI = false;
~danceSplit = true;
~danceTagIDs = [0, 1];
~danceCapturePath = "PILOT_WAV".getenv;
"PILOT_PATCH".getenv.load;
Routine({
    while { File.exists("PILOT_STOP".getenv).not } { 0.05.wait };
    ~danceStopCapture.value;
    1.wait;
    server.sync;
    server.quit;
    0.5.wait;
    0.exit;
}).play(AppClock);
)
'''


class XrunError(RuntimeError):
    """A take saw JACK xruns and must be re-recorded."""


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def jack_isolation(env, name):
    """Return evidence that the named JACK graph has no device ports/connections, else raise."""
    ports = subprocess.check_output(["jack_lsp", "-p"], env=env, text=True)
    conns = subprocess.check_output(["jack_lsp", "-c"], env=env, text=True)
    lines = ports.splitlines()
    names = [x for x in lines if x and not x.startswith((" ", "\t"))]
    if any(x.startswith("system:") for x in names) or re.search(r"\bis-physical\b|\bphysical\b", ports):
        raise RuntimeError(f"physical/system JACK ports present on {name}: abort")
    if any(x.startswith((" ", "\t")) for x in conns.splitlines()):
        raise RuntimeError("unexpected JACK connections: abort")
    return dict(server=name, ports=names, connections=[], physical=False)


def run(destination, plan, base_seed, tmpdir, jack_period=1024, retries=6):
    libs = subprocess.check_output(["ldd", shutil.which("scsynth")], text=True)
    if "libjack.so" not in libs or "libportaudio" in libs or "librtaudio" in libs:
        raise RuntimeError("scsynth must use JACK exclusively")
    import soundfile as sf
    config = json.loads((ROOT / "room.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    me = Path(__file__)
    recipe = dict(
        kind="synthetic_echo_expansion", base_seed=base_seed, takes=plan, period_s=PERIOD,
        sample_rate=SAMPLE_RATE, jack_period=jack_period, sc_block=64, room=config,
        patch_sha256=sha(ROOT / "dance.scd"), generator_sha256=sha(me),
        positions_sha256=sha(ROOT / "positions.py"), session_capture_sha256=sha(ROOT / "session_capture.py"),
        mono_mix="(left + right) / 2, no normalization", source="synthetic ranges; not human data",
        stem_names=["tag_1_mono.wav", "tag_2_mono.wav", "shared_mono.wav"])
    (destination / "recipe.json").write_text(json.dumps(recipe, indent=2) + "\n")
    summary, attempts = [], []
    with tempfile.TemporaryDirectory(prefix="echo_exp_", dir=tmpdir) as tmp:
        name = "pilot_" + uuid.uuid4().hex[:12]
        env = dict(os.environ, JACK_DEFAULT_SERVER=name, JACK_NO_START_SERVER="1",
                   SC_JACK_DEFAULT_INPUTS="", SC_JACK_DEFAULT_OUTPUTS="", QT_QPA_PLATFORM="offscreen",
                   XDG_RUNTIME_DIR=tmp, XDG_CONFIG_HOME=tmp, XDG_DATA_HOME=tmp, XDG_CACHE_HOME=tmp)
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        with (destination / "jack.log").open("w") as log:
            jack = subprocess.Popen(["jackd", "--no-realtime", "--name", name, "-d", "dummy",
                                     "-C", "0", "-P", "0", "-r", str(SAMPLE_RATE), "-p", str(jack_period)],
                                    env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    r = subprocess.run(["jack_lsp"], env=env, capture_output=True)
                    if r.returncode == 0:
                        break
                    if jack.poll() is not None:
                        raise RuntimeError("JACK exited")
                    time.sleep(.1)
                if r.returncode or r.stdout.strip():
                    raise RuntimeError("JACK is not a portless graph")
                evidence = jack_isolation(env, name)
                (destination / "isolation.json").write_text(json.dumps(evidence, indent=2) + "\n")
                for entry in plan:
                    for attempt in range(1, retries + 1):
                        try:
                            stats = record_take(destination, entry, config, env, tmp, sf, name)
                            break
                        except XrunError as exc:  # discard the whole take and re-record it
                            attempts.append(dict(take=entry["take"], attempt=attempt, error=str(exc)))
                            print(f"take {entry['take']} attempt {attempt} discarded: {exc}", flush=True)
                            shutil.rmtree(destination / f"take_{entry['take']:02d}")
                    else:
                        raise RuntimeError(f"take {entry['take']}: {retries} attempts all had xruns")
                    stats["attempts"] = sum(a["take"] == entry["take"] for a in attempts) + 1
                    summary.append(stats)
                    (destination / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
                    (destination / "attempts.json").write_text(json.dumps(attempts, indent=2) + "\n")
            finally:
                jack.terminate()
                jack.wait(timeout=8)
    return summary


def record_take(destination, entry, config, env, tmp, sf, jack_name):
    n = entry["take"]
    path = destination / f"take_{n:02d}"
    path.mkdir()
    wav, stop = path / "stems.wav", path / "stop.signal"
    marker = Path(str(wav) + ".sync.csv")
    lang, server = free_port(), free_port()
    while server == lang:
        server = free_port()
    env.update(PILOT_SERVER_PORT=str(server), PILOT_WAV=str(wav),
               PILOT_PATCH=str(ROOT / "dance.scd"), PILOT_STOP=str(stop))
    scfile = Path(tmp) / "pilot.scd"
    scfile.write_text(SC)
    path_xy = trajectory(entry["family"], entry["seed"], entry["duration_s"],
                         config["width_m"], config["depth_m"], config["bell_m"], config["gong_m"])
    np.save(path / "trajectory_xy.npy", path_xy.astype("float32"))
    from session_capture import Capture
    jack_log_before = (destination / "jack.log").read_text()
    late_max = 0.0
    wall_s = 0.0
    with (path / "sc.log").open("w") as sclog:
        sc = subprocess.Popen(["sclang", "-D", "-u", str(lang), str(scfile)], env=env,
                              stdout=sclog, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 40
            while not marker.exists() or "start," not in marker.read_text():
                if sc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("SC startup failed")
                time.sleep(.05)
            evidence = jack_isolation(env, jack_name)  # re-verified with SC attached
            (path / "isolation.json").write_text(json.dumps(evidence, indent=2) + "\n")
            room = positions.Room(config)
            controller = positions.Controller(room)
            with Capture(path, config, True) as capture, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                start = time.monotonic()
                for i in range(len(path_xy)):
                    delay = start + i * PERIOD - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
                    else:
                        late_max = max(late_max, -delay)
                    if i % 200 == 199 and re.search(r"xrun", (destination / "jack.log").read_text()[len(jack_log_before):], re.I):
                        raise XrunError(f"JACK xrun during take {n} (fail fast); try a larger --jack-period or a quieter machine")
                    controller.tick(ranges(room, path_xy, i), i, i * PERIOD, time.monotonic_ns(), time.time_ns(),
                                    lambda packet: sender.sendto(packet, ("127.0.0.1", lang)), capture.record_tick)
            wall_s = time.monotonic() - start
            time.sleep(.2)
            stop.touch()
            if sc.wait(timeout=15) != 0:
                raise RuntimeError("SC failed")
        finally:
            if sc.poll() is None:
                stop.touch()
                try:
                    sc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    sc.terminate()
                    sc.wait(timeout=5)
    text = (path / "sc.log").read_text()
    if "ERROR:" in text or "FAILURE IN SERVER" in text or f"Finalized {wav}" not in text:
        raise RuntimeError(f"Check SC log: {path}")
    new_jack = (destination / "jack.log").read_text()[len(jack_log_before):]
    audio, sr = sf.read(wav, dtype="float32", always_2d=True)
    if sr != SAMPLE_RATE or audio.shape[1] != 6 or not np.isfinite(audio).all():
        raise RuntimeError("Invalid source audio")
    for i, label in enumerate(("tag_1", "tag_2", "shared")):
        sf.write(path / f"{label}_mono.wav", (audio[:, 2 * i] + audio[:, 2 * i + 1]) * .5, sr, subtype="FLOAT")
    with marker.open() as f:
        rows = list(csv.DictReader(f))
    ticks = [json.loads(x) for x in (path / "ticks.jsonl").read_text().splitlines()]
    seqs = [int(x["sequence"]) for x in rows if x["event"] != "start"]
    if seqs != [x["sequence"] for x in ticks] or len(ticks) != len(path_xy):
        raise RuntimeError(f"Sync mismatch {path}: {len(seqs)} markers / {len(ticks)} ticks / {len(path_xy)} planned")
    frames = [int(x["frame"]) for x in rows]
    if any(f < 0 or f >= len(audio) or f % 64 for f in frames) or any(b <= a for a, b in zip(frames, frames[1:])):
        raise RuntimeError("Invalid marker frames")
    duration = len(audio) / sr
    # The dummy JACK clock may drift a little against wall time under CPU load; markers
    # (not wall time) are the sync truth, so accept 5% and record the measured ratio.
    if not .95 * entry["duration_s"] <= duration <= entry["duration_s"] + 8:
        raise RuntimeError(f"Unexpected duration {duration:.2f}s for planned {entry['duration_s']}s")
    median_gap = (frames[-1] - frames[1]) / (len(frames) - 2) / sr  # mean: markers quantise to JACK periods
    if abs(median_gap - PERIOD) > .0025:
        raise RuntimeError(f"Marker spacing {median_gap:.4f}s != {PERIOD}s")
    xruns = len(re.findall(r"xrun|delay", new_jack, re.I))
    sc_late = len(re.findall(r"\blate\b", text, re.I))
    if xruns:
        raise XrunError(f"JACK xruns in take {n}")
    stats = dict(take=n, family=entry["family"], seed=entry["seed"], planned_s=entry["duration_s"],
                 duration_s=duration, tick_wall_s=wall_s, audio_over_wall=duration / wall_s, frames=len(audio), ticks=len(ticks), markers=len(rows) - 1,
                 start_markers=1, marker_mean_gap_s=median_gap, tick_max_lateness_s=late_max,
                 jack_xruns=xruns, sc_late_messages=sc_late,
                 mono_rms=[float(np.sqrt(np.mean(((audio[:, 2 * i] + audio[:, 2 * i + 1]) * .5) ** 2))) for i in range(3)],
                 max_abs=float(np.max(np.abs(audio))), finite=True)
    (path / "verification.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats), flush=True)
    return stats


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("output", type=Path, help="NEW output directory (must not exist)")
    p.add_argument("--takes", type=int, default=12)
    p.add_argument("--seed", type=int, default=20261216)
    p.add_argument("--plan-only", action="store_true", help="print the plan and exit; no audio")
    p.add_argument("--jack-period", type=int, default=1024,
                   help="dummy JACK frames per period (run_01 used 256; larger tolerates CPU load without xruns)")
    p.add_argument("--retries", type=int, default=6, help="attempts per take if JACK xruns occur (default 6)")
    p.add_argument("--tmpdir", default=None, help="temp dir for the JACK/XDG sandbox")
    a = p.parse_args(argv)
    plan = make_plan(a.takes, a.seed)
    if a.plan_only:
        print(json.dumps(plan, indent=2))
        return
    summary = run(a.output.resolve(), plan, a.seed, a.tmpdir, a.jack_period, a.retries)
    print(f"done: {len(summary)} takes in {a.output}")


if __name__ == "__main__":
    main()
