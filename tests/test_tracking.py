"""Verify the tracking, pair and clock contracts with synthetic ranges.

Feed production ticks deterministic inputs and decode the submitted datagrams
independently. A localhost listener checks the normal CLI capture end to end.
"""

import json
import math
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from positions import ANCHORS, BELL, FAR, GONG, PERIOD_S, Controller, Proximity, Room, demo_ranges


def decode(packet):
    """Unpack the OSC strings, type tag and numeric arguments independently."""
    address, _, _ = packet.partition(b"\0")
    offset = 4 * (len(address) // 4 + 1)
    types = packet[offset:].split(b"\0", 1)[0].decode("ascii")
    data_start = offset + 4 * (len(types) // 4 + 1)
    return address.decode(), types, struct.unpack(">" + types[1:], packet[data_start:])


class TrackingTests(unittest.TestCase):
    """Exercise the controller with asymmetric geometry and non-default IDs."""

    def setUp(self):
        """Use unequal anchor heights so losing height correction fails the tests."""
        self.config = json.loads((Path(__file__).resolve().parents[1] / "room.json").read_text())
        self.config["tag_ids"] = [37, 513]
        self.config["anchors"]["anchor_c"][2] += 1.4
        self.room = Room(self.config)
        self.controller = Controller(self.room)

    def raw(self, index, points=((2.0, 3.0), (7.0, 3.0))):
        """Generate exact slant ranges with realistic receiver metadata."""
        readings = {}
        for tag, point in zip(self.room.tags, points, strict=True):
            for name in ANCHORS:
                distance = math.dist((*point, self.config["tag_height_m"]), self.config["anchors"][name])
                readings[f"{name}-{tag}"] = dict(seq=index % 256, age_s=0.01, stale=False,
                                                 distance_m=distance, raw_mm=round(distance * 1000))
        return readings

    def tick(self, raw, index, **options):
        """Check each capture against sent bytes and return the evidence and decoded wire."""
        packets, records = [], []
        self.controller.tick(raw, index, index * PERIOD_S, index * 50_000_000, index + 100,
                             packets.append, records.append, **options)
        row, = records
        self.assertEqual(row["osc_hex"], [packet.hex() for packet in packets])
        self.assertEqual(row["raw_readings"], raw)
        self.assertEqual((row["monotonic_ns"], row["unix_ns"]), (index * 50_000_000, index + 100))
        messages = [decode(packet) for packet in packets]
        self.assertEqual(messages[-1], ("/uwb/sync", ",i", (row["sequence"],)))
        self.assertEqual(row["sequence"], index % (1 << 31))
        json.dumps(row, allow_nan=False)
        return row, messages

    def test_acquisition_refresh_smoothing_and_wire_types(self):
        """Only refreshed triples open gates, with normalized motion in room units."""
        row, initial = self.tick(self.raw(0), 0)
        self.assertEqual(row["tracking"]["37"]["reason"], "first_fix")
        self.assertEqual(initial[0], ("/uwb/tag", ",ifffffff", (37,) + (0.0,) * 7))
        self.assertFalse(any(address == "/uwb/motion" for address, _, _ in initial))
        partial = self.raw(1)
        partial["anchor_c-37"]["seq"] = 0
        row, _ = self.tick(partial, 1)
        self.assertEqual(row["tracking"]["37"]["reason"], "awaiting_anchor_refresh")
        self.assertEqual(row["tracking"]["513"]["state"], "tracked")
        row, wire = self.tick(self.raw(2), 2)
        tag, motion = wire[:2]
        self.assertEqual(tag[:2], ("/uwb/tag", ",ifffffff"))
        self.assertEqual(tag[2][0], 37)
        self.assertEqual(tag[2][-1], 1)
        self.assertAlmostEqual(sum(gain**2 for gain in tag[2][3:7]), 1.0, places=6)
        self.assertEqual(motion[:2], ("/uwb/motion", ",ifff"))
        for observed, expected in zip(motion[2], (37, 0.25, 0.5, 0.0), strict=True):
            self.assertAlmostEqual(observed, expected, places=6)
        self.assertEqual(wire[-2], ("/uwb/pair", ",if", (0, 5.0)))

        # A step should advance only partway. Velocity uses filtered meters and seconds.
        row, _ = self.tick(self.raw(3, ((2.2, 3), (7, 3))), 3)
        x, y = row["tracking"]["37"]["position_m"]
        self.assertTrue(2 < x < 2.2)
        self.assertAlmostEqual(y, 3.0)
        self.assertAlmostEqual(row["tracking"]["37"]["speed_m_s"], (x - 2) / PERIOD_S)

    def test_rejection_reasons_and_independent_drop(self):
        """Missing, stale, skewed and inconsistent ranges close only the affected gate."""
        cases = [
            ("missing_anchor", None), ("stale", {"stale": True}), ("stale", {"age_s": 0.6}),
            ("anchor_skew", {"age_s": 0.3}), ("invalid_age", {"age_s": -0.1}),
            ("invalid_range", {"distance_m": -1}), ("poor_fit", {"distance_m": 70}),
        ]
        for expected, update in cases:
            with self.subTest(expected=expected, update=update):
                self.config["hold_s"] = 0.0
                self.room = Room(self.config)
                self.controller = Controller(self.room)
                self.tick(self.raw(0), 0)
                self.tick(self.raw(1), 1)
                raw = self.raw(2)
                if update is None:
                    del raw["anchor_a-37"]
                else:
                    raw["anchor_a-37"].update(update)
                row, wire = self.tick(raw, 2)
                bad = row["tracking"]["37"]
                self.assertEqual((bad["state"], bad["reason"], bad["position_m"]), ("lost", expected, None))
                if expected == "poor_fit":
                    self.assertGreater(bad["residual_m"], self.config["max_residual_m"])
                if expected == "anchor_skew":
                    self.assertAlmostEqual(bad["skew_s"], 0.29)
                self.assertEqual([args[0] for addr, _, args in wire if addr == "/uwb/motion"], [513])
                self.assertEqual(wire[0][2], (37,) + (0.0,) * 7)
                self.assertIn(("/uwb/pair", ",if", (0, -1.0)), wire)
                self.assertEqual(row["proximity"]["strike"], FAR)

    def test_short_dropout_holds_audio_without_pair_events(self):
        """Keep the last audible point through a brief gap, then close a long gap."""
        self.tick(self.raw(0), 0)
        self.tick(self.raw(1), 1)
        raw = self.raw(2)
        raw["anchor_a-37"]["stale"] = True
        row, wire = self.tick(raw, 2)
        held = row["tracking"]["37"]
        self.assertEqual((held["state"], held["reason"]), ("holding", "stale"))
        self.assertIsNotNone(held["position_m"])
        self.assertEqual(held["speed_m_s"], 0.0)
        self.assertEqual(row["proximity"]["reason"], "tag_unavailable")
        self.assertEqual(wire[0][2][-1], 1.0)
        row, _ = self.tick(self.raw(3), 3)
        self.assertEqual(row["tracking"]["37"]["state"], "tracked")
        self.assertEqual(row["tracking"]["37"]["speed_m_s"], 0.0)
        for index in range(4, 12):
            row, _ = self.tick({}, index)
        self.assertEqual(row["tracking"]["37"]["state"], "lost")
        self.assertIsNone(row["tracking"]["37"]["position_m"])

    def test_receiver_gap_and_return_inside_gong(self):
        """Opening after loss starts at zero speed and cannot invent a gong crossing."""
        self.config["hold_s"] = 0.0
        self.room = Room(self.config)
        self.controller = Controller(self.room)
        self.tick(self.raw(0), 0)
        self.tick(self.raw(1), 1)
        row, _ = self.tick({}, 2, receiver_error="connection refused")
        self.assertEqual(row["tracking"]["37"]["reason"], "receiver_unavailable")
        near = ((4.0, 3.0), (4.4, 3.0))
        row, _ = self.tick(self.raw(3, near), 3)
        self.assertEqual(row["tracking"]["37"]["state"], "acquiring")
        row, wire = self.tick(self.raw(4, near), 4)
        self.assertEqual(row["tracking"]["37"]["speed_m_s"], 0.0)
        self.assertEqual(row["proximity"]["mode"], GONG)
        self.assertFalse(any(addr == "/uwb/strike" for addr, _, _ in wire))
        row, _ = self.tick(self.raw(20), 20)
        self.assertEqual(row["tracking"]["37"]["reason"], "tick_gap")

    def test_fetch_delay_and_cross_tag_skew(self):
        """HTTP latency counts toward age, and individually fresh tags can be too far apart in time."""
        self.tick(self.raw(0), 0)
        raw = self.raw(1)
        for name in ANCHORS:
            raw[f"{name}-513"]["age_s"] = 0.32
        row, wire = self.tick(raw, 1)
        self.assertEqual(row["proximity"]["reason"], "pair_skew")
        self.assertEqual(sum(addr == "/uwb/motion" for addr, _, _ in wire), 2)
        self.assertFalse(row["proximity"]["valid"])
        row, _ = self.tick(raw, 2, fetch_s=0.2)
        self.assertAlmostEqual(row["tracking"]["513"]["max_age_s"], 0.52)
        self.assertEqual(row["tracking"]["513"]["reason"], "stale")

    def test_hysteresis_and_repeated_bell(self):
        """Hold near thresholds, require re-entry for gong and pace repeated bells."""
        pair = Proximity(self.config)
        steps = [(3, 0, FAR, FAR), (1.7, 1, BELL, BELL), (1.95, 2, BELL, FAR),
                 (1.7, 3.5, BELL, BELL), (0.74, 4, GONG, GONG), (0.9, 5, GONG, FAR),
                 (1.0, 6, BELL, FAR), (0.70, 7, GONG, GONG), (2.1, 8, FAR, FAR)]
        for distance, now, tier, strike in steps:
            self.assertEqual(pair.update(distance, now), (tier, strike))

    def test_demo_bytes_events_and_sync_rollover(self):
        """Replay the same demo twice and compare every packet including shared events."""
        runs = []
        for _ in range(2):
            self.controller = Controller(self.room)
            run = []
            for index in range(320):
                row, wire = self.tick(demo_ranges(self.room, index), index)
                run.append(row["osc_hex"])
                if row["proximity"]["strike"]:
                    self.assertEqual(wire[-2], ("/uwb/strike", ",i", (row["proximity"]["strike"],)))
            runs.append(run)
        self.assertEqual(runs[0], runs[1])
        events = [decode(bytes.fromhex(packet))[2][0] for tick in runs[0] for packet in tick
                  if bytes.fromhex(packet).startswith(b"/uwb/strike\0")]
        self.assertIn(BELL, events)
        self.assertIn(GONG, events)
        self.tick({}, 1 << 31)

    def test_tag_id_validation_and_default(self):
        """Older room files retain their IDs and invalid participant mappings fail early."""
        del self.config["tag_ids"]
        self.assertEqual(Room(self.config).tags, (0, 1))
        for ids in ([1, 1], [1], [True, 1], [1, 65536], [-1, 1]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                Room(dict(self.config, tag_ids=ids))

    def test_partial_dispatch_records_only_submitted_bytes(self):
        """A socket failure preserves the sent prefix and labels the interrupted tick."""
        submitted, rows = [], []

        def send(packet):
            """Raise on the second datagram to simulate a transport failure."""
            if submitted:
                raise OSError("test send failure")
            submitted.append(packet)

        with self.assertRaisesRegex(OSError, "test send failure"):
            self.controller.tick({}, 0, 0, 0, 0, send, rows.append)
        row, = rows
        self.assertEqual(row["osc_hex"], [p.hex() for p in submitted])
        self.assertEqual(row["send_error"], "test send failure")

    def test_demo_cli_capture_matches_loopback_packets(self):
        """Match complete UDP ticks at an ephemeral listener to the real capture file."""
        script = Path(__file__).resolve().parents[1] / "positions.py"
        with tempfile.TemporaryDirectory() as path, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0))
            sock.settimeout(4.0)
            process = subprocess.Popen(
                [sys.executable, "-B", str(script), "--demo", "--capture-dir", path,
                 "--osc-port", str(sock.getsockname()[1])],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            received, tick = [], []
            try:
                # Wait for the next tick to prove that the four preceding callbacks finished.
                while len(received) < 5:
                    packet = sock.recv(2048)
                    tick.append(packet.hex())
                    if decode(packet)[0] == "/uwb/sync":
                        received.append(tick)
                        tick = []
            finally:
                process.send_signal(signal.SIGINT)
                _, errors = process.communicate(timeout=4)
            self.assertEqual(process.returncode, 0, errors.decode())
            rows = [json.loads(line) for line in (Path(path) / "ticks.jsonl").read_text().splitlines()]
            self.assertEqual([row["osc_hex"] for row in rows[:4]], received[:4])
            self.assertEqual([row["sequence"] for row in rows[:4]], [0, 1, 2, 3])
            self.assertEqual(json.loads((Path(path) / "session.json").read_text())["mode"], "demo")
