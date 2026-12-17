# Echo UWB recordings: practical handoff for Eman

## The short version

The next step is to record the **existing Echo sound system** while two people move with UWB tags, keeping its separate sound stems together with tracking and timing logs. Start with a synthetic demo and one short real test, check them, and only then collect a set of longer real takes. The workflow and room setup still need checking on site.

The DDSP work so far is a **synthetic feasibility pilot**, not a model validated on real dancers. Echo is the tracking and sound system; the separate Interactive DDSP project is the trainer used for the pilot. The shared bell/gong modelling proposal is only a design, not an implemented Sentire integration.

## Before anyone moves

- Agree consent, use and secure sharing of recordings; use anonymous take IDs, not names. Clear the floor, secure cables and tags, and choose movements and partner distances that are safe for the room. No one needs to move quickly or approach closely if unsafe.
- On the Ubuntu host, follow `START_HERE.md` and the anchor startup and audio routing sections in `README.md`. Measure the room, configure `room.json` and tag IDs, and check known positions and fresh ranges from all three anchors for both tags at <http://127.0.0.1:8780>. Check zone transitions, dropouts and proximity responses.
- Start the receiver and both Pi senders separately for real tracking. Do **not** run `./start` alongside the recording helper: it launches another controller and patch.
- Set the audio device and SuperCollider server to 48 kHz. Before booting, evaluate `s.options.sampleRate = 48000;` in the SuperCollider IDE; after boot, verify `s.sampleRate.postln;` reports 48000. Check monitoring at low volume. The helper uses a stereo room mix; Pi Bluetooth headsets are not patch outputs. Separate headphones need suitable host outputs and verified split routing; see `RECORDING_FOR_EMAN.md`.
- Allow disk space and keep a note of room/anchor configuration, firmware, tag order, patch version and any changes. Decide who is responsible for preserving the originals and transferring them.

## Make a take

Run these examples from the repository root. Each name must be new; never overwrite a take.

1. First test without UWB hardware:

   ```sh
   python3 record_take.py recordings/demo_001 --demo
   ```

   This is **synthetic movement**, not a real recording. For the later live test, with receiver and senders already running, use:

   ```sh
   python3 record_take.py recordings/live_001
   ```

2. In the SuperCollider IDE, evaluate `NetAddr.langPort.postln;` and compare it with the port printed by the helper. If different, cancel and retry with a new take name and the matching `--osc-port PORT`. Copy the helper's printed setup lines into the IDE and evaluate them **together**. Wait for `Recording` and the correct path in the Post window. Verify the actual sample rate is 48000.
3. Only then type `RECORDING` in the terminal and press Enter. Check the sounds and tag status respond. For a live take, check they follow the actual tags.
4. To stop, press Ctrl+C in the terminal; allow the sound to decay. In the IDE evaluate `~danceStopCapture.value;` and wait for **`Finalized`** before quitting or starting another take. The helper does not finalize the WAV for you.
5. After `Finalized`, run the export command printed by the helper. For example:

   ```sh
   python3 export_mono.py recordings/live_001 --finalized
   ```

   The flag is your confirmation, not an automatic check of the IDE. If interrupted or anything fails, finalize any started capture, mark it incomplete, keep it for troubleshooting, and use a new name next time.

During capture keep brightness and space settings unchanged; avoid manual test-bell/gong buttons because those presses are not recorded as controller events. Leave lead-in and decay time. Note glitches and tracking loss rather than trying to hide them.

## What to collect after the live test works

Suggested plan, not a completed collection: 20 takes of roughly 60–120 seconds, ideally 40, across at least two days; plus a few 20–30 second stillness and perimeter checks. Cover slow walking, standing still and stop–go, direction changes, circles, different floor regions and, where safe, approaching and separating. Include free two-person interaction and useful single-tag takes. Record which sections and tag order each take contains. Below roughly 20 minutes, treat conclusions as feasibility only.

Consider an independent start/end timing reference on selected takes, but **agree its capture method first**: the current files are digital synth stems, not a microphone recording, and a physical clap will not automatically appear in them. The current diagnostic does not automatically detect claps or measure their onset. Do not use manual test buttons as an unlogged reference.

## After every take: check and keep together

The complete directory should contain:

| File | Purpose |
|---|---|
| `stems.wav` | Untouched six-channel, 24-bit original: tag 1 stereo, tag 2 stereo, shared bell/gong stereo |
| `tag_1_mono.wav`, `tag_2_mono.wav`, `shared_mono.wav` | Three 48 kHz float32 mono exports, each stereo pair averaged without normalization |
| `stems.wav.sync.csv` | Audio-server frame references for control ticks |
| `ticks.jsonl` | Tracking decisions and submitted OSC messages |
| `session.json`, `room.json` | Session metadata and room snapshot |

Open the original and confirm six channels and a sensible duration. Open all three mono files, confirm equal duration and 48 kHz, and listen for expected sounds, glitches and clipping. Compare mono with the original stereo pairs: averaging can change level or cancel parts of the sound. These digital stems are taken **before monitor levels and limiters** and are not exactly what listeners hear. Confirm the tick log has data and the sync CSV has a start row and tick rows. If something is missing, unfinalized or suspicious, mark the take incomplete; do not overwrite it.

Keep a short anonymous note with date, take ID, demo/live, room calibration, tag order, approximate duration, movements, settings and glitches. Record the code revision and configuration where possible. The expansion plan also requests raw range frames and dropout statistics; confirm how to capture those separately, since the take helper does not promise a separate raw-range archive. Do not assume hashes, firmware records or participant notes are automatically collected.

Share complete take directories and notes securely with Marcello, subject to consent. `recordings/` is Git-ignored: audio, datasets, model checkpoints and listening renders are **not included or backed up by the repository**. Arrange a separate transfer and backup; do not commit participant data or large recordings.

## Timing and event checks: what the logs can and cannot tell us

The sync markers relate control tick sequences to audio-server blocks. They are useful for joining the logs to the audio, but OSC delivery, scheduling, block timing, synthesis smoothing and sound attack mean they do **not** establish sample-accurate audible onset. Inspect marker coverage and gaps and compare with the audio; agree an acceptable lag/dropout tolerance before accepting real takes.

The report-only `scripts/echo_alignment_diagnostic.py` reads a **converted paired dataset**, not the original take directory; it compares control curves and audio envelopes and produces a report, plots and short clips without shifting data. Its 10 ms lag grid and correlation method are not an onset measurement. A broad or weak correlation can make lag unidentifiable; that means **unknown**, not aligned or misaligned. The synthetic pilot's lag was not identifiable and no correction was applied. See `ECHO_ALIGNMENT_DIAGNOSTIC.md` for the method. Run technical checks on every real take, but review unidentifiable results rather than treating a script result as automatic acceptance.

The tick log records a bell/gong strike **sent** by the controller. It does not record whether SuperCollider **accepted** it: a message can be lost, arrive before the patch is ready, or be rejected by the live/freshness checks. Listen and inspect the shared stem against logged events; an unmatched event needs investigation, not an assumption. Manual test strikes are not logged. Better acceptance/rejection and gate logging is proposed in `ECHO_SHARED_EVENTS_DESIGN.md`, but is not implemented.

## From recordings to a useful dataset

Keep the original takes unchanged. Before training, agree and document whole-take train/validation splits, reserving at least 20–25% of takes and, when possible, an entire session or pairing. Do not split pieces of one take between sets. Hold out real takes from all synthetic training and agree evaluation and model-selection rules in advance.

`scripts/prepare_echo_pilot.py` prepares a **tag-1 voice pilot**, not the shared event model. It joins submitted control messages with markers, selects the longest valid active span, crops a separate mono file and creates 100 Hz controls. Missing messages, inactive tracking or long marker gaps may shorten or split a take; inspect its alignment manifest and exclusions. Conversion does not prove timing is correct. The converter requires an Interactive DDSP checkout at the path hard-coded in the script and a suitable environment; its import workaround does not by itself establish training readiness. See `ECHO_PILOT_CONVERTER.md` for the verified command and requirements.

For comparison, plan synthetic-only, real-only and synthetic pretraining followed by real fine-tuning, evaluated on the same held-out real takes. The synthetic expansion provides varied clean trajectories for pipeline development, but lacks real UWB noise, dropouts, body shadowing and human movement; it cannot substitute for real recordings.

## What the DDSP pilot actually showed

On one held-out **synthetic** validation take, matching controls gave lower spectral loss than constant, shuffled or donor controls. The same take was reused for checkpoint selection and comparisons, so it is not an independent test. A fixed control-to-pitch path also changes when controls change: the result demonstrates sensitivity of the **whole system**, not learned control dependence by itself. It says nothing conclusive about real dancers, new movement, bells/gongs or real-time performance. CPU and GPU scores also differed for reasons not fully resolved.

Marcello listened to the local renders and reported that the prediction sounded very different from its target. The low loss therefore does not establish a perceptually faithful reconstruction. The renders use separately rendered chunks whose state and phase restart; joins may be audible, and levels differ. Compare prediction and target at a safe level without assuming equal loudness. The shared bell/gong was not trained in this pilot; its separate modelling approach and event representation remain proposals. See `ECHO_LONG_PILOT_REPORT.md` for the results and limitations.

## Decisions to make together

1. Who checks room calibration, monitoring, safety, consent and secure backup on site? How will any raw range frames be captured?
2. What independent timing reference can actually be recorded alongside these digital stems, and what dropout, clipping and timing tolerances justify accepting a take?
3. Which whole session or pairing will be held out before training, and who will review conversion exclusions and listening quality?
4. Should the shared bell/gong remain rule-based or become a separate learned sound? If learned, is the aim to reproduce the current fixed sound or create gesture-dependent timbre? How should accepted events and gate changes be logged?
5. What real-time system and interface are actually desired? The current pilot and event design do not demonstrate deployment or a Sentire integration.

Further detail: `RECORDING_FOR_EMAN.md`, `ECHO_DATA_EXPANSION.md`, `ECHO_PILOT_CONVERTER.md`, `ECHO_ALIGNMENT_DIAGNOSTIC.md`, `ECHO_SHARED_EVENTS_DESIGN.md`, and `ECHO_LONG_PILOT_REPORT.md`.
