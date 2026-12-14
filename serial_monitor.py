"""Read a BU03 anchor over serial and optionally forward filtered ranges by UDP."""

import argparse
import json
import math
import socket
import sys

from range_filter import RangeFilter
from uwb_frame import ANCHOR_SLOTS, read_ranges


def main():
    """Parse the sender CLI, then read and forward one configured hardware slot."""
    parser = argparse.ArgumentParser(description="Print bytes from a UWB anchor")
    parser.add_argument("device", help="Path to the USB serial Device")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--bias-mm", type=float, default=0.0)
    parser.add_argument("--anchor-slot", type=int, choices=ANCHOR_SLOTS, default=0)
    parser.add_argument("--anchor", required=True, help="Name used in outgoing readings")
    parser.add_argument("--udp-host", help="Receiver IP address")
    parser.add_argument("--udp-port", type=int, default=18765)
    args = parser.parse_args()
    if not math.isfinite(args.bias_mm):
        parser.error("--bias-mm must be finite")

    import serial

    with (
        serial.Serial(args.device, args.baud, timeout=0.25) as anchor,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        print(f"Reading {args.device} at {args.baud} baud, slot {args.anchor_slot}", flush=True)

        buffer = bytearray()
        filters = {}

        while True:
            # Block for one byte when idle and drain available bytes otherwise.
            chunk = anchor.read(anchor.in_waiting or 1)
            if not chunk:
                continue
            buffer.extend(chunk)
            for tag_id, sequence, raw_range in read_ranges(buffer, args.anchor_slot):
                if tag_id not in filters:
                    filters[tag_id] = RangeFilter(bias_mm=args.bias_mm)
                corrected_m, smoothed_m = filters[tag_id].update(raw_range)
                if args.udp_host:
                    reading = {
                        "anchor": args.anchor,
                        "tag": tag_id,
                        "seq": sequence,
                        "raw_mm": raw_range,
                        "distance_m": smoothed_m,
                    }
                    packet = json.dumps(reading, allow_nan=False).encode("utf-8")
                    try:
                        sender.sendto(packet, (args.udp_host, args.udp_port))
                    except OSError as error:
                        print(f"UDP send failed: {error}", file=sys.stderr, flush=True)
                print(
                    f"tag={tag_id} seq={sequence:3d} raw={raw_range} "
                    f"corrected={corrected_m:.3f} m smoothed={smoothed_m:.3f} m",
                    flush=True,
                )


# Let a terminal interrupt close the serial port and socket through the contexts above.
if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
