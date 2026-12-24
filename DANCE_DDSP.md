# UWB Dance with trained DDSP sounds

The same installation as `./start`, with trained DDSP models that can take the
place of the original SuperCollider sounds. No existing file is changed: `./start`
and `dance.scd` behave as before.

## Set up once

1. Install the [nn.ar](https://github.com/elgiano/nn.ar) SuperCollider extension.
2. Copy the three model files into `dance-models/` next to `dance_ddsp.scd`
   (they are not in git), or point `UWB_DDSP_MODELS` at another folder.

| File | Stem | Replaces |
|---|---|---|
| `voice0.ts` | `voice0` | the voice of the first tag ID |
| `voice1.ts` | `voice1` | the voice of the second tag ID |
| `shared.ts` | `shared` | the pair bed, bell and gong (contact mode) |

A missing or unusable file, or a missing nn.ar, leaves that stem (or all stems)
original, with a message in the post window.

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
session; `UWB_DDSP_WINDOW=0` disables it. Closing it does not stop the sound.
Launched headless from the terminal, the choice is fixed at start.

Only the audible version of a stem runs. A switch crossfades after 0.2 s (to the
model, which restarts from a clean state) or 0.3 s (to the original).

## What differs from the original

- **Latency.** nn.ar adds about 20 ms at its default buffer of 512, plus 1.3 ms
  input hold and 0 to 10 ms until the next model frame. When some stems are
  original and others model, they are offset by this much.
- **Brightness and Space** sliders do nothing on model stems; the models have no
  such inputs. Master, room, stem level and bell/gong sliders work as before.
- A gong or reverb tail that is ringing at the moment of a switch does not carry
  over to the other version.
- The models are research results from synthetic training data. The voice models
  have not passed every planned check (some could not be tested), so compare them
  with the originals by ear before using them with participants.

## Recording

With `~danceCapturePath` set (a capture directory in `./start_ddsp verbose`),
stems stay original, the models are not loaded and switching is refused, so that
recordings never contain model sound.

## Audio period and CPU

The JACK or PipeWire period must not be larger than the nn.ar buffer. At a period
of 1024 with the buffer of 512, about half of the model audio drops out.
`start_ddsp` requests `PIPEWIRE_LATENCY=256/48000`. If the period cannot be
lowered (for example in the IDE), set `UWB_DDSP_BUFFER=1024` or `2048` before
starting SuperCollider; this adds latency. `start_ddsp` also limits libtorch to
one thread per model (`OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`); set the same
variables before starting the IDE.

## Not yet checked

Real speakers, real UWB sensors, PipeWire output and long sessions.
