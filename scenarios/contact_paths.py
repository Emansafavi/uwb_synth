"""Small deterministic contact probes for the 8 x 6 m room.

Expected gongs count confirmed departures in dance_contact.scd, independent of
legacy /uwb/strike. Split by path family, including its disturbed variants.
"""

import math
import random

from positions import ANCHORS, PERIOD_S, Controller, scenario_ranges, validate_scenario


def fixtures(room):
    """Yield JSON-compatible scenarios. Keyframes specify seconds and separation in metres."""

    def path(name, split, gongs, frames, angle=0, family=None, seed=0, **disturbance):
        tags = {}
        for tag, sign in zip(room.tags, (-1, 1), strict=True):
            tags[f"tag_{tag}"] = [
                dict(
                    t=t,
                    x=(room.width + sign * d * math.cos(angle)) / 2,
                    y=(room.depth + sign * d * math.sin(angle)) / 2,
                )
                for t, d in frames
            ]
        return dict(
            scenario_name=name,
            tags=tags,
            duration_seconds=frames[-1][0],
            timebase="seconds",
            family=family or name,
            seed=seed,
            split=split,
            expected_gongs=gongs,
            disturbance=disturbance,
        )

    yield path("no_contact", "train", 0, [(0, 5), (3, 3.2), (6, 5)], 0.6)
    yield path("approach_only", "validation", 0, [(0, 4), (4, 1), (6, 1)], 1.2)
    yield path("slow_contact", "train", 1, [(0, 4), (6, 0.45), (8, 0.45), (14, 4)])
    yield path("fast_contact", "test", 1, [(0, 4), (1.5, 0.4), (1.9, 0.4), (3.4, 4), (5, 4)], -0.5)
    yield path("close_hold", "train", 0, [(0, 3), (3, 0.5), (12, 0.5)], 1.5)
    yield path(
        "repeated_contact",
        "validation",
        2,
        [(0, 3), (2, 0.4), (3, 0.4), (5, 2), (7, 0.4), (8, 0.4), (11, 3)],
        0.8,
    )
    yield path("grazing", "test", 0, [(0, 2.6), (2, 0.61), (4, 2.6)], -0.9)

    # Lose the pair while armed and recover outside. No fresh entry, no gong.
    yield path(
        "unarmed_recovery",
        "test",
        0,
        [(0, 3), (2, 0.5), (3, 0.5), (4, 1.6), (6, 3)],
        missing_ticks=[[room.tags[1], 59, 82]],
    )

    # motion-135308.jsonl (2359 polls, median interval 50.87 ms). P90 absolute
    # distance_m step was 55.26 mm over 5392 consecutive valid tag fixes
    # per refreshed anchor (seq changed). Includes motion. For independent
    # Gaussian offsets, P90 absolute step = sqrt(2) * 1.645 * sigma.
    # Both 6 and 14 consecutive invalid pair polls occurred in this recording.
    frames = [(0, 4), (3, 0.42), (6, 0.42), (9, 4)]
    for name, windows in (
        ("clean_control", []),
        ("jitter", []),
        ("dropout_recovery", [(room.tags[1], 30, 36), (room.tags[1], 80, 94)]),
    ):
        yield path(
            name,
            "test",
            1,
            frames,
            0.3,
            family="recovery",
            seed=135308,
            sigma_mm=0 if name == "clean_control" else 24,
            missing_ticks=windows,
        )


def replay(room, scenario):
    """Run offline with relative clocks and capture the ordered OSC datagrams."""
    validate_scenario(room, scenario)
    controller = Controller(room)
    count = round(scenario["duration_seconds"] / PERIOD_S)
    for index in range(count):
        raw = scenario_ranges(room, scenario, index, count)
        now = index * PERIOD_S
        ns = round(now * 1e9)
        payload = {}
        controller.tick(raw, index, now, ns, ns, lambda packet: None, payload.update)
        yield payload


def walks(room):
    """20 s rehearsal scores. Each waypoint has a time and two floor positions.
    Cubic easing brings both walkers to rest at the marked turning points.
    """
    plans = {
        "diagonal": (
            "train",
            1,
            [
                (0, 1, 1, 7, 5),
                (5, 3.5, 2.8, 4.5, 3.2),
                (7, 3.76, 3, 4.24, 3),
                (10, 4.24, 3.7, 4.72, 3.7),
                (12, 4.24, 3.7, 4.72, 3.7),
                (16, 5.2, 1.4, 3.1, 4.9),
                (20, 6.8, 2.3, 1.3, 4.1),
            ],
        ),
        "parallel_pass": (
            "val",
            0,
            [
                (0, 1, 1.2, 1.2, 4.7),
                (5, 3.2, 2.3, 3.4, 3.5),
                (10, 6, 2.4, 6.2, 3.5),
                (14, 6.9, 1.1, 5.4, 4.5),
                (20, 3.3, 1.5, 2, 4.2),
            ],
        ),
        "return": (
            "test",
            2,
            [
                (0, 1.8, 3.6, 6.2, 2.4),
                (4, 3.8, 3.1, 4.2, 2.9),
                (6, 3.1, 3.6, 4.9, 2.4),
                (9, 2, 4.6, 5.4, 3.7),
                (13, 3.5, 4.2, 4, 4.2),
                (15, 3.3, 3.9, 3.8, 3.9),
                (20, 1, 2, 6.7, 1.6),
            ],
        ),
    }
    for i, (name, (split, gongs, plan)) in enumerate(plans.items()):
        tags = {}
        for tag, j in zip(room.tags, (1, 3), strict=True):
            rows = []
            for a, b in zip(plan, plan[1:]):
                count = (b[0] - a[0]) * 20
                for k in range(count):
                    u = k / count
                    w = u * u * (3 - 2 * u)
                    rows.append(
                        dict(
                            t=a[0] + k / 20,
                            x=a[j] + w * (b[j] - a[j]),
                            y=a[j + 1] + w * (b[j + 1] - a[j + 1]),
                        )
                    )
            rows.append(dict(t=20, x=plan[-1][j], y=plan[-1][j + 1]))
            tags[f"tag_{tag}"] = rows
        yield dict(
            scenario_name=name,
            family=name,
            split=split,
            expected_gongs=gongs,
            duration_seconds=20,
            timebase="seconds",
            tags=tags,
            waypoints=plan,
            intentional_still_s=[[a[0], b[0]] for a, b in zip(plan, plan[1:]) if a[1:] == b[1:]],
            seed=135308 + i,
            disturbance=dict(
                sigma_mm=24, missing_ticks=[[room.tags[1], 154, 160]] if name == "return" else []
            ),
        )


def departure_walk(room):
    """Repeat the return rehearsal with intermittent, asymmetric range error."""
    plan = next(p for p in walks(room) if p["scenario_name"] == "return")
    return add_bursts(room, plan)


def add_bursts(room, plan):
    rng = random.Random(plan["seed"])
    bursts = []
    # In the diagnostic the second tag had a much larger upper range-step
    # tail. Make its errors more pronounced, without changing either path.
    for tag, scale in zip(room.tags, (0.55, 1.0), strict=True):
        tick = rng.randint(8, 24)
        while tick < 390:
            length = rng.randint(4, 9)
            offset = round(scale * rng.choice([-1, 1]) * rng.uniform(55, 115))
            bursts.append([tag, rng.choice(ANCHORS), tick, length, offset])
            tick += length + rng.randint(6, 20)
    plan["disturbance"].update(sigma_mm=20, bursts_mm=bursts)
    return plan
