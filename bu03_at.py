
import re
import sys
import time

import serial

device, command = sys.argv[1:]
reply = bytearray()

with serial.Serial(device, 115200, timeout=0.2) as port:
    time.sleep(0.5)
    port.reset_input_buffer()
    port.write((command + "\r\n").encode("ascii"))
    port.flush()

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        reply.extend(port.read(port.in_waiting or 1))

matches = re.findall(
    rb"ID:\s*\d+,\s*Role:\s*\d+,\s*CH:\s*\d+,\s*Rate:\s*\d+"
    rb"|^[ \t]*(?:OK|ERR)[ \t]*\r?$",
    reply,
    re.IGNORECASE | re.MULTILINE,
)
for match in matches:
    print(match.decode("ascii").strip())
if not matches:
    print(f"No recognizable AT reply. Received {len(reply)} bytes.")
