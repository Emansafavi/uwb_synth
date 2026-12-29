"""Turn two participants' slant ranges into gated OSC controls at 20 Hz.

Validate time and fit per tag, smooth confirmed positions, and drive pair
events only while both fixes are usable. The demo supplies synthetic ranges
to the same pipeline. Each tick can record its evidence and exact wire bytes.
"""

import argparse
import json
import math
import random
import socket
import struct
import sys
import time
from bisect import bisect_right
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

from session_capture import Capture

ANCHORS = ("anchor_a", "anchor_b", "anchor_c")
TAGS = (0, 1)
FAR, BELL, GONG = range(3)
PERIOD_S = 0.05


def solve_2x2(a, b, c, d, e, f):
    """Solve two linear equations with a nonsingular coefficient matrix."""
    determinant = a * d - b * c
    return (e * d - b * f) / determinant, (a * f - e * c) / determinant


class Room:
    """Own room geometry, tracking tolerances and participant IDs."""

    def __init__(self, config):
        """Validate configuration and precompute the trilateration matrix."""
        self.config = config
        self.tags = tuple(config.get("tag_ids", TAGS))
        valid_ids = all(type(tag) is int and 0 <= tag <= 65535 for tag in self.tags)
        if not valid_ids or len(self.tags) != 2 or self.tags[0] == self.tags[1]:
            raise ValueError("tag_ids must contain two distinct unsigned 16-bit integers.")
        self.smoothing_s = float(config.get("smoothing_s", 0.12))
        self.hold_s = float(config.get("hold_s", 0.0))
        self.width = float(config["width_m"])
        self.depth = float(config["depth_m"])
        tag_height = float(config["tag_height_m"])
        self.anchors = [
            (float(x), float(y), float(z) - tag_height)
            for x, y, z in (config["anchors"][name] for name in ANCHORS)
        ]
        if not all(math.isfinite(v) and v > 0
                   for v in (self.width, self.depth, float(config["zone_blend_m"]))):
            raise ValueError("Room dimensions and zone_blend_m must be finite and positive.")
        if not all(math.isfinite(v) for anchor in self.anchors for v in anchor):
            raise ValueError("Anchor coordinates and tag height must be finite.")
        if not 0 < config["gong_m"] < config["bell_m"]:
            raise ValueError("Use 0 < gong_m < bell_m.")
        tolerances = [config[key] for key in ("max_age_s", "max_skew_s", "max_residual_m",
                                               "hysteresis_m", "bell_interval_s")]
        if any(not math.isfinite(v) or v < 0 for v in [*tolerances, self.smoothing_s, self.hold_s]):
            raise ValueError("Tracking tolerances must be finite and nonnegative.")
        x0, y0, _ = self.anchors[0]
        x1, y1, _ = self.anchors[1]
        x2, y2, _ = self.anchors[2]
        self.matrix = (2 * (x1 - x0), 2 * (y1 - y0), 2 * (x2 - x0), 2 * (y2 - y0))
        a, b, c, d = self.matrix
        if abs(a * d - b * c) < 1e-6:
            raise ValueError("Place the three anchors at non-collinear coordinates.")

    def measure(self, ranges, tag, fetch_s=0.0):
        """Diagnose one receiver snapshot, retaining the candidate and RMS on poor fits."""
        readings = [ranges.get(f"{name}-{tag}") for name in ANCHORS]
        result = dict(reason="missing_anchor", min_age_s=None, max_age_s=None,
                      skew_s=None, residual_m=None, candidate_m=None)
        if any(reading is None for reading in readings):
            return result
        if any(not isinstance(reading, dict) for reading in readings):
            result["reason"] = "invalid_reading"
            return result

        # Receiver ages are relative to its snapshot. Charge the full HTTP latency
        # to freshness as a conservative bound without synchronizing host clocks.
        ages = [r.get("age_s") for r in readings]
        if not all(type(v) in (float, int) and 0 <= v <= sys.float_info.max for v in ages):
            result["reason"] = "invalid_age"
            return result
        result.update(min_age_s=min(ages) + fetch_s, max_age_s=max(ages) + fetch_s,
                      skew_s=max(ages) - min(ages))
        if any(r.get("stale") is not False for r in readings) or result["max_age_s"] > self.config["max_age_s"]:
            result["reason"] = "stale"
        elif result["skew_s"] > self.config["max_skew_s"]:
            result["reason"] = "anchor_skew"
        else:
            # The receiver's uint32 millimeter field also bounds fit arithmetic.
            distances = [r.get("distance_m") for r in readings]
            if not all(type(v) in (float, int) and 0 <= v < 4_294_967.295 for v in distances):
                result["reason"] = "invalid_range"
                return result
            point, rms = self.fit(distances)
            result.update(candidate_m=point, residual_m=rms,
                          reason="valid" if rms <= self.config["max_residual_m"] else "poor_fit")
        return result

    def estimate(self, state, tag):
        """Return the usable instantaneous fix for callers that only need coordinates."""
        fix = self.measure(state["ranges"], tag)
        return fix["candidate_m"] if fix["reason"] == "valid" else None

    def locate(self, ranges):
        """Return a position for geometrically consistent slant ranges."""
        point, rms = self.fit(ranges)
        return point if rms <= self.config["max_residual_m"] else None

    def fit(self, ranges):
        """Fit horizontal position to slant ranges with known anchor heights."""
        constants = [
            x * x + y * y + dz * dz - distance * distance
            for (x, y, dz), distance in zip(self.anchors, ranges, strict=True)
        ]
        x, y = solve_2x2(
            *self.matrix, constants[1] - constants[0], constants[2] - constants[0]
        )

        # Refine the linear estimate in meters of range error.
        for _ in range(6):
            xx = yy = 0.01
            xy = gx = gy = 0.0
            for (ax, ay, dz), target in zip(self.anchors, ranges, strict=True):
                dx, dy = x - ax, y - ay
                prediction = max(math.sqrt(dx * dx + dy * dy + dz * dz), 1e-6)
                jx, jy = dx / prediction, dy / prediction
                error = target - prediction
                xx += jx * jx
                xy += jx * jy
                yy += jy * jy
                gx += jx * error
                gy += jy * error
            sx, sy = solve_2x2(xx, xy, xy, yy, gx, gy)
            step = max(1.0, math.hypot(sx, sy))
            x += sx / step
            y += sy / step

        # Evaluate the fit at the position we can actually send.
        x, y = min(self.width, max(0.0, x)), min(self.depth, max(0.0, y))
        rms = math.sqrt(sum(
            (math.dist((x, y, 0.0), anchor) - target) ** 2
            for anchor, target in zip(self.anchors, ranges, strict=True)
        ) / len(self.anchors))
        return (x, y), rms

    def weights(self, x, y):
        """Crossfade across the center lines with equal-power gains."""
        def transition(value, center):
            """Smoothly cross the blend interval around one room center line."""
            blend = self.config["zone_blend_m"]
            t = min(1.0, max(0.0, (value - center + blend) / (2 * blend)))
            return t * t * (3 - 2 * t)

        right = transition(x, self.width / 2)
        top = transition(y, self.depth / 2)
        return tuple(math.sqrt(weight) for weight in (
            (1 - right) * (1 - top), right * (1 - top),
            (1 - right) * top, right * top,
        ))


class TagTrack:
    """Keep acquisition evidence and smoothed motion for one participant."""

    def __init__(self):
        """Start with no measurements or audible position."""
        self.seed_sequences = None
        self.position = None
        self.last_tick = None
        self.ever_tracked = False
        self.last_valid_s = None

    def update(self, fix, sequences, now, room):
        """Hold a confirmed position briefly through bad frames, then close the gate."""
        previous_time = self.last_tick
        self.last_tick = now
        gap = previous_time is not None and now - previous_time > room.config["max_age_s"]
        reason = fix["reason"]
        speed = None
        held_s = None
        if gap:
            self.seed_sequences = None
            self.position = None
            self.last_valid_s = None
        if reason != "valid":
            if (not gap and reason in {"stale", "anchor_skew", "poor_fit",
                                "missing_anchor", "receiver_unavailable"}
                    and self.position is not None and self.last_valid_s is not None
                    and now - self.last_valid_s <= room.hold_s):
                held_s = now - self.last_valid_s
                return dict(fix, state="holding", reason=reason,
                            position_m=self.position, speed_m_s=0.0, held_s=held_s)
            self.seed_sequences = None
            self.position = None
            self.last_valid_s = None
            state = "lost" if self.ever_tracked else "acquiring"
        elif self.seed_sequences is None:
            # A first complete snapshot is provisional. Wait for every anchor
            # to refresh so repeated HTTP polls cannot confirm that snapshot.
            self.seed_sequences = sequences
            state = "acquiring"
            reason = "tick_gap" if gap else "first_fix"
        elif self.position is None and any(
            old is not None and old == new for old, new in zip(self.seed_sequences, sequences, strict=True)
        ):
            state = "acquiring"
            reason = "awaiting_anchor_refresh"
        else:
            # After a short hold, continue from the last audible position.
            # After a longer loss, start a new track at rest.
            point = fix["candidate_m"]
            speed = 0.0
            if self.position is not None:
                dt = now - previous_time
                alpha = -math.expm1(-dt / room.smoothing_s) if room.smoothing_s else 1.0
                point = tuple(a + alpha * (b - a) for a, b in zip(self.position, point, strict=True))
                speed = math.dist(self.position, point) / dt if dt > 0 else 0.0
            self.position = point
            self.last_valid_s = now
            state = "tracked"
            self.ever_tracked = True
        return dict(fix, state=state, reason=reason,
                    position_m=self.position, speed_m_s=speed, held_s=held_s)


class Proximity:
    """Classify pair separation with hysteresis and schedule shared strikes."""

    def __init__(self, config):
        """Initialize the pair without an observed baseline."""
        self.config = config
        self.mode = FAR
        self.next_bell = 0.0
        self.valid = False

    def update(self, distance, now):
        """Return the tier and strike, suppressing entry events across observation gaps."""
        previous = self.mode
        bell, gong = self.config["bell_m"], self.config["gong_m"]
        margin = self.config["hysteresis_m"]
        if distance is None:
            self.mode = FAR
        elif distance <= gong or (previous == GONG and distance <= gong + margin):
            self.mode = GONG
        elif distance <= bell or (previous != FAR and distance <= bell + margin):
            self.mode = BELL
        else:
            self.mode = FAR

        strike = FAR
        if not self.valid:
            # Establish the current tier silently before detecting crossings.
            self.next_bell = now + self.config["bell_interval_s"]
        elif self.mode == GONG and previous != GONG:
            strike = GONG
            self.next_bell = now + self.config["bell_interval_s"]
        elif self.mode == BELL and previous != GONG:
            if previous == FAR or now >= self.next_bell:
                strike = BELL
                self.next_bell = now + self.config["bell_interval_s"]
        self.valid = distance is not None
        return self.mode, strike


def osc_message(address, *values):
    """Encode an OSC 1.0 message with int32 and float32 arguments."""
    def osc_string(value):
        """Pad a NUL-terminated OSC string to a four-byte boundary."""
        data = value.encode("ascii") + b"\0"
        return data.ljust((len(data) + 3) & ~3, b"\0")

    types = "".join("i" if isinstance(value, int) else "f" for value in values)
    return osc_string(address) + osc_string("," + types) + struct.pack(">" + types, *values)


def demo_positions(room, elapsed):
    """Generate a deterministic approach and departure in room coordinates."""
    angle = elapsed * 0.48
    mid_x = room.width * (0.50 + 0.27 * math.sin(angle))
    mid_y = room.depth * (0.50 + 0.28 * math.sin(angle * 0.71))
    wave = 0.5 + 0.5 * math.cos(angle * 0.78)
    separation = 0.25 + min(room.width, room.depth) * 0.42 * wave
    dx = math.cos(angle * 0.9) * separation / 2
    dy = math.sin(angle * 0.9) * separation / 2
    return [(mid_x - dx, mid_y - dy), (mid_x + dx, mid_y + dy)]


def demo_ranges(room, index):
    """Simulate millimeter range reports on a fixed timeline through the live estimator."""
    ranges = {}
    points = demo_positions(room, index * PERIOD_S)
    for tag, (x, y) in zip(room.tags, points, strict=True):
        for name, anchor in zip(ANCHORS, room.anchors, strict=True):
            mm = round(1000 * math.dist((x, y, 0), anchor))
            ranges[f"{name}-{tag}"] = dict(anchor=name, tag=tag, seq=index % 256,
                                           raw_mm=mm, distance_m=mm / 1000, stale=False, age_s=0.0)
    return ranges


def validate_scenario(room, scenario):
    """Check trajectories once before replay. Legacy timestamps are ignored."""
    def finite(value):
        return type(value) in (float, int) and math.isfinite(value)

    duration = scenario.get("duration_seconds")
    if not finite(duration) or duration <= 0:
        raise ValueError("Scenario duration_seconds must be finite and positive")
    timebase = scenario.get("timebase", "ordered")
    if timebase not in ("ordered", "seconds"):
        raise ValueError("Scenario timebase must be ordered or seconds")
    for clock in scenario.get("disturbance", {}).get("observations_ms", {}).values():
        if (timebase != "seconds" or not clock or not all(finite(t) for t in clock)
                or clock[0] > 0 or any(a >= b for a,b in zip(clock,clock[1:]))):
            raise ValueError("Anchor clocks must increase from an initial observation at or before zero")
    for tag in room.tags:
        samples = scenario["tags"].get(f"tag_{tag}")
        if not isinstance(samples, list) or not samples:
            raise ValueError(f"Scenario tag_{tag} has no points")
        previous = -1
        for point in samples:
            if not isinstance(point, dict) or not all(finite(point.get(k)) for k in ("x", "y")):
                raise ValueError(f"Scenario tag_{tag} has an invalid point")
            if timebase == "seconds":
                t = point.get("t")
                if not finite(t) or not 0 <= t <= duration or t <= previous:
                    raise ValueError(f"Scenario tag_{tag} requires increasing t in [0, duration_seconds]")
                previous = t


def scenario_ranges(room, scenario, index, total_ticks):
    """Interpolate ordered samples or seconds, holding the endpoints outside sample times."""
    ranges = {}
    disturbance = scenario.get("disturbance", {})
    sigma = disturbance.get("sigma_mm", 0)
    if sigma:
        rng = random.Random((scenario["seed"] << 32) + index)
    for tag in room.tags:
        samples = scenario["tags"][f"tag_{tag}"]
        for channel, (name, anchor) in enumerate(zip(ANCHORS, room.anchors, strict=True)):
            key = f"{name}-{tag}"
            clock = disturbance.get("observations_ms", {}).get(key)
            measurement = index
            age = 0.0
            offset_ticks = index
            if clock:
                # The HTTP snapshot can repeat an asynchronous range. Reuse its
                # sequence, noise and position until that anchor actually refreshes.
                now_ms = round(index * PERIOD_S * 1000)
                measurement = bisect_right(clock, now_ms) - 1
                age = (now_ms - clock[measurement]) / 1000
                offset_ticks = max(0, clock[measurement] / (PERIOD_S * 1000))
                rng = random.Random((scenario["seed"] << 48) + (tag << 32)
                                    + (channel << 24) + measurement)
            if scenario.get("timebase") == "seconds":
                now = offset_ticks * PERIOD_S
                right = bisect_right(samples, now, key=lambda point: point["t"])
                lower, upper = max(0, right - 1), min(right, len(samples) - 1)
                start = samples[lower]["t"]
                fraction = (now - start) / (samples[upper]["t"] - start) if upper != lower else 0
            else:
                position = index * (len(samples) - 1) / max(total_ticks - 1, 1)
                lower = min(int(position), len(samples) - 1)
                upper = min(lower + 1, len(samples) - 1)
                fraction = position - lower
            x = samples[lower]["x"] * (1 - fraction) + samples[upper]["x"] * fraction
            y = samples[lower]["y"] * (1 - fraction) + samples[upper]["y"] * fraction
            mm = round(1000 * math.dist((x, y, 0), anchor))
            if sigma:
                mm = max(1, round(mm + rng.gauss(0, sigma)))
            # A brief change in one anchor range persists across several polls.
            for target, sensor, first, length, offset in disturbance.get("bursts_mm", []):
                if target == tag and name == sensor and first <= offset_ticks < first + length:
                    phase = (offset_ticks - first + 1) / (length + 1)
                    mm = max(1, mm + round(offset * math.sin(math.pi * phase)))
            if any(tag == target and first <= index < stop
                   for target, first, stop in disturbance.get("missing_ticks", [])):
                continue
            ranges[key] = dict(anchor=name, tag=tag, seq=measurement % 256,
                               raw_mm=mm, distance_m=mm / 1000, stale=False, age_s=age)
    return ranges


class Controller:
    """Translate a sequence of snapshots to individual gates and shared interactions."""

    def __init__(self, room):
        """Allocate one independent filter per configured ID and one pair state."""
        self.room = room
        self.tracks = {tag: TagTrack() for tag in room.tags}
        self.pair = Proximity(room.config)

    def tick(self, raw, index, now, monotonic_ns, unix_ns, send, record_tick,
             fetch_s=0.0, receiver_error=None):
        """Dispatch one snapshot and record the actual ordered datagrams via callbacks."""
        room = self.room
        tracking = {}
        packets = []
        for tag, track in self.tracks.items():
            fix = room.measure(raw, tag, fetch_s)
            if receiver_error is not None:
                fix["reason"] = "receiver_unavailable"
            sequences = ()
            if fix["reason"] == "valid":
                sequences = tuple(raw[f"{name}-{tag}"].get("seq") for name in ANCHORS)
            info = track.update(fix, sequences, now, room)
            tracking[str(tag)] = info

            # Always refresh the legacy gate. Motion describes only an audible fix.
            point = info["position_m"]
            if point is None:
                packets.append(osc_message("/uwb/tag", tag, *((0.0,) * 7)))
            else:
                x, y = point
                packets.append(osc_message("/uwb/tag", tag, x, y, *room.weights(x, y), 1.0))
                packets.append(osc_message("/uwb/motion", tag, x / room.width, y / room.depth,
                                           info["speed_m_s"]))

        # Two coherent triples can still refer to different instants. Require
        # the same skew bound across all six readings before comparing people.
        pair_reason = "tag_unavailable"
        distance = pair_skew = None
        if all(info["state"] == "tracked" for info in tracking.values()):
            pair_skew = (max(info["max_age_s"] for info in tracking.values())
                         - min(info["min_age_s"] for info in tracking.values()))
            if pair_skew <= room.config["max_skew_s"]:
                distance = math.dist(*(info["position_m"] for info in tracking.values()))
                pair_reason = "valid"
            else:
                pair_reason = "pair_skew"
        previous, was_valid = self.pair.mode, self.pair.valid
        mode, strike = self.pair.update(distance, now)
        packets.append(osc_message("/uwb/pair", mode, distance if distance is not None else -1.0))
        if strike:
            packets.append(osc_message("/uwb/strike", strike))
        sequence = index % (1 << 31)
        packets.append(osc_message("/uwb/sync", sequence))

        # Capture submitted bytes in wire order, retaining the prefix if UDP fails.
        payload = dict(sequence=sequence, monotonic_ns=monotonic_ns, unix_ns=unix_ns,
                       control_time_s=now, fetch_s=fetch_s, receiver_error=receiver_error,
                       raw_readings=raw, tracking=tracking, osc_hex=[],
                       proximity=dict(previous_mode=previous, previously_valid=was_valid,
                                      mode=mode, valid=self.pair.valid, reason=pair_reason,
                                      skew_s=pair_skew, distance_m=distance, strike=strike))
        try:
            for packet in packets:
                send(packet)
                payload["osc_hex"].append(packet.hex())
        except OSError as error:
            payload["send_error"] = str(error)
            raise
        finally:
            record_tick(payload)
        return tracking


def read_ranges(url):
    """Fetch one receiver snapshot, preserving malformed numeric tokens for diagnosis."""
    def json_float(token):
        """Keep overflowing JSON numbers as text so the capture remains valid JSON."""
        value = float(token)
        return value if math.isfinite(value) else token

    with urlopen(url, timeout=0.25) as response:
        ranges = json.load(response, parse_float=json_float, parse_constant=str)["ranges"]
    if not isinstance(ranges, dict):
        raise ValueError("Receiver ranges must be a mapping.")
    return ranges


def main():
    """Poll the HTTP receiver or step the demo, streaming OSC and optional capture."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--room", type=Path, default=Path(__file__).with_name("room.json"))
    parser.add_argument("--state-url", default="http://127.0.0.1:8780/api/state")
    parser.add_argument("--osc-port", type=int, default=57120)
    parser.add_argument("--demo", action="store_true", help="Generate two moving points.")
    parser.add_argument("--capture-dir", type=Path, help="Record tick evidence and OSC datagrams.")
    parser.add_argument("--scenario", type=Path, help="Replay ordered JSON tag trajectories.")
    parser.add_argument("--walks", action="store_true",
                        help="Loop the simulated walks of scenarios/study_walks.py without jumps.")
    parser.add_argument("--ticks", type=int, help="Stop after this many controller ticks.")
    args = parser.parse_args()
    room = Room(json.loads(args.room.read_text()))
    if sum(map(bool, (args.demo, args.scenario, args.walks))) > 1:
        parser.error("--demo, --scenario and --walks are mutually exclusive")
    if args.ticks is not None and args.ticks <= 0:
        parser.error("--ticks must be positive")
    scenario = None
    if args.scenario:
        scenario = json.loads(args.scenario.read_text())
        validate_scenario(room, scenario)
        if args.ticks is None:
            args.ticks = round(scenario["duration_seconds"] / PERIOD_S)
    elif args.walks:
        from scenarios.study_walks import session
        scenario = session(room)
        validate_scenario(room, scenario)
    controller = Controller(room)
    destination = ("127.0.0.1", args.osc_port)
    report_at = 0.0
    index = 0
    print(f"Sending {'demo' if args.demo else 'tracked'} controls to {destination}", flush=True)

    with (Capture(args.capture_dir, room.config, args.demo or scenario is not None) as capture,
          socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender):
        def send(packet):
            """Submit one datagram to the configured localhost OSC port."""
            sender.sendto(packet, destination)

        while True:
            started = time.monotonic()
            receiver_error = None
            if scenario is not None:
                total = round(scenario["duration_seconds"] / PERIOD_S) if args.walks else args.ticks
                ranges = scenario_ranges(room, scenario, index % total if args.walks else index, total)
            elif args.demo:
                ranges = demo_ranges(room, index)
            else:
                try:
                    ranges = read_ranges(args.state_url)
                except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
                    ranges, receiver_error = {}, str(error)

            # Host clocks identify the dispatch tick. Demo decisions use a fixed
            # simulation clock so scheduler jitter cannot alter musical events.
            monotonic_ns, unix_ns = time.monotonic_ns(), time.time_ns()
            tick = monotonic_ns / 1e9
            tracking = controller.tick(
                ranges, index, index * PERIOD_S if (args.demo or scenario is not None) else tick, monotonic_ns,
                unix_ns, send, capture.record_tick, 0.0 if (args.demo or scenario is not None) else tick - started,
                receiver_error,
            )
            if tick >= report_at:
                labels = []
                for tag, info in tracking.items():
                    point = info["position_m"]
                    detail = f"({point[0]:.2f}, {point[1]:.2f}) m" if point else info["reason"]
                    labels.append(f"tag {tag}: {info['state']} {detail}")
                print(" | ".join(labels), flush=True)
                report_at = tick + 1
            index += 1
            if args.ticks is not None and index >= args.ticks:
                break
            time.sleep(max(0.0, started + PERIOD_S - time.monotonic()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Position tracker error: {error}") from None
