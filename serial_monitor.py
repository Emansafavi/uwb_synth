##
import argparse
import serial
import json
import socket

from uwb_frame import read_ranges
from range_filter import RangeFilter

def main(): 
    parser = argparse.ArgumentParser(description="Print bytes from a UWB anchor")
    parser.add_argument("device", help="Path to the USB serial Device")
    parser.add_argument("--baud", type=int , default=115200)
    parser.add_argument("--bias-mm", type=float, default=0.0)
    parser.add_argument("--anchor-slot", type=int, choices=range(8), default=0)
    parser.add_argument("--anchor", required=True, help="Name used in outgoing readings")
    parser.add_argument("--udp-host", help="Receiver IP address")
    parser.add_argument("--udp-port", type=int, default=18765)
    args = parser.parse_args()

    with(
        serial.Serial(args.device, args.baud, timeout=0.25) as anchor,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        
        print(f"Reading {args.device} at {args.baud} BUAD", flush=True)

        receiver.settimeout(0.02)
        buffer = bytearray()
        filters = {}

        while True:
            chunk= anchor.read(64)
            if chunk:
                buffer.extend(chunk)
                for tag_id, sequence, raw_range in read_ranges(buffer, anchor_slot=0):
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
                        packet = json.dumps(reading).encode("utf-8")
                        sender.sendto(packet, (args.udp_host, args.udp_port))
                    print(
                        f"tag={tag_id} seq={sequence:3d} raw={raw_range} "
                        f"corrected={corrected_m:.3f} m smoothed={smoothed_m:.3f} m",
                        flush=True,
                    )
if __name__ == "__main__":
    try: 
        main()
    except KeyboardInterrupt:
        pass
    
