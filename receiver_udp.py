"""Combine one local USB anchor and remote UDP ranges into a live dashboard."""

import argparse
from contextlib import nullcontext
import json
import math
import socket

from range_filter import RangeFilter
from state_server import USB_ANCHOR, start_state_server, update_range
from uwb_frame import ANCHOR_SLOTS, read_ranges

MAX_DATAGRAM_SIZE = 2048


def print_reading(anchor, tag, seq, raw_mm, distance_m):
    """Publish a validated range and print the value accepted by the dashboard."""
    if not update_range(anchor, tag, seq, raw_mm, distance_m):
        return False
    print(
        f"{anchor} tag={tag} seq={seq:3d} "
        f"raw={raw_mm} mm smoothed={distance_m:.3f} m",
        flush=True,
    )
    return True


def accept_datagram(packet, *, usb_active):
    """Decode one UTF-8 JSON reading and reserve anchor A for USB in mixed mode."""
    if len(packet) > MAX_DATAGRAM_SIZE:
        return False
    try:
        reading = json.loads(packet.decode("utf-8"))
        anchor, tag, seq, raw_mm, distance_m = (
            reading["anchor"], reading["tag"], reading["seq"],
            reading["raw_mm"], reading["distance_m"],
        )
    except (ValueError, KeyError, TypeError, RecursionError):
        return False

    if usb_active and anchor == USB_ANCHOR:
        return False
    return print_reading(anchor, tag, seq, raw_mm, distance_m)


def receive_ranges(receiver, usb, anchor_slot, bias_mm):
    """Poll USB and UDP in the same loop, filtering each USB tag independently."""
    buffer = bytearray()
    filters = {}
    while True:
        if usb is not None:
            buffer.extend(usb.read(4096))
            for tag, seq, raw_mm in read_ranges(buffer, anchor_slot):
                if tag not in filters:
                    filters[tag] = RangeFilter(bias_mm=bias_mm)
                _, distance_m = filters[tag].update(raw_mm)
                print_reading(USB_ANCHOR, tag, seq, raw_mm, distance_m)

        # Leave room for one extra byte so oversized datagrams are always rejected.
        try:
            packet, _ = receiver.recvfrom(MAX_DATAGRAM_SIZE + 1)
        except socket.timeout:
            continue
        accept_datagram(packet, usb_active=usb is not None)


def main():
    """Open the configured sources and serve live state until interrupted."""
    parser = argparse.ArgumentParser(description="Read USB and UDP UWB anchors.")
    parser.add_argument("--bind", required=True, help="Ubuntu Tailscale IPv4 address")
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--device", default="/dev/ttyACM0")
    parser.add_argument("--anchor-slot", type=int, choices=ANCHOR_SLOTS, default=0)
    parser.add_argument("--bias-mm", type=float, default=250.0)
    parser.add_argument("--udp-only", action="store_true", help="Receive all anchors over UDP")
    args = parser.parse_args()
    if not math.isfinite(args.bias_mm):
        parser.error("--bias-mm must be finite")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind((args.bind, args.port))
        receiver.settimeout(0.02)

        # Import pyserial only for mixed mode, after the UDP bind succeeds.
        usb_source = nullcontext()
        if not args.udp_only:
            import serial

            usb_source = serial.Serial(args.device, baudrate=115200, timeout=0)
        with usb_source as usb:
            server = start_state_server()
            try:
                print("UWB dashboard: http://127.0.0.1:8780", flush=True)
                if usb is not None:
                    print(f"{USB_ANCHOR} USB: {args.device}, slot {args.anchor_slot}", flush=True)
                print(f"UDP listener: {args.bind}:{receiver.getsockname()[1]}", flush=True)
                receive_ranges(receiver, usb, args.anchor_slot, args.bias_mm)
            finally:
                server.shutdown()
                server.server_close()


# A terminal interrupt exits cleanly and bind/device failures reach the operator.
if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        raise SystemExit(f"Receiver error: {error}") from None
