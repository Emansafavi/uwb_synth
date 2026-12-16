"""Trajectory-level tests for the synthetic expansion generator (no audio, no JACK)."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import generate_echo_expansion as gen  # noqa: E402

ROOM = json.loads((ROOT / "room.json").read_text())
W, D = ROOM["width_m"], ROOM["depth_m"]
BELL, GONG = ROOM["bell_m"], ROOM["gong_m"]
DT = gen.PERIOD


def speeds(path):
    return np.linalg.norm(np.diff(path, axis=0), axis=1) / DT


class PlanTests(unittest.TestCase):
    def test_default_plan_is_deterministic_and_records_seeds(self):
        a, b = gen.make_plan(12, 20261216), gen.make_plan(12, 20261216)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 12)
        self.assertEqual(len({t["seed"] for t in a}), 12)
        self.assertNotEqual(a, gen.make_plan(12, 7))

    def test_durations_and_families(self):
        plan = gen.make_plan(12, 1)
        self.assertTrue(all(60 <= t["duration_s"] <= 90 for t in plan))
        self.assertEqual({t["family"] for t in plan}, set(gen.FAMILIES))
        self.assertEqual(set(gen.FAMILIES), {"slow_drift", "fast_dart", "circling",
                                             "stop_and_go", "bell_approach", "two_tag_interaction"})

    def test_rejects_bad_arguments(self):
        for n in (0, -1):
            with self.assertRaises(ValueError):
                gen.make_plan(n, 1)


class TrajectoryTests(unittest.TestCase):
    def paths(self, seed=3, duration=75):
        return {f: gen.trajectory(f, seed, duration, W, D) for f in gen.FAMILIES}

    def test_shape_and_determinism(self):
        for f in gen.FAMILIES:
            a = gen.trajectory(f, 5, 60, W, D)
            b = gen.trajectory(f, 5, 60, W, D)
            self.assertEqual(a.shape, (round(60 / DT), 2, 2))
            np.testing.assert_array_equal(a, b)
            self.assertFalse(np.array_equal(a, gen.trajectory(f, 6, 60, W, D)))

    def test_bounds_and_finite_all_seeds(self):
        for seed in range(20):
            for f, p in self.paths(seed, 90).items():
                self.assertTrue(np.isfinite(p).all(), f)
                self.assertTrue((p[..., 0] >= 0).all() and (p[..., 0] <= W).all(), f)
                self.assertTrue((p[..., 1] >= 0).all() and (p[..., 1] <= D).all(), f)

    def test_speed_is_physical(self):
        for f, p in self.paths().items():
            for tag in range(2):
                self.assertLess(speeds(p[:, tag]).max(), 4.5, f)

    def test_family_character(self):
        p = self.paths()
        slow = np.median(speeds(p["slow_drift"][:, 0]))
        dart = np.percentile(speeds(p["fast_dart"][:, 0]), 95)
        self.assertGreater(dart, 3 * slow)
        stop = speeds(p["stop_and_go"][:, 0])
        self.assertGreater(np.mean(stop < 0.02), 0.25)  # long holds
        self.assertGreater(np.percentile(stop, 95), 0.4)  # and real moves

    def test_bell_approach_crosses_all_tiers(self):
        for seed in range(5):
            p = gen.trajectory("bell_approach", seed, 75, W, D)
            sep = np.linalg.norm(p[:, 0] - p[:, 1], axis=1)
            self.assertLess(sep.min(), GONG, seed)
            self.assertTrue(((sep > GONG) & (sep < BELL)).any(), seed)
            self.assertGreater(sep.max(), BELL + 1.0, seed)

    def test_interaction_tags_are_coupled(self):
        p = gen.trajectory("two_tag_interaction", 4, 75, W, D)
        sep = np.linalg.norm(p[:, 0] - p[:, 1], axis=1)
        self.assertLess(np.median(sep), 3.5)
        self.assertGreater(np.ptp(sep), 0.5)

    def test_default_set_covers_room(self):
        cells = set()
        for t in gen.make_plan(12, 20261216):
            p = gen.trajectory(t["family"], t["seed"], t["duration_s"], W, D)
            for xy in p.reshape(-1, 2):
                cells.add((min(int(xy[0]), int(W) - 1), min(int(xy[1]), int(D) - 1)))
        self.assertGreaterEqual(len(cells), 0.85 * int(W) * int(D))


class RangeTests(unittest.TestCase):
    def test_ranges_are_finite_for_every_anchor_tag(self):
        import positions
        room = positions.Room(ROOM)
        p = gen.trajectory("circling", 1, 60, W, D)
        r = gen.ranges(room, p, 10)
        self.assertEqual(len(r), 6)
        self.assertTrue(all(np.isfinite(v["distance_m"]) and v["distance_m"] > 0 for v in r.values()))


if __name__ == "__main__":
    unittest.main()
