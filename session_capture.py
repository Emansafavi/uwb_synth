"""Write a versioned DDSP control session as room metadata plus JSON Lines.

The position process records the inputs, decisions, and submitted OSC bytes.
An independent SuperCollider stem recorder provides the audio sample clock.
"""

import json
import time
from pathlib import Path


class Capture:
    """Own one capture directory and close the tick stream on exit."""

    def __init__(self, directory, room_config, demo):
        """Store the capture configuration without taking filesystem ownership."""
        self.directory = Path(directory) if directory is not None else None
        self.room_config = room_config
        self.demo = demo
        self.stream = None

    def __enter__(self):
        """Open a fresh control log with an adjacent clock and geometry manifest."""
        if self.directory is None:
            return self
        metadata = json.dumps(
            {
                "schema_version": 1,
                "mode": "demo" if self.demo else "live",
                "started_unix_ns": time.time_ns(),
                "started_monotonic_ns": time.monotonic_ns(),
                "room": self.room_config,
            },
            indent=2,
            allow_nan=False,
        )
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / "ticks.jsonl"
        stream = path.open("x", encoding="utf-8", buffering=1)
        try:
            with (self.directory / "session.json").open("x", encoding="utf-8") as manifest:
                manifest.write(metadata + "\n")
        except BaseException:
            stream.close()
            path.unlink()
            raise
        self.stream = stream
        return self

    def record_tick(self, payload):
        """Append one documented tick and make completed rows readable immediately."""
        if self.stream is not None:
            self.stream.write(json.dumps(payload, allow_nan=False, separators=(",", ":")) + "\n")

    def __exit__(self, *_):
        """Flush and close a capture, including after a keyboard interrupt."""
        if self.stream is not None:
            self.stream.close()
            self.stream = None
