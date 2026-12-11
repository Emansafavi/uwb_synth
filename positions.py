"""Estimate two independent tag positions and send musical controls over OSC."""

import argparse
import json
import math
import socket
import struct
import time
from pathlib import Path
from urllib.request import urlopen


ANCHORS = ("anchor_a", "anchor_b", "anchor_c")
TAGS = (0, 1)
FAR, BELL, GONG = range(3)


def solve_2x2(a, b, c, d, e, f):
    determinant = a * d - b * c
    return (e * d - b * f) / determinant, (a * f - e * c) / determinant


class Room:
    def __init__(self, config):
        self.config = config
        self.width = float(config["width_m"])
        self.depth = float(config["depth_m"])
        tag_height = float(config["tag_height_m"])
        self.anchors = [
            (float(x), float(y), float(z) - tag_height)
            for x, y, z in (config["anchors"][name] for name in ANCHORS)
        ]
        if min(self.width, self.depth, float(config["zone_blend_m"])) <= 0:
            raise ValueError("Room dimensions and zone_blend_m must be positive.")
        if not 0 < config["gong_m"] < config["bell_m"]:
            raise ValueError("Use 0 < gong_m < bell_m.")
        x0, y0, _ = self.anchors[0]
        x1, y1, _ = self.anchors[1]
        x2, y2, _ = self.anchors[2]
        self.matrix = (2 * (x1 - x0), 2 * (y1 - y0), 2 * (x2 - x0), 2 * (y2 - y0))
        a, b, c, d = self.matrix
        if abs(a * d - b * c) < 1e-6:
            raise ValueError("Place the three anchors at non-collinear coordinates.")

    def estimate(self, state, tag):
        readings = [state["ranges"].get(f"{name}-{tag}") for name in ANCHORS]
        if any(reading is None or reading["stale"] for reading in readings):
            return None

        ages = [reading["age_s"] for reading in readings]
        if max(ages) > self.config["max_age_s"]:
            return None
        if max(ages) - min(ages) > self.config["max_skew_s"]:
            return None

        ranges = [item["distance_m"] for item in readings]
        if any(not math.isfinite(distance) or distance < 0 for distance in ranges):
            return None
        return self.locate(ranges)

    def locate(self, ranges):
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

        x, y = min(self.width, max(0.0, x)), min(self.depth, max(0.0, y))
        rms = math.sqrt(sum(
            (math.dist((x, y, 0.0), anchor) - target) ** 2
            for anchor, target in zip(self.anchors, ranges, strict=True)
        ) / len(self.anchors))
        if rms > self.config["max_residual_m"]:
            return None
        return x, y

    def weights(self, x, y):
        """Crossfade across the center lines with equal-power gains."""
        def transition(value, center):
            blend = self.config["zone_blend_m"]
            t = min(1.0, max(0.0, (value - center + blend) / (2 * blend)))
            return t * t * (3 - 2 * t)

        right = transition(x, self.width / 2)
        top = transition(y, self.depth / 2)
        return tuple(math.sqrt(weight) for weight in (
            (1 - right) * (1 - top), right * (1 - top),
            (1 - right) * top, right * top,
        ))


class Proximity:
    def __init__(self, config):
        self.config = config
        self.mode = FAR
        self.next_bell = 0.0

    def update(self, distance, now):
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
        if self.mode == GONG and previous != GONG:
            strike = GONG
            self.next_bell = now + self.config["bell_interval_s"]
        elif self.mode == BELL and previous != GONG:
            if previous == FAR or now >= self.next_bell:
                strike = BELL
                self.next_bell = now + self.config["bell_interval_s"]
        return self.mode, strike


def osc_message(address, *values):
    def osc_string(value):
        data = value.encode("ascii") + b"\0"
        return data.ljust((len(data) + 3) & ~3, b"\0")

    types = "".join("i" if isinstance(value, int) else "f" for value in values)
    return osc_string(address) + osc_string("," + types) + struct.pack(">" + types, *values)


def demo_positions(room, elapsed):
    angle = elapsed * 0.48
    mid_x = room.width * (0.50 + 0.27 * math.sin(angle))
    mid_y = room.depth * (0.50 + 0.28 * math.sin(angle * 0.71))
    wave = 0.5 + 0.5 * math.cos(angle * 0.78)
    separation = 0.25 + min(room.width, room.depth) * 0.42 * wave
    dx = math.cos(angle * 0.9) * separation / 2
    dy = math.sin(angle * 0.9) * separation / 2
    return [(mid_x - dx, mid_y - dy), (mid_x + dx, mid_y + dy)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--room", type=Path, default=Path(__file__).with_name("room.json"))
    parser.add_argument("--state-url", default="http://127.0.0.1:8780/api/state")
    parser.add_argument("--osc-port", type=int, default=57120)
    parser.add_argument("--demo", action="store_true", help="Generate two moving points.")
    args = parser.parse_args()
    room = Room(json.loads(args.room.read_text()))
    proximity = Proximity(room.config)
    destination = ("127.0.0.1", args.osc_port)
    started = time.monotonic()
    report_at = started
    had_connection = None
    print(f"Sending {'demo' if args.demo else 'tracked'} controls to {destination}", flush=True)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        while True:
            tick = time.monotonic()
            if args.demo:
                positions = demo_positions(room, tick - started)
            else:
                try:
                    with urlopen(args.state_url, timeout=0.25) as response:
                        state = json.load(response)
                    positions = [room.estimate(state, tag) for tag in TAGS]
                    if had_connection is not True:
                        print("Receiver state connected.", flush=True)
                    had_connection = True
                except (OSError, ValueError, KeyError, TypeError) as error:
                    if had_connection is not False:
                        print(f"Waiting for receiver state: {error}", flush=True)
                    had_connection = False
                    positions = [None, None]

            for tag, position in zip(TAGS, positions, strict=True):
                if position is None:
                    controls = (0.0,) * 7
                else:
                    x, y = position
                    controls = (x, y, *room.weights(x, y), 1.0)
                sender.sendto(osc_message("/uwb/tag", tag, *controls), destination)

            distance = math.dist(*positions) if all(pos is not None for pos in positions) else None
            mode, strike = proximity.update(distance, tick)
            sender.sendto(osc_message("/uwb/pair", mode, distance if distance is not None else -1.0), destination)
            if strike:
                sender.sendto(osc_message("/uwb/strike", strike), destination)

            if tick >= report_at:
                labels = [
                    f"tag {tag}: ({pos[0]:.2f}, {pos[1]:.2f}) m" if pos else f"tag {tag}: waiting for ranges"
                    for tag, pos in zip(TAGS, positions, strict=True)
                ]
                print(" | ".join(labels), flush=True)
                report_at = tick + 1
            time.sleep(max(0.0, tick + 0.05 - time.monotonic()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Position tracker error: {error}") from None
