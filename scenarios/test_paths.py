"""Run from the repository root with python3 -m unittest scenarios.test_paths."""

import json
import math
import unittest
from pathlib import Path

from positions import PERIOD_S, Room, scenario_ranges, validate_scenario
from scenarios.contact_paths import departure_walk, fixtures, replay, walks


class Paths(unittest.TestCase):
    def setUp(self):
        self.room = Room(
            json.loads((Path(__file__).resolve().parents[1] / "room.json").read_text())
        )
        self.paths = {p["scenario_name"]: p for p in fixtures(self.room)}

    def test_seconds_and_ordered(self):
        points = [dict(t=t, x=x, y=0) for t, x in [(1, 1), (2, 3), (6, 5)]]
        scenario = dict(duration_seconds=8, tags={"tag_0": points, "tag_1": points})

        def distance(index):
            return scenario_ranges(self.room, scenario, index, 161)["anchor_a-0"]["distance_m"]

        self.assertEqual(distance(80), 3)
        scenario["timebase"] = "seconds"
        self.assertEqual([distance(i) for i in [0, 30, 40, 80, 140]], [1, 2, 3, 4, 5])

    def test_bad_timestamps(self):
        scenario = self.paths["slow_contact"]
        for value in (None, True, "2", -1, 0, 9, 15, float("inf"), float("nan")):
            scenario["tags"]["tag_1"][1]["t"] = value
            with self.subTest(t=value), self.assertRaises(ValueError):
                validate_scenario(self.room, scenario)
        scenario["timebase"] = "milliseconds"
        with self.assertRaises(ValueError):
            validate_scenario(self.room, scenario)

    def test_family_splits_and_wire_payload(self):
        splits = {}
        for path in self.paths.values():
            self.assertEqual(splits.setdefault(path["family"], path["split"]), path["split"])
            ticks = list(replay(self.room, path))
            self.assertEqual(len(ticks), round(path["duration_seconds"] / PERIOD_S))
            for i, tick in enumerate(ticks):
                self.assertEqual(tick["sequence"], i)
                self.assertTrue(bytes.fromhex(tick["osc_hex"][-1]).startswith(b"/uwb/sync"))
            if path["scenario_name"] == "grazing":
                self.assertEqual(
                    sum(
                        1
                        for tick in ticks
                        if tick["proximity"]["valid"] and tick["proximity"]["distance_m"] <= 0.70
                    ),
                    2,
                )

    def test_disturbance_and_recovery(self):
        clean, jitter, outage = (
            self.paths[k] for k in ("clean_control", "jitter", "dropout_recovery")
        )
        self.assertEqual(clean["tags"], jitter["tags"])
        self.assertEqual(jitter["tags"], outage["tags"])
        ticks = list(replay(self.room, outage))
        self.assertEqual(ticks, list(replay(self.room, json.loads(json.dumps(outage)))))
        self.assertNotEqual(
            ticks[0]["raw_readings"], next(replay(self.room, clean))["raw_readings"]
        )
        for i, tick in enumerate(replay(self.room, jitter)):
            if not (30 <= i < 36 or 80 <= i < 94):
                self.assertEqual(tick["raw_readings"], ticks[i]["raw_readings"])
        self.assertEqual(
            [ticks[i]["tracking"]["1"]["state"] for i in (35, 36, 93, 94, 95)],
            ["holding", "tracked", "lost", "acquiring", "tracked"],
        )
        self.assertFalse(ticks[35]["proximity"]["valid"])
        self.assertTrue(ticks[95]["proximity"]["valid"])

    def test_walks_fit_room_and_walking_speed(self):
        for plan in walks(self.room):
            for path in plan["tags"].values():
                coords = [(p["x"], p["y"]) for p in path]
                self.assertTrue(all(0 <= x <= 8 and 0 <= y <= 6 for x, y in coords))
                self.assertLess(
                    max(math.dist(a, b) for a, b in zip(coords, coords[1:])) / PERIOD_S, 1.5
                )
            self.assertEqual(len(list(replay(self.room, plan))), 400)

    def test_split_leakage(self):
        from scenarios.contact_capture import batch

        plan = next(walks(self.room))
        for family in (plan["family"], "duplicate"):
            with self.assertRaisesRegex(ValueError, "crosses splits"):
                batch(None, self.room, [plan, dict(plan, split="test", family=family)], "J")

    def test_return_range_bursts_leave_planned_walk_and_loss_unchanged(self):
        plan = departure_walk(self.room)
        base = next(p for p in walks(self.room) if p["scenario_name"] == "return")
        self.assertEqual(plan["tags"], base["tags"])
        self.assertEqual(plan["disturbance"]["missing_ticks"], base["disturbance"]["missing_ticks"])
        self.assertEqual(plan, departure_walk(self.room))
        self.assertEqual(
            list(replay(self.room, plan)), list(replay(self.room, json.loads(json.dumps(plan))))
        )
        quiet = dict(plan, disturbance=dict(plan["disturbance"], bursts_mm=[]))
        changes = []
        for i in range(400):
            raw = scenario_ranges(self.room, plan, i, 400)
            reference = scenario_ranges(self.room, quiet, i, 400)
            for key, reading in raw.items():
                offset = reading["raw_mm"] - reference[key]["raw_mm"]
                if offset:
                    self.assertTrue(
                        any(
                            tag == reading["tag"]
                            and sensor == reading["anchor"]
                            and start <= i < start + n
                            for tag, sensor, start, n, _ in plan["disturbance"]["bursts_mm"]
                        )
                    )
                    changes.append(abs(offset))
        self.assertTrue(80 < max(changes) <= 115)
