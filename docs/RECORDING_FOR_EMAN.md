# Recording Echo for the Interactive DDSP collaboration

This guide is for making a **pilot recording of the existing Echo sonification**, together with the tracking and timing information Marcello will need. Record a short demo first, then check a live take before collecting longer sessions. The room setup and this recording workflow still need an on-site check.

## What is recorded?

The recorder first writes a six-channel, 24-bit PCM digital WAV: channels 1–2 are the first tag's voice, 3–4 are the second tag's voice, and 5–6 are the shared bell/gong. After finalization, each stereo pair is averaged to make **three separate mono, 48 kHz, 32-bit floating-point WAVs**: one per tag and one for the shared events. All start at the same sample and have the same duration as the original. Keep the six-channel original as well.

These are stems **before the monitor levels and limiters**, not a recording of exactly what each person hears. The voices include panning and reverb; averaging removes stereo position and may change level or cause phase cancellation, so listen to the mono files.

The take also contains controller data, room configuration and timing markers. Keep all files together; audio alone is not enough. This records raw material, not a model or a trainer-ready dataset.

## Before recording

- On the Ubuntu computer, install SuperCollider and the Python dependencies described in `START_HERE.md`. Keep enough free disk space. Open a terminal in this repository.
- Set the audio system and SuperCollider server to **48 kHz** before recording. Before the server is booted, evaluate `s.options.sampleRate = 48000;` in the IDE; the audio device or JACK/PipeWire configuration must also support 48 kHz. If the server is already running, restart it after setting the rate. Check the actual rate once it has booted; the exporter rejects other rates rather than silently changing the timing.
- For a demo, no UWB hardware is needed. Demo positions are synthetic: label them as such.
- For live recording, first start the Ubuntu receiver and both Pi senders **without starting another controller or another copy of `dance.scd`**. The manual commands and dashboard are in `README.md`, “Start the anchors”. Do not run `./start` in parallel: it starts its own controller and SuperCollider instance.
- Check the dashboard at <http://127.0.0.1:8780> for fresh ranges from all three anchors for both tags. Measure and configure the room and tag IDs in `room.json`, then verify positions at known points, zone changes, dropouts and proximity events.
- Check the SuperCollider output routing at low volume. The helper uses the stereo room mix. For separate headphones, both headphones must be connected to the Ubuntu host through suitable output pairs; the Pi Bluetooth headsets are not outputs of this patch. Split routing requires changing the printed `~danceSplit` setting to `true` before evaluating it, and checking the routes in `README.md`, “Route the audio”.

## Start and stop a take

1. In a terminal at the repository root, start a demo take with a **new** name:

   ```bash
   python3 record_take.py recordings/demo_001 --demo
   ```

   For live tracking, use a different new name and omit `--demo`:

   ```bash
   python3 record_take.py recordings/live_001
   ```

   The helper creates the directory, copies the room settings and prints SuperCollider setup lines. It will not reuse an existing directory. Live mode assumes the receiver and senders are already running.

2. Open the SuperCollider IDE. Verify `NetAddr.langPort` matches the port printed by the helper (evaluate `NetAddr.langPort.postln;` in the IDE). If it differs, cancel the helper and start again with a **new** take name and `--osc-port PORT`.
3. Copy the printed setup lines into the IDE, select all of them and evaluate them together with Ctrl+Enter. They select the matching tag IDs, the take's WAV path and the patch. Wait until the Post window shows **`Recording`** and the path. Evaluate `s.sampleRate.postln;` and check that it reports 48000. If recording did not start or the actual rate is not 48000, do not continue; finalize any started recording, fix the audio setup and begin a new take.
4. In the terminal, type `RECORDING` and press Enter. The helper starts the controller. Check that the tag status and sound are responding; in live mode, tracking should reflect the real tags.
5. To stop, press Ctrl+C in the terminal. Let the last sounds decay. In the IDE evaluate `~danceStopCapture.value;` and **wait for `Finalized`** before closing the window, quitting SuperCollider or starting another take. The helper prints this instruction but does not finalize the WAV itself.
6. Only after seeing `Finalized`, run the mono export command printed by the helper. For example, for the demo take above:

   ```bash
   python3 export_mono.py recordings/demo_001 --finalized
   ```

   Replace the directory with the one for your take. The `--finalized` flag is your confirmation that SuperCollider has closed the recording; the exporter cannot verify the IDE message. It preserves `stems.wav` and will not overwrite existing mono files. If export fails, keep the original take and report the error.

If you cancel or the controller fails after audio has started, still finalize in the IDE and mark the take incomplete. Use a new directory for the next attempt; never overwrite a take. The helper does not itself verify the `Recording` or `Finalized` messages, the hardware, or alignment.

## During the take

- Leave the SuperCollider brightness and space controls unchanged: they affect the recorded voice stems. Avoid the test-bell and test-gong buttons; manual button presses are not recorded as controller events. Avoid changing monitor controls too, so listening conditions remain consistent.
- For an initial live pilot, move through all four zones and across their boundaries, vary speed, and include some stationary periods. Include approaches and separations to exercise shared events, if safe in the room. Make separate takes with different paths and speeds. Mark dropouts or unusual events in notes.
- Record enough lead-in and tail for checking alignment and natural decay. Do not speak or include personal identifiers in filenames or notes; agree consent and sharing arrangements before recording people.

## Check and share

For each completed take, keep the full directory:

| File | Contents |
|---|---|
| `stems.wav` | Six-channel, 24-bit digital stems |
| `tag_1_mono.wav` | Mono mix of first tag stereo pair |
| `tag_2_mono.wav` | Mono mix of second tag stereo pair |
| `shared_mono.wav` | Mono mix of shared bell/gong stereo pair |
| `stems.wav.sync.csv` | Audio-frame references for control tick sequences |
| `ticks.jsonl` | Tracking decisions and outgoing control messages |
| `session.json` | Room settings, mode and clock metadata |
| `room.json` | Snapshot of the room configuration used for this take |

Confirm that the original WAV opens, has six channels and a sensible duration; confirm the three mono files are 48 kHz, 32-bit floating-point WAVs, open, have the same duration, and sound as expected, including shared events when expected. Check for phase cancellation by comparing with the original stereo pairs. Confirm `ticks.jsonl` contains data and the sync CSV contains a start row and tick rows. Tick references are at audio-server block resolution, not guaranteed exact audible onset: marker coverage and alignment still need a later technical check. If anything is missing or the WAV was not finalized, mark the take as incomplete and keep it for troubleshooting rather than overwriting it.

Add a short note with the date, take ID, demo/live, room and calibration version, tag order, approximate duration, movements, any unusual events or dropped tracking, and any changed patch settings. Share the entire take directory and the note with Marcello using an agreed secure transfer method. Do not commit recordings or participant data to Git.
