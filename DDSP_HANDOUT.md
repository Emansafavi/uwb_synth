# Trained sound models for uwb_synth

## What was done

We trained small neural (DDSP) models that imitate the sounds of your
`uwb_synth`. They run inside SuperCollider with nn.ar. The training data was
synthetic: recordings made from your synth with simulated participants.

This branch has one model: the **contact** sound that the two dancers make
together (pair bed, bell and gong). The two voice models did not pass our checks,
so they are not included.

Contents:

- `dance_ddsp.scd` and friends: the patch. It runs your `dance.scd` and adds the
  model next to the original sound. You can switch between them while it plays.
  None of your files are changed.
- `dance-models/shared.ts`: the model.
- `ddsp_player/`: a small stand-alone player for the same model.

Earlier we also pushed a listening package to your repository, on the branch
`contact-d-listening-20261223` (folder `contact_d_ddsp/listening/`). It asks
whether the models still sound and behave like your instrument.

## How to try it

You need SuperCollider, the [nn.ar](https://github.com/elgiano/nn.ar) extension,
and a 48 kHz audio device.

**The patch.** This branch, `ddsp-models`, is your `final-tuning` (commit
`811bca4`) plus our files. `main` does not have `dance_contact.scd`.

First commit or stash your own changes in `uwb_synth`.

```bash
git fetch origin
git switch ddsp-models
./start_ddsp demo      # Linux only, needs what ./start needs
```

In the SuperCollider IDE (any system): open `dance_ddsp.scd`, evaluate the block,
then run `python3 positions.py --demo` in a terminal.

The shared sound starts as the model. The two voices stay original. Switch:

```supercollider
~danceDDSP.(\shared, false);   // original
~danceDDSP.(\shared, true);    // model
```

`DANCE_DDSP.md` has all options. It also describes voice models; without
their files the voices just stay original.

**The player.** In `ddsp_player/`:

```bash
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 sclang live.scd
```

Then run `python3 positions.py --demo` from your folder.

**Run the player or the patch, not both.** Both use UDP port 57120.

**Systems.** We ran everything on Linux only. `./start` and `start_ddsp` are
Linux-only (PipeWire, Tailscale). On macOS, opening `dance_ddsp.scd` in the IDE
and running `python3 positions.py --demo` should work, but **we have not tested
it**.

## Measured, and not measured

All tests ran on a dummy audio device (no sound card), on a computer that was
busy with other work (load about 30 to 63 on 24 cores). Unless a row says
otherwise, we measured with all three models loaded and with the original
`shared.ts`. These results are from the earlier model (SHA-256 starts `11256256`),
not from the retrained test version now on this branch (see `DANCE_DDSP.md`).
"Real-time" means JACK with real-time scheduling.

| Test | Result for the earlier contact model |
|---|---|
| Live output against the same model run offline, real-time JACK, periods 128, 256, 1024 (12 recordings each) | Same to within rounding, no late blocks |
| The same without real-time scheduling | Late blocks in one of 32 recordings analysed (period 1024). Four more at period 128 were lost |
| 12.5 minutes without a break, real-time JACK, period 128 | No late blocks, no xruns. All three models used about 30 % of one core |
| 103 switches between model and original | No errors |
| Stop, close window, re-evaluate | The patch removes its own nodes and listeners |
| nn.ar missing, model missing or broken, model that never makes sound or starts late | The original sound keeps playing |
| `./start_ddsp demo` with the patch files, not real-time | Runs. Model for the shared sound, originals for the voices. 791 XRun log lines |
| Stand-alone player with `positions.py --demo`, not real-time | Makes sound and gongs. 681 XRun log lines |

`start_ddsp` was run with stand-ins for Tailscale and PipeWire.

Without real-time scheduling, period 128 had thousands of xruns (7,288 XRun log
lines) and the controls arrived late.

**Loudness shape over time.** We also compared the volume curve of the live model
with an offline render (correlation, at least 0.95 needed). Our first version of
this test **failed** on the voice models (0.942 and 0.948). It did not allow for
the normal timing jitter of control messages. We wrote a corrected version before
running it again. For the contact model:

- real-time, periods 128, 256, 1024: 12 of 12 recordings pass;
- not real-time, 1024: volume curve and level pass, but one recording fails the
  control timing check;
- not real-time, 256: the volume curve fails in 3 of 12 recordings, and one more
  fails the control timing check;
- not real-time, 128: it fails in all 8 recordings analysed.

**A limit you should know.** On a busy computer nn.ar can deliver a model buffer
late, with no message. This happened often with our two voice models (also with
real-time JACK at period 256), and in one recording with this contact model
(without real-time scheduling). In voice cases we checked, the output was late by
up to 768 samples (16 ms); 512 samples (11 ms) was also seen. We did not measure
the delay for the contact model. We have not judged how audible it is.

These tests compare the live model with the same model offline. They say nothing
about how close the model sounds to your original. That is for listening.

Not measured: real speakers, the real UWB sensors, PipeWire output, macOS,
Windows, sessions longer than about 13 minutes, and how it sounds to a listener
in the room.

## Known differences from the original

- **Latency.** The model adds about 41 ms (nn.ar buffer of 1024), plus 1.3 ms and
  0 to 10 ms until the next model step. `UWB_DDSP_BUFFER=512` gives about 20 ms
  for the buffer. We tested the patch at 1024 only.
- **Brightness and Space** sliders do nothing on the model.
- The model is **mono**, copied to both channels.
- With the model on, your patch still starts a gong synth for each strike. You do
  not hear it, but it uses some CPU. After switching back to the original you can
  hear the rest of a recent gong.
- The bell pulse runs freely, so it does not hit at the same instant as yours.
- A reverb or gong tail does not carry over when you switch.
- While you record stems (`~danceCapturePath`), everything stays original.
- At start, the model has to prove that it makes sound. If it does not within
  30 s, the original stays and the post window says so.

## The tool for training such models

We put our training steps together as a tool. It is public:
<https://github.com/buscon/interactive_ddsp/blob/main/third_party/polyddsp/docs/TOOL.md>.
That repository has no root licence yet. The tool is made for the sounds of
another instrument of ours (Sentire), not for `uwb_synth`. The contact model on
this branch was not made with it.

The four steps:

1. **Record.** A headless recorder plays a sound in SuperCollider with a
   simulated sensor and saves audio together with the control data. The default
   is 20 takes, about 25 minutes. A second script checks the takes.
2. **Train.** `ddsp_tool.py train`. It needs Linux, Python 3.12 and an NVIDIA
   card.
3. **Export.** `ddsp_tool.py export`, then `verify`, which compares the exported
   file with the Python model.
4. **Load.** `ddsp_tool.py install` copies the `.ts` file to the folder that the
   SuperCollider patch reads. nn.ar loads it.

To use it for `uwb_synth` we would need a description of each new sound (Python
code and a config file), a recorder for your control messages, and an exporter
for each new model. We have an exporter for the contact model, but it is not
published. The recorder, its launcher and its checking script are under
GPL-3.0-only.

## Open questions

1. `uwb_synth` has no licence file. Which licence is it under, and may we build
   on it?
2. The model and the patch are on this public branch. Tell us if you want them
   removed.
3. What should we exchange next?
4. Which data or recordings can you share?
