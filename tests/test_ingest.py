"""Exercise BU03 framing, sender startup, and receiver freshness without hardware."""

import io
import json
import socket
import sys
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.request import urlopen

import receiver_udp
import serial_monitor
import state_server
import uwb_frame
from range_filter import RangeFilter


def frame(tag=0, seq=7, slot=2, raw_mm=2300):
    """Build one BU03 frame with a populated raw range slot and a decoy slot."""
    payload = bytearray(uwb_frame.PAYLOAD_SIZE)
    payload[4:6] = tag.to_bytes(2, "little")
    payload[8] = seq
    payload[10:14] = (1234).to_bytes(4, "little")
    offset = 10 + 4 * slot
    payload[offset:offset + 4] = raw_mm.to_bytes(4, "little")
    return uwb_frame.HEADER + bytes([len(payload)]) + payload + b"\x00\r\n"


def datagram(**fields):
    """Encode a default Pi reading with overrides for validation cases."""
    reading = {"anchor": "anchor_b", "tag": 0, "seq": 7, "raw_mm": 2300, "distance_m": 2.3}
    return json.dumps({**reading, **fields}).encode("utf-8")


class FrameTests(unittest.TestCase):
    """Check buffering and byte validation at the serial boundary."""

    def test_partial_frame_at_every_split(self):
        """Recover across every possible two-read boundary, including the header."""
        message = frame(tag=513, seq=255, slot=7)
        for split in range(len(message)):
            with self.subTest(split=split):
                buffer = bytearray(b"noise" + message[:split])
                self.assertEqual(list(uwb_frame.read_ranges(buffer, 7)), [])
                buffer.extend(message[split:])
                self.assertEqual(list(uwb_frame.read_ranges(buffer, 7)), [(513, 255, 2300)])
                self.assertEqual(buffer, b"")

    def test_recovers_after_bad_frames_and_missing_ranges(self):
        """Skip invalid lengths, bad terminators and both raw sentinels."""
        buffer = bytearray(uwb_frame.HEADER + b"\x01")
        buffer.extend(frame()[:-2] + b"XX")
        buffer.extend(frame(raw_mm=0) + frame(raw_mm=uwb_frame.MISSING_RANGE))
        buffer.extend(frame(seq=8) + frame(seq=9))
        self.assertEqual(list(uwb_frame.read_ranges(buffer, 2)), [(0, 8, 2300), (0, 9, 2300)])
        self.assertEqual(buffer, b"")
        for slot in (-1, 8):
            with self.subTest(slot=slot), self.assertRaises(ValueError):
                list(uwb_frame.read_ranges(buffer, slot))


class SenderTests(unittest.TestCase):
    """Check calibration and the sender's normal CLI entry point."""

    def test_filter_restarts_after_a_gap(self):
        """Retain the median/EMA within a stream and reseed after expiry."""
        filt = RangeFilter(bias_mm=100, alpha=0.4)
        with patch("range_filter.time.monotonic", side_effect=[1.0, 1.25, 2.25]):
            self.assertEqual(filt.update(1100), (1.0, 1.0))
            corrected, smoothed = filt.update(3100)
            self.assertEqual(corrected, 3.0)
            self.assertAlmostEqual(smoothed, 1.4)
            self.assertEqual(filt.update(8100), (8.0, 8.0))

    def test_sender_startup_uses_slot_and_isolates_tag_filters(self):
        """Start the CLI with split serial input and capture its outbound JSON."""
        first = frame(tag=0, slot=2, raw_mm=1100)
        serial_port = MagicMock()
        serial_port.__enter__.return_value = serial_port
        serial_port.in_waiting = 0
        serial_port.read.side_effect = [
            first[:20], first[20:], frame(tag=1, slot=2, raw_mm=5100),
            frame(tag=0, slot=2, raw_mm=3100), KeyboardInterrupt,
        ]
        serial_module = SimpleNamespace(Serial=MagicMock(return_value=serial_port))

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.settimeout(1)
            port = listener.getsockname()[1]
            argv = [
                "serial_monitor.py", "/dev/fake", "--anchor", "anchor_b", "--anchor-slot", "2",
                "--bias-mm", "100", "--udp-host", "127.0.0.1", "--udp-port", str(port),
            ]
            with (
                patch.dict(sys.modules, {"serial": serial_module}),
                patch.object(sys, "argv", argv),
                patch("range_filter.time.monotonic", side_effect=[1.0, 1.1, 1.2]),
                redirect_stdout(io.StringIO()),
                self.assertRaises(KeyboardInterrupt),
            ):
                serial_monitor.main()
            sent = [json.loads(listener.recvfrom(2048)[0]) for _ in range(3)]

        self.assertEqual([item["tag"] for item in sent], [0, 1, 0])
        self.assertEqual([item["raw_mm"] for item in sent], [1100, 5100, 3100])
        self.assertEqual([item["distance_m"] for item in sent], [1.0, 5.0, 1.4])
        self.assertTrue(all(item["anchor"] == "anchor_b" for item in sent))


class ReceiverTests(unittest.TestCase):
    """Exercise packet validation, independent aging and HTTP publication."""

    def setUp(self):
        """Isolate in-memory range state and suppress per-reading console output."""
        self.enterContext(patch.object(state_server, "_latest", {}))
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_validation_does_not_refresh_last_good_reading(self):
        """Reject malformed input while preserving age and last good values."""
        reading = datagram()
        invalid_packets = [
            b"\xff", b"[]", b"{}", b"[", b"[" * 1500,
            reading.ljust(receiver_udp.MAX_DATAGRAM_SIZE + 1),
            datagram(anchor="anchor_d"), datagram(anchor=[]), datagram(tag=True),
            datagram(tag="0"), datagram(tag=-1), datagram(tag=65536),
            datagram(seq=256), datagram(seq=7.5), datagram(raw_mm=0),
            datagram(raw_mm=uwb_frame.MISSING_RANGE), datagram(raw_mm="2300"),
            datagram(distance_m=float("nan")), datagram(distance_m=float("inf")),
            datagram(distance_m=10**400), datagram(distance_m=True),
            datagram(distance_m=-0.1), datagram(distance_m="2.3"),
            datagram(distance_m=uwb_frame.MISSING_RANGE / 1000),
        ]
        with patch("state_server.time.monotonic", return_value=10.0) as clock:
            self.assertTrue(receiver_udp.accept_datagram(reading, usb_active=True))
            clock.return_value = 10.9999
            row = state_server.snapshot()["ranges"]["anchor_b-0"]
            self.assertEqual(row["age_s"], 1.0)
            self.assertFalse(row["stale"])
            clock.return_value = 11.0
            for entry in invalid_packets:
                with self.subTest(packet=entry[:80]):
                    self.assertFalse(receiver_udp.accept_datagram(entry, usb_active=True))
            self.assertEqual(
                state_server.snapshot()["ranges"],
                {"anchor_b-0": {**json.loads(reading), "age_s": 1.0, "stale": True}},
            )

    def test_mixed_mode_reserves_anchor_a_and_keeps_each_pair_independent(self):
        """Publish USB A and both Pi anchors without double filtering or replacing A."""
        usb = MagicMock()
        local = frame(seq=255, slot=2, raw_mm=2000) + frame(tag=1, slot=2, raw_mm=5000)
        receiver = MagicMock()
        receiver.recvfrom.side_effect = [
            (datagram(anchor="anchor_b", seq=255), None),
            (datagram(anchor="anchor_c", tag=1, distance_m=6.0), None),
            (datagram(anchor="anchor_a", distance_m=99.0), None),
            (datagram(anchor="anchor_b", seq=0, distance_m=3.0), None),
            KeyboardInterrupt,
        ]
        usb.read.side_effect = [local[:11], local[11:], b"", b"", b""]
        with self.assertRaises(KeyboardInterrupt):
            receiver_udp.receive_ranges(receiver, usb, anchor_slot=2, bias_mm=250)

        rows = state_server.snapshot()["ranges"]
        self.assertEqual(set(rows), {"anchor_a-0", "anchor_a-1", "anchor_b-0", "anchor_c-1"})
        self.assertEqual(rows["anchor_a-0"]["distance_m"], 1.75)
        self.assertEqual(rows["anchor_a-1"]["distance_m"], 4.75)
        self.assertEqual(rows["anchor_b-0"]["seq"], 0)
        self.assertEqual(rows["anchor_b-0"]["distance_m"], 3.0)
        self.assertEqual(rows["anchor_c-1"]["distance_m"], 6.0)

    def test_udp_loopback_to_http_with_six_pairs(self):
        """Deliver all three anchors over UDP and observe pairs aging independently."""
        server = state_server.start_state_server(port=0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/api/state"
        with (
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver,
            patch("state_server.time.monotonic", return_value=10.0) as clock,
        ):
            receiver.bind(("127.0.0.1", 0))
            receiver.settimeout(1)
            destination = receiver.getsockname()
            for anchor in state_server.ANCHORS:
                for tag in (0, 1):
                    sender.sendto(datagram(anchor=anchor, tag=tag), destination)
                    packet, _ = receiver.recvfrom(2049)
                    self.assertTrue(receiver_udp.accept_datagram(packet, usb_active=False))
            clock.return_value = 11.25
            sender.sendto(datagram(anchor="anchor_c", tag=1, seq=8), destination)
            packet, _ = receiver.recvfrom(2049)
            self.assertTrue(receiver_udp.accept_datagram(packet, usb_active=False))

            with urlopen(url, timeout=1) as response:
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                rows = json.load(response)["ranges"]

        self.assertEqual(len(rows), 6)
        self.assertEqual(
            rows["anchor_c-1"],
            {**json.loads(datagram(anchor="anchor_c", tag=1, seq=8)), "age_s": 0.0, "stale": False},
        )
        self.assertEqual(sum(row["stale"] for row in rows.values()), 5)
