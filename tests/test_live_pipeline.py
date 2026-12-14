"""Verify that fresh range snapshots drive OSC and that stale ranges mute it.

The test uses the real HTTP state server and controller with synthetic distances
and a localhost OSC socket, with no UWB or audio output devices needed.
"""

import json
import math
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from state_server import start_state_server, update_range


ROOT = Path(__file__).resolve().parents[1]


def decode_gate(packet):
    """Return a tag's ID and gate from the fixed OSC packet layout."""
    if packet.startswith(b"/uwb/tag\x00"):
        tag, *controls = struct.unpack(">i7f", packet[-32:])
        return tag, controls[-1]
    return None


class LivePipelineTests(unittest.TestCase):
    """Exercise the HTTP-to-OSC and capture boundary as a subprocess."""

    def test_two_tags_track_then_fade_when_ranges_stop(self):
        """Synthetic fixes acquire both gates and then age out independently of OSC."""
        room = json.loads((ROOT / "room.json").read_text())
        tags = room.get("tag_ids", [0, 1])
        points = ((2.0, 2.0, room["tag_height_m"]), (7.0, 4.0, room["tag_height_m"]))
        server = start_state_server(port=0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        # A separate subprocess and ephemeral ports exercise the normal CLI path.
        with tempfile.TemporaryDirectory() as capture_dir, socket.socket(
            socket.AF_INET, socket.SOCK_DGRAM
        ) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.settimeout(0.1)
            controller = subprocess.Popen(
                [
                    sys.executable, str(ROOT / "positions.py"),
                    "--state-url", f"http://127.0.0.1:{server.server_port}/api/state",
                    "--osc-port", str(listener.getsockname()[1]),
                    "--capture-dir", capture_dir,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            try:
                # Publish complete range sets until both participant gates open.
                active = set()
                deadline = time.monotonic() + 4
                sequence = 0
                while active != set(tags) and time.monotonic() < deadline:
                    for anchor, coords in room["anchors"].items():
                        for tag, point in zip(tags, points, strict=True):
                            distance = math.dist(coords, point)
                            update_range(anchor, tag, sequence, round(distance * 1000), distance)
                    sequence = (sequence + 1) % 256
                    try:
                        gate = decode_gate(listener.recv(1024))
                    except TimeoutError:
                        continue
                    if gate is not None and gate[1] > 0:
                        active.add(gate[0])

                # Once publication stops, the controller must emit zero gates.
                muted = set()
                deadline = time.monotonic() + 4
                while muted != set(tags) and time.monotonic() < deadline:
                    try:
                        gate = decode_gate(listener.recv(1024))
                    except TimeoutError:
                        continue
                    if gate is not None and gate[1] == 0:
                        muted.add(gate[0])
            finally:
                controller.terminate()
                _, errors = controller.communicate(timeout=5)

            self.assertEqual(active, set(tags), errors.decode())
            self.assertEqual(muted, set(tags), errors.decode())
            ticks = [
                json.loads(line)
                for line in (Path(capture_dir) / "ticks.jsonl").read_text().splitlines()
            ]
            self.assertTrue(
                any(
                    (gate := decode_gate(bytes.fromhex(message))) is not None and gate[1] > 0
                    for tick in ticks
                    for message in tick["osc_hex"]
                )
            )
