##
import argparse
import serial

from uwb_frame import read_ranges
from range_filter import RangeFilter

def main(): 
    parser = argparse.ArgumentParser(description="Print bytes from a UWB anchor")
    parser.add_argument("device", help="Path to the USB serial Device")
    parser.add_argument("--baud", type=int , default=115200)
    parser.add_argument("--bias-mm", type=float, default=0.0)
    args = parser.parse_args()

    with serial.Serial(args.device, args.baud, timeout=0.25) as anchor:
        print(f"Reading {args.device} at {args.baud} BUAD", flush=True)

        buffer = bytearray()
        filters = {}

        while True:
            chunk= anchor.read(64)
            if chunk:
                buffer.extend(chunk)
                for tag_id, sequence, raw_range in read_ranges(buffer):
                    if tag_id not in filters:
                        filters[tag_id] = RangeFilter(bias_mm=args.bias_mm)
                    corrected_m, smoothed_m = filters[tag_id].update(raw_range)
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
    
