import argparse
import json
import socket

import serial

from range_filter import RangeFilter
from uwb_frame import read_ranges
from state_server import start_state_server, update_range


def print_reading(anchor, tag, seq, raw_mm, distance_m):
    update_range(anchor, tag, seq, raw_mm, distance_m)
    print(
        f"{anchor} tag={tag} seq={seq:3d} "
        f"raw={raw_mm} mm smoothed={distance_m:.3f} m",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description="Read USB and UDP UWB anchors.")
    parser.add_argument("--bind", required=True, help="Ubuntu Tailscale IPv4 address")
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--device", default="/dev/ttyACM0")
    parser.add_argument("--anchor-slot", type=int, choices=range(8), default=0)
    parser.add_argument("--bias-mm", type=float, default=250.0)
    args = parser.parse_args()

    buffer = bytearray()
    filters = {}
    start_state_server()
    print("UWB dashboard: http://127.0.0.1:8780", flush=True)

    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver,
        serial.Serial(args.device, baudrate=115200, timeout=0) as usb,
    ):
        receiver.bind((args.bind, args.port))
        receiver.settimeout(0.02)

        print(f"anchor_a USB: {args.device}, slot {args.anchor_slot}", flush=True)
        print(f"Pi UDP listener: {args.bind}:{args.port}", flush=True)

        while True:
            buffer.extend(usb.read(4096))
            for tag, seq, raw_mm in read_ranges(buffer, args.anchor_slot):
                if tag not in filters:
                    filters[tag] = RangeFilter(bias_mm=args.bias_mm)

                _, distance_m = filters[tag].update(raw_mm)
                print_reading("anchor_a", tag, seq, raw_mm, distance_m)

            try:
                packet, _ = receiver.recvfrom(2048)
            except socket.timeout:
                continue

            try:
                reading = json.loads(packet)
                anchor = reading["anchor"]
                tag = reading["tag"]
                seq = int(reading["seq"])
                raw_mm = int(reading["raw_mm"])
                distance_m = float(reading["distance_m"])
            except (ValueError, KeyError, TypeError, OverflowError):
                continue

            print_reading(anchor, tag, seq, raw_mm, distance_m)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        raise SystemExit(f"Receiver error: {error}") from None
