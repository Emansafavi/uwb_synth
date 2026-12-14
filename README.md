# ECHO UWB Dance

This ECHO prototype explores generative immersion for two participants wearing headphones and carrying UWB tags. Three fixed anchors feed a tracking state machine. Each participant's position shapes their own sound, and their distance from each other changes the shared sound. The controller and audio patch can capture a session for later DDSP work.

Run the receiver, controller and SuperCollider on the same Ubuntu host. This repository's sender runs on each remote anchor's Pi. The receiver and serial senders require Python 3 and pyserial. The controller uses the Python standard library.

## Listen to the demo

1. On Ubuntu, open `dance.scd` in the SuperCollider IDE. Put the cursor inside the outer parentheses and evaluate the block with Ctrl+Enter. After boot, the control window opens. Test bell and Test gong check the audio.
2. In your prototype directory run `python3 positions.py --demo`. Two simulated tags cross the four zones and approach one another. Ctrl+C stops the demo and the voices fade. Run either the demo or the live process at a time.

## Start the anchors

1. Connect the local anchor to Ubuntu and run `python3 receiver_udp.py --bind UBUNTU_TAILSCALE_IP --device /dev/ttyACM0`. It reads `anchor_a` by USB, listens for the Pi senders on UDP port 18765 and serves the dashboard on localhost port 8780. Substitute the actual device and interface address.
2. On each Pi, run the sender with its measured calibration. For example, `python3 serial_monitor.py /dev/ttyACM0 --anchor anchor_b --anchor-slot 0 --bias-mm 250 --udp-host UBUNTU_TAILSCALE_IP`. Use `anchor_c` on the second Pi. Choose each device's configured slot and measured bias. The example slot and bias are starting points for setup.
3. Check `http://127.0.0.1:8780/api/state` on Ubuntu. Look for current readings from all three anchors for both actual tag IDs before starting the controller.

## Walk the room

1. Define one room corner as `(0, 0)`. Measure the usable room width along X and depth along Y. Measure the horizontal coordinates and height of each anchor from that frame, in meters. Fill in `room.json` with those measurements, the two observed UWB IDs in headphone order, and the expected height at which people carry the tags. The supplied geometry is an example. Keep the anchor labels consistent with the senders and keep the anchors fixed.
2. Run `python3 positions.py`. Check the reported XY positions against measured floor points with the tags worn as they will be during the session. A position fades if its three inputs are missing, stale, too far apart in receive time, or inconsistent with the room geometry. If the receiver shows all six ranges and a tag still has no position, compare each anchor's range with a measured distance and check the room coordinates. Receive-time skew reflects transport and receiver timing as well as range timing.
3. By default X and Y split the room into four zones. Low X and low Y select **Reed**, high X and low Y select **Pad**, low X and high Y select **Pulse**, and high X and high Y select **Glass**. Near a boundary the voices crossfade. The sounds share a C minor palette. The defaults start bells within 1.8 m of the other tag and strike the gong when crossing inside 0.75 m. Move back outside the respective threshold plus its hysteresis margin to reset it. These values and the zone blend width are in `room.json`.

## Route the audio

Use the default stereo room mix first. The panel adjusts master, room mix, both tag levels, bell/gong level, brightness and space. Test buttons play the shared strikes.

For discrete headphones, connect both to **Ubuntu** and use a JACK or PipeWire JACK graph with six SuperCollider output ports. Quit the SuperCollider audio server, set `~danceSplit = true;` and `~danceTagIDs = [0, 1];` in the IDE, and re-evaluate the patch. Use the same two IDs in the same order as `tag_ids` in `room.json`. Connect ports 1–2 to the room output if used, 3–4 to the first participant's headset and 5–6 to the second. Each headset carries its own voice plus the shared strikes. Check each pair in the routing graph before turning up the volumes. To return to stereo, quit the audio server and evaluate `~danceSplit = false;` before loading the patch again.

## Position and audio data

`/uwb/tag` carries tag ID, X and Y in meters, four zone gains and a live gate. `/uwb/motion` adds normalized X and Y and speed in m/s for a tracked tag. The patch maps X to stereo pan, Y to brightness and speed to modulation. `/uwb/pair` carries the proximity tier and inter-tag distance. `/uwb/strike` carries bell or gong events. `/uwb/sync` identifies the control tick. All are sent on localhost to the SuperCollider language's OSC port (default 57120). If the SuperCollider post window reports a different port, pass it via `python3 positions.py --osc-port PORT`.

## Capture for DDSP

For a step-by-step collaborator handout and the recording helper, see [Recording Echo for Eman](docs/RECORDING_FOR_EMAN.md). It describes exporting three mono, 48 kHz, 32-bit float WAVs from the finalized capture; the original six-channel WAV is retained.

Use a fresh directory per take under the Git-ignored `recordings/`. Select a take with `python3 positions.py --capture-dir recordings/TAKE` and add `--demo` for a synthetic rehearsal. The controller writes `session.json` with configuration and clock metadata, plus `ticks.jsonl` with the observations, tracking decisions and exact outgoing OSC for each control tick. Keep demo and participant recordings identifiable.

1. Create the take directory. Set `~danceCapturePath = "/absolute/path/to/recordings/TAKE/stems.wav";` and evaluate `dance.scd`. Wait for SuperCollider to report `Recording` before starting the controller. Leave monitor controls and test buttons alone during a take if the stems should reflect automated events only.
2. Stop the controller with Ctrl+C, let the last sounds decay, then evaluate `~danceStopCapture.value;` and wait for `Finalized`. The interleaved WAV contains the first tag, second tag and shared strikes in that order, each as a stereo pair. These are digital stems before the headphone and room monitor mix.
3. Join the tick sequence from `ticks.jsonl` with the `sequence` column in `stems.wav.sync.csv`. The sidecar's zero-based `frame` is the audio-server block at which the marker was handled. It gives an audio clock reference, with block resolution and OSC scheduling delay. Control smoothing and synth attack also affect when an audible change begins. Check marker coverage, channel order and matched events before using a take for training.

## Verify without hardware

Run `python3 -m unittest discover -s tests -v`. The audio test uses a private JACK dummy server with no device ports when SuperCollider and JACK tools are installed. For a live room check, measure known points across all four zones with both tags, observe how long tracking takes to return after dropout, and verify both physical headphone routes before collecting participant takes.
