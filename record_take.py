"""Create a fresh take and guide a manual SuperCollider IDE recording.

Example: python3 record_take.py recordings/take-01 --demo
Live mode requires the UWB receiver and remote senders to be started separately;
do not use ./start, which also starts a competing patch and controller.
"""

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

from positions import Room

ROOT = Path(__file__).resolve().parent
DEFAULT_ROOM = ROOT / "room.json"


def sc_string(value):
    """Quote a path as a SuperCollider string without allowing control characters."""
    value = str(value)
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Paths containing control characters are not supported.")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def port_number(value):
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path, help="New directory for this take (must not exist)")
    parser.add_argument("--room", type=Path, default=DEFAULT_ROOM)
    parser.add_argument("--demo", action="store_true", help="Use synthetic positions, not UWB")
    parser.add_argument("--state-url", default="http://127.0.0.1:8780/api/state")
    parser.add_argument("--osc-port", type=port_number, default=57120,
                        help="Must match NetAddr.langPort in the IDE")
    args = parser.parse_args(argv)

    try:
        config = json.loads(args.room.read_text(encoding="utf-8"))
        room = Room(config)
        take = args.take.expanduser().absolute()
        wav = take / "stems.wav"
        wav_sc = sc_string(wav)
        patch_sc = sc_string(ROOT / "dance.scd")
        # mkdir without exist_ok is the ownership boundary: never reuse a take.
        take.mkdir(parents=True, exist_ok=False)
        snapshot = take / "room.json"
        with snapshot.open("x", encoding="utf-8") as file:
            json.dump(config, file, indent=2, allow_nan=False)
            file.write("\n")
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Cannot prepare take: {error}", file=sys.stderr)
        return 1

    print(f"Take: {take}")
    print("Stop any other controller/patch first; do not run ./start alongside this helper.")
    if not args.demo:
        print("Live: start the receiver and remote senders separately before continuing; "
              f"check {args.state_url}. This helper does not start them.")
    print(f"In the SuperCollider IDE, verify NetAddr.langPort is {args.osc_port}.")
    print("Evaluate these lines together in the IDE (with your audio device configured):")
    print(f"~danceTagIDs = [{room.tags[0]}, {room.tags[1]}];")
    print("~danceSplit = false;")
    print(f"~danceCapturePath = {wav_sc};")
    print(f"{patch_sc}.load;")
    print('Wait until the IDE Post window says "Recording" and shows the WAV path.')
    try:
        answer = input("Type RECORDING only after you see that message (anything else cancels): ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer != "RECORDING":
        print("Controller not started. If the patch started recording, finalize it in the IDE "
              "with ~danceStopCapture.value; and wait for Finalized.")
        return 1

    command = [sys.executable, str(ROOT / "positions.py"), "--room", str(snapshot),
               "--capture-dir", str(take), "--osc-port", str(args.osc_port),
               "--state-url", args.state_url]
    if args.demo:
        command.append("--demo")
    print("Controller starting. Press Ctrl+C to stop the controller.", flush=True)
    try:
        returncode = subprocess.run(command, check=False).returncode
    except KeyboardInterrupt:
        returncode = 130
    except OSError as error:
        print(f"Controller failed to start: {error}", file=sys.stderr)
        returncode = 1
    finally:
        print("Let the last sounds decay, then in the IDE evaluate ~danceStopCapture.value; and wait for the "
              '"Finalized" message before quitting or closing the patch.')
        print("Only after Finalized, export the three mono files with:")
        print(shlex.join([sys.executable, str(ROOT / "export_mono.py"), str(take), "--finalized"]))
    return returncode


if __name__ == "__main__":
    sys.exit(main())
