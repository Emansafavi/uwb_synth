# Contact D pilot: listening guide

These are development-validation examples from a one-epoch experimental model,
not independent test results. Each pair is mono, 48 kHz, and 20 seconds. The
target files are unchanged recordings; synth files are unnormalized float WAVs.

## Compare

Start playback quietly. Import each target/synth pair into a DAW at the same
start time, without time stretching, limiting, compression, or automatic
normalization. First listen at the original gains to judge level accuracy.
Then, for an approximate whole-file RMS-matched comparison, attenuate only
the target by the amount below; leave the synth unchanged. This is not
perceptual loudness matching, and differences in dynamics remain meaningful.

| Curve | Family | Target gain for RMS comparison |
|---|---|---:|
| 019 | swerve | -7.62 dB |
| 022 | two_stops | -8.77 dB |
| 033 | entry_diagonal | -8.16 dB |
| 037 | exit_diagonal | -9.37 dB |
| 053 | repeat_diagonal | -9.02 dB |

Files are named `contactD_curve_NNN_target.wav` and
`contactD_curve_NNN_synth.wav`. Keep the originals unmodified.

## What to notice

- Are attacks recognizable, and do they occur at the same times as the target?
- Are there missing or unexpected strikes? Do the ongoing textures and
  their dynamics respond similarly?
- Are attacks softened, or are tails, pitch, noise, and timbre noticeably
  different? Note the curve and approximate time for each observation.
- Compare at original gain as well as the suggested matched gain.

Curve 019 contains a tracking-loss interval before a strike, not during an
existing gong tail. These examples cannot establish preservation of a gong
tail during tracking loss. The target is a mixture, so its envelope does not
isolate gong decay. Curves 037 and 038 have end-of-take tail truncation; only
037 is included here.

The model was trained for only one epoch. These are selected development
examples; they do not establish fidelity, generalization, or robust
interaction learning. No listening evaluation has yet been performed by the
assistant. See `manifest.json` for hashes, checkpoint, and render details.
