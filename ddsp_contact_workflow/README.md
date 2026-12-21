# Contact D: causal paired DDSP pilot

This is an experimental reconstruction baseline. A passing proof checks data,
forward synthesis, gradients and validation replay. It establishes neither
musical fidelity nor successful optimization. Keep D1 test sealed.

## Reproduce the compatibility check

Run from the UWB checkout with Python 3.10+ and NumPy and PyTorch installed.
CPU proof tested with Python 3.10.20, NumPy 2.2.6 and Torch 2.12.1 on arm64.
The local interactive_ddsp `.venv` lacked torch during inspection.

```sh
export CONTACT_RECORDINGS="$HOME/Downloads/tubcloud-QNycTAKdmWNFWLF/extracted/Marcello"
export CONTACT_DDSP="$HOME/Documents/Bamberg/interactive_ddsp"
python3 -B -m unittest discover -s tests -p test_ddsp_contact_workflow.py -v
```

Both variables enable the temporary end-to-end proof test. With `CONTACT_DDSP`
set, a separate test runs one optimizer step on generated arrays, saves and
reloads both checkpoints, checks replay and simulates a failed write. This
test never opens a recording. To keep evidence for independent review,
use a fresh absolute output path outside any checkout and recording tree.
Its parent must exist. Choose the intended epoch budget before proof; one
epoch below is an example for checking the pipeline.

```sh
work=$(mktemp -d)
work=$(cd "$work" && pwd -P)
contact() {
  python3 -B ddsp_contact_workflow/contact.py "$@" \
    --recordings "$CONTACT_RECORDINGS" --ddsp "$CONTACT_DDSP" \
    --epochs 1 --device cpu
}
contact proof --out "$work/check"
```

Inspect `splits.json`, `paired/index.json`, `contract.json` and `proof.json`.
Proof computes gradients on the first full training example without an
optimizer, and checks that two validation passes give identical scores.
No weights are saved. It exits on mismatches; discard incomplete output and
choose a new path. Keep a copy of evidence outside temporary storage if needed.
Each run stages about 94 MB plus model working memory.

**Only after independent review of the implementation, budget and proof,
and explicit authorization to train**, the separate invocation is:

```sh
contact train --proof "$work/check/proof.json" --reviewed --out "$work/run"
```

`--reviewed` is a human attestation. Pass a canonical absolute path to a
regular `proof.json` (≤64 KiB, no symlinks or extra hard links), outside
the supplied recordings and DDSP roots and Git checkouts. Use trusted
local directories without concurrent writers. The checks cannot detect a
forged report or protect against concurrent path replacement.
The proof file is checked for matching
script, module and collection hashes, runtime, device and budget; it is not
an authenticated approval. Each invocation verifies inputs again and creates
a new dataset. CUDA is unverified; set `CUBLAS_WORKSPACE_CONFIG=:4096:8`
before starting Python if trying CUDA, and rerun proof for that device.
Unsupported deterministic operations should fail. Cross-platform bitwise
reproducibility is not assumed.

## Data boundary

* The pinned `SHA256SUMS` files authenticate the expected bytes of each
  collection's `manifest.json` and each selected alignment manifest, NPZ
  and mono WAV. Only `take`, `family` and `split` from the collection
  inventory survive selection. `take.json` lacks split. D1 train 001–018,
  val 019–024; 025–030 are excluded **before opening take files**.
  D2 val 033–034, 037–038, 053–054; remaining IDs 031–054 train.
  Both collections share a family-to-split registry, including D1 test
  families from the root inventory. The registry is checked before any take
  payload is opened. D2 has related routes across splits, so validation
  cannot demonstrate independent-performance generalization.
* The upstream loader scans NPZ files before filtering and accepts stale
  `index.json` by folder count. It sees only a new projected root containing
  36 training and 12 validation takes. The wrapper checks every loaded take.
  It never passes a recording root to that loader.
* Verify names and order in both manifest and NPZ. Project columns 0 and 2
  only: `proximity = 1 - distance_m/10` for valid readings in [0,10] m,
  else zero for missing tracking, with separate binary `valid`. Preserve
  the 20 Hz observation held for five frames at 100 Hz. `valid_mask` is
  alignment coverage. Require full coverage and retain all audio including
  tails during tracking loss. Copy aligned mono PCM16 unchanged (48 kHz,
  960000 samples); no extra delay, smoothing, per-take scaling or events.

## Model and evaluation

The wrapper loads only hash-pinned `engine_ddsp/paired_data.py` and `synth.py`
from interactive_ddsp (inspected at `abf69757bd552619e8c66cf11ab1c02e98316a88`).
The package initializer imports missing `model` and `data` modules. The stock
trainer passes all source channels; its `n_controls` setting does not project
them. Its generic decoder derives pseudo-pitch from the channel mean and its
default random chunks reset history. Neither stock trainer nor generic
decoder is used here.

The custom pilot receives only `[proximity, valid]`. A 96-unit unidirectional
GRU predicts amplitude and tuning for 24 independent continuous-phase
sinusoids around log-spaced centres (20–12000 Hz), plus 65 noise bands.
Each centre scales by `exp(0.24 * tanh(tuning))`, giving overlapping
ranges down to about 15.7 Hz without supplying instrument pitches.
Oscillator phase integrates the entire frequency history. Frequency is held
for 480 samples; amplitude ramps from the preceding prediction (initially
zero) to the current one. A step reaches half amplitude after 5 ms and
the requested value at the next 10 ms boundary. This causal smoothing can
soften attacks. The target audio and control timestamps are unchanged.

The pilot converts 65 real magnitudes to a contiguous 128-tap FIR by inverse
FFT, centring and applying a periodic Hann window. Its centre delay is
64 samples (1.33 ms). The upstream impulse helper rolls half the filter to
the far end of a padded block, so the pilot bypasses that helper. It uses
the pinned linear `fft_convolve` with 127 preceding white-noise samples
(zero history at take start), discarding the history portion of the output.
For each block it crossfades previous and current filter outputs on the same
excitation over 10 ms. The initial block uses the first filter throughout.
This smooths coefficient changes and adds computation and response lag.
The low-pass spectrum and block-boundary tests check this implementation;
arbitrary learned band shapes still have finite frequency resolution.

No sound ID, family, time, event labels, synth state or target-derived
features enter the model. The only objective is the sum of mean absolute
magnitude and log-magnitude STFT differences at six scales, 75% overlap.
Each pass starts from zero state at the beginning of a 20 s take.

Training would shuffle 36 full takes once per epoch, batch one, seed 0,
Adam 0.001. The phase prefix sum retains its full derivative. Long sequences
can produce large tuning gradients. `proof.json` reports the first example's
raw gradient norms without an optimizer step. Training writes `gradients.jsonl`
per step with epoch, zero-based training index and preclip L2 norms: total,
shared encoder/GRU, tuning, amplitude and noise. The last three include
the respective output weight rows and biases. Each of the four disjoint
groups is clipped independently at 5 before Adam. This keeps a large tuning
gradient from shrinking small amplitude and noise head gradients. It changes
the relative gradient direction when clipping, permits a combined norm up
to 10 and leaves the shared layers sensitive to tuning dominance. Inspect
clipping frequency and per-head norms before extending a pilot. The synthetic
test checks the clipping mechanics; optimization benefits are unverified.

Validation uses fixed CPU noise seed
2026 in an isolated RNG context. `metrics.jsonl` records epoch means and
per-take validation values in `splits.json` validation order. Review every
epoch, check finite metrics and confirm `final.pt` has the requested epoch
and `best.pt` the lowest mean validation loss. Checkpoints contain model
state, contract and metrics; no resume support. They require this pilot's
`pilot(api.synth)` architecture. Each checkpoint is written to a temporary
file in the same directory, flushed, synced and atomically replaced.
This protects individual files; logs and checkpoints are separate writes.

### Required diagnostic review before interaction claims

After optimization the workflow reloads both files into fresh models and
requires exact replay of each saved validation score. A successful run must
also have `diagnostics.json`. Each checkpoint has three score lists in
validation order with identical noise draws and unchanged audio:

* `aligned`: original inputs;
* `constant`: proximity fixed at 0.5 on valid frames, zero otherwise,
  retaining original validity;
* `shift`: both inputs circularly shifted by 10 s together.

Compare `constant - aligned` and `shift - aligned` by take and family.
Positive differences indicate lower loss with the aligned controls.
Inspect exceptions and small differences. The shift introduces a wrap
boundary and constant proximity may be atypical. These are sensitivity
checks. **Checkpoint loss alone cannot demonstrate interaction learning.**
Before making claims, also listen to synchronized development renders and
check predicted timing, pauses, tracking loss and decays against the
matched D2 validation pairs. Validation synthesizes in memory and discards
the waveforms. The workflow saves no listening renders and automates no
behavioral scoring. A separate reviewed renderer must use the same checkpoint,
take order and noise sequence, keep alignment and gain comparable, and check
peak levels before playback. No listening, streaming deployment or independent
transfer validation has been performed.
