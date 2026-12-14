"""Decode fixed-length BU03 serial readings from an incremental byte buffer."""

# BU03 framing and raw range layout shared by the USB and Pi readers.
HEADER = b"CmdM:4"
PAYLOAD_SIZE = 91
PAYLOAD_START = len(HEADER) + 1
PAYLOAD_END = PAYLOAD_START + PAYLOAD_SIZE
FRAME_SIZE = PAYLOAD_END + 3  # One trailer byte, then CR LF.
ANCHOR_SLOTS = range(8)
MISSING_RANGE = 0xFFFFFFFF


def read_ranges(buffer, anchor_slot=0):
    """Consume complete frames and yield tag, sequence and raw millimeters."""
    if type(anchor_slot) is not int or anchor_slot not in ANCHOR_SLOTS:
        raise ValueError("anchor slot must be an integer from 0 to 7")
    offset = 10 + 4 * anchor_slot

    while True:
        start = buffer.find(HEADER)
        if start == -1:
            # Keep enough bytes to catch a header split across two reads.
            del buffer[:max(0, len(buffer) - len(HEADER) + 1)]
            return

        del buffer[:start]
        if len(buffer) < PAYLOAD_START:
            return

        # Reject a bad length immediately and scan again for the next header.
        if buffer[len(HEADER)] != PAYLOAD_SIZE:
            del buffer[0]
            continue
        if len(buffer) < FRAME_SIZE:
            return
        if buffer[FRAME_SIZE - 2:FRAME_SIZE] != b"\r\n":
            del buffer[0]
            continue

        # The prototype consumes the raw array and skips missing-range markers.
        payload = buffer[PAYLOAD_START:PAYLOAD_END]
        del buffer[:FRAME_SIZE]

        tag_id = int.from_bytes(payload[4:6], "little")
        sequence = payload[8]
        raw_range = int.from_bytes(payload[offset:offset + 4], "little")

        if 0 < raw_range < MISSING_RANGE:
            yield tag_id, sequence, raw_range
