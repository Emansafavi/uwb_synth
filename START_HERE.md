# Start the UWB immersion system

## Before first use

The launcher assumes the local anchor is connected to this Ubuntu host and both Pi computers are reachable over Tailscale. It starts `receiver_udp.py` on the host, runs the remote `serial_monitor.py` processes through SSH, starts the SuperCollider patch, then starts the position and interaction controller.

The default configuration maps Bob's Pi to `anchor_b` and Alice's Pi to `anchor_c`. Alice uses hardware slot `0`, Bob uses slot `1`, and the Ubuntu anchor uses slot `2`. All three currently use a starting bias of `250 mm`. Confirm the configured anchor slots and calibrate all three biases in the room before collecting participant sessions. Check `room.json` geometry and the two tag IDs too.

Install and check these local tools first:

- Python environment at `.venv/bin/python`, with `pyserial` installed for the local receiver.
- `tailscale`, `ssh`, `curl`, and SuperCollider's `sclang` on `PATH`.
- The Pi user must be able to run `python3 serial_monitor.py` in `~/echo/uwb_synth` and read its serial device.
- SSH public keys are recommended. If a Pi asks for its account password, enter it at the SSH prompt. Passwords are deliberately not saved in the script or logs.

## Start everything

From the project directory, run:

```bash
./start
```

The script starts the local USB receiver, connects to Bob and Alice over SSH to start their serial senders, then starts headless SuperCollider and the live controller. To hear the current patch without calibrated UWB tracking, run `./start demo` and listen from Ubuntu’s headphone jack. Demo mode generates synthetic positions and does not connect to the Pis or open the UWB devices. In live mode, the terminal shows each anchor/tag range and its age. Engine output appears live and is saved under `logs/YYYYMMDD-HHMMSS/`, with a `logs/latest` link to the current run. Press Ctrl+C to stop the processes started by the launcher.

For prompts to change the receiver address, serial device paths, anchor slots, bias values, SSH targets, OSC port, tag IDs, split headphone output, or capture directory, run:

```bash
./start verbose
```

Press Enter to keep any displayed default. Leave the capture path blank to disable recording. Set a fresh capture directory to write controller ticks there and a six-channel audio stem file alongside it. The capture directory must be new or empty. The prompt enables six-channel routing only. Configure the OS audio graph to connect output pairs 3–4 to the first participant and 5–6 to the second. Output pair 1–2 is the room mix.

## Monitor and troubleshoot

Open <http://127.0.0.1:8780> on Ubuntu for the UWB range dashboard. From another computer, run `ssh -L 8780:127.0.0.1:8780 dc@100.114.184.64` in a separate terminal, then open the same local link in its browser. The terminal prints `STALE` when an anchor/tag pair stops updating. Inspect `logs/latest/start.log`, `receiver.log`, `bob.log`, `alice.log`, `supercollider.log`, and `controller.log` for details.

The default SSH targets are `bob@100.89.211.121` and `alice@100.70.46.44`. If authentication asks for a password, provide it in the SSH terminal prompt. To avoid a prompt for every run, install public keys for the corresponding accounts. Confirm that each Pi's repository exists at `~/echo/uwb_synth`, and that its serial device is available to that user.

If the local device path differs, use verbose mode to enter its current `/dev/serial/by-id/...` path. Use verbose mode to change the Tailscale IP reported by `tailscale ip -4` if the Pis should send to another host interface.

## Audio and room checks

In the current stereo setup, listen from the Ubuntu computer's headphone jack. The launcher links SuperCollider's room mix to that analog output. Bluetooth headphones paired to the Bob and Alice Pis do not receive this patch's audio. Six-channel split mode also requires separate output pairs on an audio interface attached to Ubuntu.

Before starting, stop any older `echo-room` UWB reader on either Pi. Two readers sharing `/dev/ttyACM0` can interrupt the serial stream. `./start` now asks for each Pi account password in the foreground and reuses a temporary SSH connection while the sender runs.

The launcher starts SuperCollider headless with the default stereo output. Use verbose mode to request six output channels when both participant headphones are connected to the Ubuntu host, then verify the audio routing before putting on headphones. Test the live setup at low volume.

Before a study session, measure anchor positions and tag carry height in the same room coordinate frame used by `room.json`. Verify position error at known points, zone transitions, dropouts, proximity events, tag-to-headphone mapping, and capture alignment. See `README.md` for calibration and session capture details.

The current room geometry is Ubuntu `(0, 0)`, Alice `(0, 6)`, Bob `(8, 6)` metres. With the present corner placement, tag 0 directly beside Alice produced a poor fit (Ubuntu range about 1.4 m too long); moving it about 1 m into the room gave a stable fit. Tag 1 directly beside Ubuntu occasionally disappeared from Bob’s 10 m diagonal link. Keep tags clear of bodies and walls during checks. The controller now holds the last audible position for up to 0.35 s through short stale, skewed, or poor-fit frames; longer losses close the audio gate. Pair events still require fresh three-anchor fixes for both tags. These observations are provisional until measured heights and known-point calibration are recorded.
