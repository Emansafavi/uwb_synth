# Unattended scenario capture

`generate_unique.py` produces 30 deterministic, distinct two-tag interactions: five variants each of approach/depart, diagonal crossing, curved orbit, follow/pass, zone sweep, and pause/meet. Every path is 20 seconds at 20 Hz. Both tags stay within the room, approach within 0.75 m, separate by more than 2.5 m, and move below 3 m/s. The generator records seed, family, variant, trajectory SHA-256, and movement metrics in each JSON file.

From the repository root, generate and capture the 10-minute batch:

```bash
.venv/bin/python scenarios/batch_capture.py --generate-unique --count 30
```

The command writes a new timestamped root under `recordings/`, including the exact generated JSON files in `scenario_sources/`. Each session has a six-channel 24-bit PCM `stems.wav` (three stereo stems), `ticks.jsonl`, `stems.wav.sync.csv`, process logs, and `run_metadata.json`. The archive contains `manifest.json` and `REPORT.md`. The batch stops at the first failed validation, retaining its evidence.

To capture one scenario from a JSON file instead:

```bash
.venv/bin/python scenarios/run_simulation.py scenario_1.json
```

The replay generates synthetic anchor ranges for the existing estimator and sends its OSC controls to the existing SuperCollider patch. It does not use UWB hardware or Pi computers. The source points are replayed in file order over their declared duration. The old JSON files have nonmonotonic timestamps in places, so those timestamps are ignored. These recordings are simulation data and need a listening review before use for training.

## Listening to the captures

`preview.wav` is a stereo mix of both participant stems and the shared strike stem. Use it for ordinary playback. `stems.wav` remains the six-channel source file (tag 0 left/right, tag 1 left/right, shared strikes left/right); many stereo players expose only its first two channels, which hides tag 1 and the pair events. Horizontal position now selects notes from an eight-degree scale, while vertical position changes timbre and movement speed changes expression. The generated families vary close-approach timing, and curved-orbit and zone-sweep paths make two close passes.
