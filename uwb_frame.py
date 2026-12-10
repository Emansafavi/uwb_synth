HEADER = b"CmdM:4"
PAYLOAD_SIZE = 91
PAYLOAD_START = len(HEADER) + 1
PAYLOAD_END = PAYLOAD_START + PAYLOAD_SIZE
FRAME_SIZE = PAYLOAD_END + 3  # One trailer byte, then CR LF.


def read_ranges(buffer, anchor_slot=0):
    """Yield (tag_id, sequence, raw_range) for the selected anchor slot."""
    while True:
        start = buffer.find(HEADER)
        if start == -1:
            # Keep enough bytes to catch a header split across two reads.
            del buffer[:max(0, len(buffer) - len(HEADER) + 1)]
            return

        del buffer[:start]
        if len(buffer) < FRAME_SIZE:
            return

        length = buffer[len(HEADER)]
        ending = buffer[FRAME_SIZE - 2:FRAME_SIZE]
        if length != PAYLOAD_SIZE or ending != b"\r\n":
            del buffer[0]
            continue

        payload = buffer[PAYLOAD_START:PAYLOAD_END]
        del buffer[:FRAME_SIZE]

        tag_id = int.from_bytes(payload[4:6], "little")
        sequence = payload[8]
        offset = 10 + 4 * anchor_slot
        raw_range = int.from_bytes(payload[offset:offset + 4], "little")

        if 0 < raw_range < 0xFFFFFFFF:
            yield tag_id, sequence, raw_range
