# UWB Dance with trained DDSP sounds

The same installation as `./start`, with trained DDSP models that can take the
place of the original SuperCollider sounds. No existing file is changed: `./start`
and `dance.scd` behave as before.

## Set up once

1. Install the [nn.ar](https://github.com/elgiano/nn.ar) SuperCollider extension.
2. `dance-models/shared.ts` is included. Copy any other model files you have into
   `dance-models/` (git ignores them), or point `UWB_DDSP_MODELS` at another folder.

| File | Stem | Replaces |
|---|---|---|
| `voice0.ts` | `voice0` | the voice of the first tag ID |
| `voice1.ts` | `voice1` | the voice of the second tag ID |
| `shared.ts` | `shared` | the pair bed, bell and gong (contact mode) |

`shared.ts` is a test version, retrained on 2026-12-29 (SHA-256 starts `899825d5`).
It fixes the bass notes: the earlier model (`11256256`) often played 82 Hz louder
than 69 Hz, which sounded like a change of pitch. Known fault: the lowest gong tone
(35 Hz) is 14 to 27 dB weaker than in the original in two recordings.

Each file is optional. A missing or unusable file, or a missing nn.ar, leaves that
stem (or all stems) original, with a message in the post window. Before the first
switch every model has to make sound once (silently, at start). A model that does
not within 30 s is removed and its stem stays original ("model did not start").

## Run

```bash
./start_ddsp demo     # like ./start demo
./start_ddsp          # like ./start
./start_ddsp verbose  # like ./start verbose
```

From the SuperCollider IDE, open `dance_ddsp.scd` and evaluate the block.

The patch always runs in contact mode with gong `D`, which the models were trained
on; `UWB_CONTACT_DUET` and `UWB_CONTACT_GONG` have no effect here. The server must
run at 48 kHz.

`dance_ddsp.scd` sets `~danceContact = true` and `~danceGongChoice = "D"` in your
SuperCollider session. To run the plain `dance.scd` afterwards in the same IDE
session, reset them first: `~danceContact = nil; ~danceGongChoice = nil;`.

**The two dancer voices start silent**, so you hear only the contact sound. They are
separate sounds that change note as people move. To hear them, raise "Tag 0 level"
and "Tag 1 level" in the "UWB Dance" window (`dance.scd` starts them at 0.72). Without
that window they stay silent. Recordings with `~danceCapturePath` are not affected.

## Switch sounds

**At start, every stem that has a model plays the model.** To start differently,
set `UWB_DDSP_START` (`all`, `none`, or a list such as `shared` or
`voice0,voice1`), or in the IDE `~danceDDSPStart = \none;` or `[\shared]`.

While running:

```supercollider
~danceDDSP.(\all, false);    // everything original
~danceDDSP.(\shared, true);  // shared stem from the model
~danceDDSP.(\voice0, true);  // also \voice1, \all
```

The post window then lists which stems are model and which original. A small
window has one toggle per stem. It follows `~danceGUI` in the IDE (override:
`~danceDDSPWindow = true/false`). `start_ddsp` opens it when there is a desktop
session; `UWB_DDSP_WINDOW=0` disables it (read by `start_ddsp` only; in the IDE
use `~danceDDSPWindow = false`). Closing it does not stop the sound.
Launched headless from the terminal, the choice is fixed at start.

Only the audible version of a stem runs. A switch crossfades after 0.2 s (to the
model, which restarts from a clean state) or 0.3 s (to the original).

## What differs from the original

- **Latency.** nn.ar adds about 41 ms at its default buffer of 1024, plus 1.3 ms
  input hold and 0 to 10 ms until the next model frame. When some stems are
  original and others model, they are offset by this much.
- **Brightness and Space** sliders do nothing on model stems; the models have no
  such inputs. Master, room, stem level and bell/gong sliders work as before.
- A reverb tail that is ringing at the moment of a switch does not carry over to
  the other version.
- Shared stem as model: `dance.scd` still starts its own `danceContactGong` synth
  for every strike. Only the pair synth is paused, so these gongs are not heard but
  use CPU. After switching from model to original, the rest of a recent original
  gong is audible.
- The models are research results from synthetic training data. The voice models
  have not passed every planned check (some could not be tested), so compare them
  with the originals by ear before using them with participants.

## Recording

With `~danceCapturePath` set (a capture directory in `./start_ddsp verbose`),
stems stay original, the models are not loaded and switching is refused, so that
recordings never contain model sound.

## Audio period and CPU

The JACK or PipeWire period must not be larger than the nn.ar buffer (default
1024), or parts of the model audio drop out. For less latency, set
`UWB_DDSP_BUFFER=512` (about 20 ms) before starting, and use a period of 512 or
less. `start_ddsp` limits libtorch to one thread per model
(`OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`); set the same variables before
starting the IDE (`dance_ddsp.scd` sets them too, which counts if the server is
not running yet).

Even with a suitable period, nn.ar can deliver a model buffer late on a busy
computer. There is no message. The model output is then delayed by some blocks of
64 samples, and from there on differs from an offline render. In tests on a loaded
computer this happened to the voice models several times, and to the shared model
only without real-time scheduling. We have not judged how audible it is. Use
real-time scheduling for JACK or PipeWire.

## Sentire's forestPad as the contact sound

`dance_sentire.scd` runs the same installation, but Sentire's forestPad model
replaces the pair bed, bell and gong. The two dancer voices stay original.

1. The model is not in this repository. Copy `forestPad.ts` into `dance-models/`,
   or set `~danceSentireModel = "/path/forestPad.ts";` (or `UWB_SENTIRE_MODEL`).
2. Open `dance_sentire.scd` in the IDE and evaluate the block (`start_ddsp` does
   not run this file).
3. Start the positions in a terminal: `python3 positions.py --demo`, or
   `python3 positions.py --walks` for about 12 minutes of simulated walks with
   meetings, which then repeat without a jump. For the real
   sensors, start the receiver and the anchor senders first (`start` shows how),
   then run `python3 positions.py`.

```supercollider
~danceSentire.(false);  // the original contact sound
~danceSentire.(true);   // forestPad (the start state)
```

The sound grows as the dancers approach, from 3 m on. A touch starts at 0.70 m and
ends at 0.80 m. The note stays the same (210 Hz); Sentire itself plays a new note at
every touch. If the distance is lost, even briefly, the touch ends and the sound dies
away. If the dancers are at 0.70 m or closer when it returns, a new touch starts.
If the model cannot run, the original keeps playing and the post window gives the
reason.

Run either this file or `dance_ddsp.scd`; evaluating one replaces the other. This
file is not tested with real sensors or on macOS.

## Live plot of the control signals

`dance_sentire.scd` and `dance_ddsp.scd` open this window when they start. If you
closed it, evaluate `dance_plot.scd` or the patch again. It does not open with
`~danceGUI = false`; for `dance_ddsp.scd`, `~danceDDSPWindow` decides if it is set.
The window shows the last 20 s of the OSC
streams and, below them, the three inputs that forestPad or the `shared` model
really receives. The inputs of `voice0` and `voice1` are not shown. While a model
is switched off, its panels empty. The plot changes no sound and stays open after
Cmd-Period. For a longer view, set `~dancePlotSeconds = 40;` before evaluating.

The sliders at the top of the window replace `positions.py` for tests. Stop
`positions.py`, then switch on "Send slider values". They set the distance, and the
position and speed of each tag. "Signal" simulates a lost tag. The values are
independent: moving a tag does not change the distance. `/uwb/strike` and
`/uwb/sync` are not sent.

## Not yet checked

Real speakers, real UWB sensors, PipeWire output, macOS and sessions longer than
about 13 minutes.
