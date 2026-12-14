"""Export synchronized mono stems after SuperCollider reports Finalized.

Usage: python3 export_mono.py TAKE_DIRECTORY --finalized
The flag is your confirmation that recording has stopped and the WAV is closed.
"""

import argparse
import contextlib
import struct
import sys
import wave
from pathlib import Path

OUTPUT_NAMES = ("tag_1_mono.wav", "tag_2_mono.wav", "shared_mono.wav")
PCM_GUID = bytes.fromhex("0100000000001000800000aa00389b71")


def input_info(file):
    """Validate a RIFF PCM WAV and return (sample rate, data offset, frames)."""
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    header = file.read(12)
    if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
        raise ValueError("Expected a RIFF/WAVE file.")
    end = struct.unpack_from("<I", header, 4)[0] + 8
    if end > size or end < 12:
        raise ValueError("Truncated or invalid RIFF file.")
    fmt = None
    data = None
    while file.tell() < end:
        chunk_header = file.read(8)
        if len(chunk_header) != 8:
            raise ValueError("Incomplete WAV chunk header.")
        name, length = struct.unpack("<4sI", chunk_header)
        start = file.tell()
        if start + length + (length & 1) > end:
            raise ValueError("Truncated WAV chunk.")
        if name == b"fmt ":
            if fmt is not None or length < 16:
                raise ValueError("Invalid WAV format chunk.")
            fmt = file.read(min(length, 40))
        elif name == b"data":
            if data is not None:
                raise ValueError("Multiple WAV data chunks are unsupported.")
            data = (start, length)
        file.seek(start + length + (length & 1))
    if fmt is None or data is None:
        raise ValueError("WAV must contain format and data chunks.")
    encoding, channels, rate, byte_rate, align, bits = struct.unpack_from("<HHIIHH", fmt)
    if encoding == 0xFFFE:
        if (len(fmt) < 40 or struct.unpack_from("<H", fmt, 16)[0] < 22
                or struct.unpack_from("<H", fmt, 18)[0] != 24 or fmt[24:40] != PCM_GUID):
            raise ValueError("Expected 24-bit PCM extensible WAV.")
    elif encoding != 1:
        raise ValueError("Expected uncompressed PCM WAV.")
    if channels != 6 or bits != 24 or align != 18 or rate == 0 or byte_rate != rate * align:
        raise ValueError("Expected six-channel, 24-bit PCM WAV with a valid sample rate.")
    if rate != 48000:
        raise ValueError(f"Expected a 48000 Hz source, got {rate} Hz. Record at 48 kHz; "
                         "resampling would change synchronization frame mapping.")
    if data[1] == 0 or data[1] % align:
        raise ValueError("WAV data must contain whole, nonempty six-channel frames.")
    return rate, data[0], data[1] // align


def mix_chunk(data):
    """Normalize signed 24-bit PCM and average each adjacent stereo pair."""
    outputs = [bytearray(), bytearray(), bytearray()]
    for frame in range(0, len(data), 18):
        for pair in range(3):
            offset = frame + pair * 6
            left = int.from_bytes(data[offset:offset + 3], "little", signed=True)
            right = int.from_bytes(data[offset + 3:offset + 6], "little", signed=True)
            outputs[pair].extend(struct.pack("<f", (left + right) / (2 * 2**23)))
    return outputs


def export(take, chunk_frames=4096):
    take = Path(take)
    if chunk_frames <= 0:
        raise ValueError("chunk_frames must be positive.")
    created = []
    try:
        with (take / "stems.wav").open("rb") as source, contextlib.ExitStack() as stack:
            rate, offset, frames = input_info(source)
            data_size = frames * 4
            if data_size > 0xFFFFFFFF - 36:
                raise ValueError("Output exceeds the RIFF WAV size limit.")
            header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + data_size,
                                 b"WAVE", b"fmt ", 16, 3, 1, rate, rate * 4,
                                 4, 32, b"data", data_size)
            writers = []
            for name in OUTPUT_NAMES:
                path = take / name
                handle = path.open("xb")
                created.append(path)
                stack.enter_context(handle)
                handle.write(header)
                writers.append(handle)
            source.seek(offset)
            remaining = frames
            while remaining:
                count = min(remaining, chunk_frames)
                data = source.read(count * 18)
                if len(data) != count * 18:
                    raise ValueError("Input WAV became truncated during export.")
                for writer, mono in zip(writers, mix_chunk(data)):
                    writer.write(mono)
                remaining -= count
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return tuple(take / name for name in OUTPUT_NAMES)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path, help="Take directory containing stems.wav")
    parser.add_argument("--finalized", action="store_true",
                        help="Confirm SuperCollider has reported Finalized and closed the WAV")
    args = parser.parse_args(argv)
    if not args.finalized:
        print("Wait for SuperCollider's Finalized message, then rerun with --finalized.",
              file=sys.stderr)
        return 1
    try:
        paths = export(args.take)
    except (OSError, ValueError, wave.Error) as error:
        print(f"Mono export failed: {error}", file=sys.stderr)
        return 1
    for path in paths:
        print(f"Created {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
