# Stand-alone player for the contact model

Plays `../dance-models/shared.ts` from the pair distance that
`positions.py` sends. It plays only the shared sound (pair bed, bell and gong),
not the two voices.

## Needs

- SuperCollider with the [nn.ar](https://github.com/elgiano/nn.ar) extension.
- A 48 kHz audio device.

## Run

In a terminal, in this folder:

```bash
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 sclang live.scd
```

Or open `live.scd` in the SuperCollider IDE and evaluate the block.

Then send positions, from your `uwb_synth` folder:

```bash
python3 positions.py --demo
```

The model needs `/uwb/pair` on UDP port 57120, from this computer (127.0.0.1).

**Do not run it together with `dance.scd` or `dance_ddsp.scd`.** They use the
same port.

## Controls

- `~contactNode.set(\t_reset, 1)` restarts the model.
- `~contactNode.set(\gain, 0.5)` sets the level.
- `CONTACT_D_BUFFER` sets the nn.ar buffer (default 512). Use a power of two,
  not smaller than the server block size. The audio period must not be larger.
- `CONTACT_D_MODEL` or `~contactModel` names another model file.

## Limits

- Tested on Linux only.
- Output is mono on both channels, clipped at full scale, without a limiter.
- The model was trained on synthetic takes only.
