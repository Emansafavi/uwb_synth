"""Clean, synthetic two-person scores for the 8 by 6 metre installation."""

import itertools
import math
import random

# Split, expected departures per take, then (second, ax, ay, bx, by).
# A 0.5 m mark indicates a meeting. The wider take can miss it entirely.
SCORES = {
    "join_and_peel": (
        "train",
        (1, 1, 0),
        [
            (0, 1, 1, 6.8, 4.7),
            (3, 1.8, 3.2, 4.9, 4.5),
            (6, 2.8, 3, 2.8, 3.5),
            (9, 4.6, 2, 4.6, 2.5),
            (12, 6.3, 2.4, 6.3, 2.9),
            (15, 7, 1, 5.3, 4.9),
            (20, 3, 1.8, 2, 4),
        ],
    ),
    "lane_exchange": (
        "train",
        (1, 1, 0),
        [
            (0, 1, 4.7, 6.5, 1),
            (4, 1.8, 2.5, 6.2, 3),
            (9, 6.4, 2.5, 1.4, 3),
            (12, 7, 4.6, 1.2, 1.2),
            (16, 4, 5, 3.6, 1.7),
            (20, 1.6, 4, 6.5, 2),
        ],
    ),
    "double_back": (
        "train",
        (2, 2, 0),
        [
            (0, 1, 2, 6, 4),
            (3, 3, 3.5, 3.5, 3.5),
            (4.5, 3.1, 4, 3.6, 4),
            (8, 1.5, 1, 6.4, 3.1),
            (11, 3, 1.5, 6, 1),
            (13, 4.6, 2, 5.1, 2),
            (15, 4, 2.7, 4.5, 2.7),
            (20, 1, 4.8, 7, 4),
        ],
    ),
    "corner_wait": (
        "train",
        (1, 1, 0),
        [
            (0, 1.4, 4, 7, 1),
            (4, 2, 4.6, 5, 3.3),
            (7, 1.7, 4.2, 2.2, 4.2),
            (10, 1.8, 4, 2.3, 4),
            (13, 2, 4.1, 2.5, 4.1),
            (16, 2.7, 1.3, 5.4, 4.8),
            (20, 6, 1, 6.3, 2.7),
        ],
    ),
    "open_orbit": (
        "train",
        (0, 0, 0),
        [
            (0, 1, 3, 7, 3),
            (4, 3, 5, 4.5, 1),
            (7, 5.9, 4.4, 2, 1.6),
            (11, 6.5, 1.6, 1.5, 4),
            (15, 3, 1, 4.2, 5),
            (18, 1.2, 2.6, 6.8, 3.6),
            (20, 2, 4.5, 6.1, 2),
        ],
    ),
    "late_catch": (
        "train",
        (0, 0, 0),
        [
            (0, 1, 1.3, 4, 2),
            (4, 4.5, 1, 7, 3),
            (7, 6.8, 2, 6, 4.8),
            (11, 5.6, 4, 2.8, 4.4),
            (15, 2, 3.6, 1.5, 2),
            (18, 3, 2.5, 3, 2),
            (20, 4.4, 3.1, 4.4, 2.6),
        ],
    ),
    "swerve": (
        "val",
        (1, 1, 0),
        [
            (0, 6.8, 1, 1, 4.7),
            (4, 3, 1.4, 2.3, 4),
            (7, 2.4, 2.5, 2.4, 3),
            (8.5, 3.1, 2.8, 3.1, 3.3),
            (12, 6.5, 1.2, 5, 5),
            (16, 6.8, 4.5, 1.6, 4.2),
            (20, 4, 4, 1.3, 1.1),
        ],
    ),
    "two_stops": (
        "val",
        (2, 2, 0),
        [
            (0, 1.2, 1, 2, 5),
            (3, 2, 2.3, 2, 2.8),
            (5, 2.5, 2, 2.5, 2.5),
            (9, 4, 1, 3.8, 4.8),
            (12, 6, 3.2, 6, 3.7),
            (14, 6.6, 3.1, 6.6, 3.6),
            (17, 4.3, 1.3, 5, 5),
            (20, 2, 2.5, 2.8, 4.7),
        ],
    ),
    "midway_turn": (
        "test",
        (1, 1, 0),
        [
            (0, 1, 1, 6, 1.6),
            (4, 2, 4.7, 7, 4.3),
            (8, 3.7, 3.7, 4.2, 3.7),
            (11, 4, 2, 4.5, 2),
            (14, 2, 1.5, 6.4, 1.4),
            (17, 1.3, 4.3, 6, 3.8),
            (20, 3.7, 5, 5.5, 2),
        ],
    ),
    "sidestep_return": (
        "test",
        (2, 2, 0),
        [
            (0, 1, 4, 7, 1.5),
            (4, 4, 3, 4.5, 3),
            (5.5, 4, 2.5, 4.5, 2.5),
            (9, 3, 1, 5.8, 4.8),
            (12, 2, 3.3, 3.7, 5),
            (14, 3, 4, 3.5, 4),
            (15, 3.3, 3.9, 3.8, 3.9),
            (20, 1, 1.4, 6.8, 2),
        ],
    ),
}


def _round_turns(points):
    """Two centred one-second moving averages smooth changes in velocity."""
    for _ in range(2):
        padded = [points[0]] * 10 + points + [points[-1]] * 10
        points = [
            tuple(sum(axis) / 21 for axis in zip(*padded[i : i + 21])) for i in range(len(points))
        ]
    return points


def _take(family, score, take, rng):
    marks = []
    for t, ax, ay, bx, by in score:
        tick = round(t * 20) + (rng.randint(-5, 5) if 0 < t < 20 else 0)
        gap = math.hypot(ax - bx, ay - by)
        if gap < 0.6:
            # Keep the direction of the meeting while varying personal space.
            scale = ((0.49, 0.55, 1.08)[take] / gap - 1) / 2
            dx, dy = scale * (ax - bx), scale * (ay - by)
            coords = ax + dx, ay + dy, bx - dx, by - dy
        else:
            coords = ax, ay, bx, by
        xy = []
        for i, v in enumerate(coords):
            if take == 1 and i % 2 == 0:
                v = 8 - v
            if take == 2 and i % 2:
                v = 6 - v
            spread = 0.025 if gap < 0.6 else 0.25
            xy.append(v + rng.uniform(-spread, spread))
        if family == "lane_exchange" and t in (4, 9):
            xy[3] = xy[1] + (0.50, 0.56, -0.84)[take]
        marks.append((tick, *xy))

    samples = []
    for a, b in itertools.pairwise(marks):
        n = b[0] - a[0]
        for k in range(n):
            samples.append(tuple(x + (y - x) * k / n for x, y in zip(a[1:], b[1:])))
    samples.append(marks[-1][1:])
    points = _round_turns(samples)
    # Independent slow shifts of weight and small, quicker torso movements.
    # Limit the excursion near a meeting to preserve shoulder clearance.
    phases = [(rng.uniform(0, 6.28), rng.uniform(0, 6.28)) for _ in range(4)]
    for k, point in enumerate(points):
        amplitude = min(0.085, math.dist(point[:2], point[2:]) * 0.042)
        points[k] = tuple(
            v + amplitude * math.sin(k * 0.086 + a) + 0.012 * math.sin(k * 0.32 + b)
            for v, (a, b) in zip(point, phases)
        )
    return points, [(m[0] / 20, *points[m[0]]) for m in marks]


def plans(room):
    if (room.width, room.depth) != (8, 6):
        raise ValueError("Study walks require the 8 by 6 metre room")
    for i, (family, (split, counts, score)) in enumerate(SCORES.items()):
        for take, expected in enumerate(counts):
            seed = 27180 + 3 * i + take
            points, marks = _take(family, score, take, random.Random(seed))
            tags = {
                f"tag_{tag}": [
                    {"t": k / 20, "x": p[j], "y": p[j + 1]} for k, p in enumerate(points)
                ]
                for tag, j in zip(room.tags, (0, 2), strict=True)
            }
            yield {
                "scenario_name": f"{family}_{take + 1}",
                "family": family,
                "split": split,
                "expected_gongs": expected,
                "seed": seed,
                "tags": tags,
                "timebase": "seconds",
                "duration_seconds": 20,
                "waypoints": marks,
                "intentional_still_s": [],
                "disturbance": {},
            }


def _walk(a, b, pause=2.0, speed=1.2):
    """Ease both people from the end of one take to the start of the next."""
    distance = max(math.dist(a[:2], b[:2]), math.dist(a[2:], b[2:]))
    # The easing peaks at 1.5 times the mean speed.
    count = math.ceil(max(pause, 1.5 * distance / speed) * 20)
    eased = [(k / count) ** 2 * (3 - 2 * k / count) for k in range(1, count)]
    return [tuple(x + (y - x) * u for x, y in zip(a, b)) for u in eased]


def session(room):
    """Join all takes into one scenario that can loop without a jump."""
    def clearance(points):
        return min(math.dist(p[:2], p[2:]) for p in points)

    waiting = [
        [(p["x"], p["y"], q["x"], q["y"]) for p, q in zip(*plan["tags"].values(), strict=True)]
        for plan in plans(room)
    ]
    first = waiting.pop(0)
    points = list(first)
    while waiting:
        # Take the next walk, in either role, that is reached without a chance meeting.
        options = []
        for i, take in enumerate(waiting):
            for roles in (take, [p[2:] + p[:2] for p in take]):
                gap = clearance(_walk(points[-1], roles[0]))
                if len(waiting) == 1:
                    gap = min(gap, clearance(_walk(roles[-1], first[0])))
                options.append((min(gap, 1.0), -i, roles))
        _, i, take = max(options, key=lambda option: option[:2])
        waiting.pop(-i)
        points += _walk(points[-1], take[0]) + take
    points += _walk(points[-1], first[0])
    return {
        "scenario_name": "study_walks_session",
        "timebase": "seconds",
        "duration_seconds": len(points) / 20,
        "tags": {
            f"tag_{tag}": [{"t": k / 20, "x": p[j], "y": p[j + 1]} for k, p in enumerate(points)]
            for tag, j in zip(room.tags, (0, 2), strict=True)
        },
    }


def disturbed_plans(room):
    """Use the approved range bursts and simulate unsynchronised anchor updates."""
    from positions import ANCHORS
    from scenarios.contact_paths import add_bursts

    for i, plan in enumerate(plans(room)):
        add_bursts(room, plan)
        plan["study"] = "D1"
        rng = random.Random(100000 + plan["seed"])
        clocks = {}
        for tag in room.tags:
            # Typical age was 52–55 ms in the December log. Each tag transmits
            # independently. Give its three ranges slightly different arrival times.
            times = [rng.randint(-90, -35)]
            while times[-1] < 20000:
                times.append(times[-1] + rng.randint(83, 112))
            for anchor in ANCHORS:
                phase = rng.randint(-16, 16)
                clocks[f"{anchor}-{tag}"] = [t + phase + rng.randint(-4, 4) for t in times]
        # Include recoveries during independent walking, without making every
        # trajectory lose a tag. Missing slices use half-open tick intervals.
        missing = []
        if i % 3 == (i // 3) % 3:
            # Spread loss across both halves of the score. Keep the
            # dropout stress independent of the nominal confirmation.
            begin = rng.randint(24, 362)
            length = (4, 6, 9, 14)[(i // 3) % 4]
            missing.append([room.tags[(i // 3) % 2], begin, begin + length])
        plan["disturbance"].update(observations_ms=clocks, missing_ticks=missing)
        yield plan
