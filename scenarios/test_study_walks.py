"""Geometry, splits and nominal contact behaviour of the clean study paths."""

import json
import math
import unittest
from collections import Counter
from itertools import groupby, pairwise
from pathlib import Path

from positions import PERIOD_S, Room
from scenarios.contact_paths import replay
from scenarios.study_walks import plans, disturbed_plans, session


class StudyWalks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.room = Room(json.loads((Path(__file__).resolve().parents[1] / "room.json").read_text()))
        cls.paths = list(plans(cls.room))

    def test_collection(self):
        self.assertEqual(self.paths, list(plans(self.room)))
        for key in ("seed", "scenario_name", "tags"):
            self.assertEqual(len({json.dumps(p[key]) for p in self.paths}), 30)
        sizes = Counter((p["split"], p["family"]) for p in self.paths)
        self.assertEqual(len({f for _, f in sizes}), 10)
        self.assertEqual(set(sizes.values()), {3})
        self.assertEqual(Counter(s for s, _ in sizes), {"train": 6, "val": 2, "test": 2})
        for split in ("train", "val", "test"):
            self.assertEqual(
                {p["expected_gongs"] for p in self.paths if p["split"] == split},
                {0, 1, 2},
            )

    def test_session_has_no_jumps(self):
        scenario = session(self.room)
        self.assertGreater(scenario["duration_seconds"], 30 * 20)
        for rows in scenario["tags"].values():
            self.assertEqual(len(rows), round(scenario["duration_seconds"] / PERIOD_S))
            for p, q in zip(rows, rows[1:] + rows[:1]):  # the last pair is the loop
                self.assertLess(math.dist((p["x"], p["y"]), (q["x"], q["y"])), 1.5 * PERIOD_S)

    def test_motion(self):
        for p in self.paths:
            with self.subTest(path=p["scenario_name"]):
                tracks = []
                for rows in p["tags"].values():
                    self.assertEqual([r["t"] for r in rows], [i / 20 for i in range(401)])
                    xy = [(r["x"], r["y"]) for r in rows]
                    tracks.append(xy)
                    self.assertTrue(all(0.35 <= x <= 7.65 and 0.35 <= y <= 5.65 for x, y in xy))
                    v = [
                        ((c - a) / PERIOD_S, (d - b) / PERIOD_S) for (a, b), (c, d) in pairwise(xy)
                    ]
                    self.assertLess(max(math.hypot(*u) for u in v), 1.55)
                    self.assertLess(max(math.dist(a, b) / PERIOD_S for a, b in pairwise(v)), 2.5)
                self.assertGreaterEqual(min(map(math.dist, *tracks)), 0.38)
                for t, *coords in p["waypoints"]:
                    self.assertEqual(coords, [v for track in tracks for v in track[round(t * 20)]])

    def test_clean_departures(self):
        for p in self.paths:
            with self.subTest(path=p["scenario_name"]):
                ticks = [tick["proximity"] for tick in replay(self.room, p)]
                self.assertEqual(len(ticks), 400)
                # Independent run-length check of the SC tracker on clean fixes.
                armed = False
                count = 0
                for inside, run in groupby(
                    ticks, lambda r: r["distance_m"] <= 0.70 if r["valid"] else None
                ):
                    length = len(list(run))
                    if inside is None:
                        armed = False
                    elif inside and length >= 3:
                        armed = True
                    elif not inside and length >= 2 and armed:
                        count += 1
                        armed = False
                self.assertEqual(count, p["expected_gongs"])

    def test_async_snapshots_and_seeded_noise(self):
        for clean, plan in zip(self.paths, disturbed_plans(self.room), strict=True):
            self.assertEqual(clean["tags"], plan["tags"])
            ticks = list(replay(self.room, plan))
            repeated = 0
            for a, b in pairwise(ticks):
                for key, old in a["raw_readings"].items():
                    new = b["raw_readings"].get(key)
                    if new and new["seq"] == old["seq"]:
                        repeated += 1
                        self.assertEqual(new["raw_mm"], old["raw_mm"])
                        self.assertAlmostEqual(new["age_s"] - old["age_s"], PERIOD_S)
            self.assertGreater(repeated, 800)
            self.assertLess(repeated, 1500)
            self.assertEqual(len(ticks), 400)
            for tag, start, end in plan["disturbance"]["missing_ticks"]:
                self.assertTrue(all(not t["proximity"]["valid"] for t in ticks[start:end]))
                self.assertTrue(ticks[end + 5]["proximity"]["valid"])
