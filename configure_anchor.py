"""Set the Ubuntu BU03 to anchor ID 2 for this run, without saving to flash."""

import argparse
import re
import time

import serial

from uwb_frame import read_ranges

COMMAND = b"AT+SETCFG=2,1,1,1\r\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("--slot", type=int, default=2)
    args = parser.parse_args()

    with serial.Serial(args.device, 115200, timeout=0.1) as port:
        time.sleep(0.3)
        port.reset_input_buffer()
        port.write(COMMAND)
        port.flush()
        deadline = time.monotonic() + 6
        frames = bytearray()
        response = bytearray()
        tags = set()
        while time.monotonic() < deadline:
            chunk = port.read(port.in_waiting or 1)
            if not chunk:
                continue
            frames.extend(chunk)
            response.extend(chunk)
            if len(response) > 16000:
                del response[:-16000]
            for tag, _, _ in read_ranges(frames, args.slot):
                tags.add(tag)
            if len(tags) >= 2:
                break

    confirmed = re.search(rb"ID:\s*2,\s*Role:\s*1,\s*CH:\s*1,\s*Rate:\s*1", response)
    if not confirmed and not tags:
        raise SystemExit("Anchor role could not be verified; check USB and BU03 AT connection")
    print(f"Ubuntu BU03: requested anchor ID 2, CH 1; observed tags {sorted(tags)}. No AT+SAVE sent.", flush=True)


if __name__ == "__main__":
    main()
