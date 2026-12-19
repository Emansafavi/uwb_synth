#!/usr/bin/env python3
"""Run one verified, unattended scenario capture with the existing audio patch."""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario', type=Path, help='Scenario JSON path or filename in scenarios/')
    args = parser.parse_args()
    scenario = args.scenario if args.scenario.exists() else HERE / args.scenario
    if not scenario.is_file():
        parser.error(f'No such scenario: {args.scenario}')
    command = [sys.executable, str(HERE / 'batch_capture.py'), '--count', '1',
               '--scenario', str(scenario.resolve())]
    return subprocess.call(command)


if __name__ == '__main__':
    raise SystemExit(main())
