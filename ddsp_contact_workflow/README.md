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

Both variables enable the temporary end-to-end proof test. Without them the
external integration test skips. To keep evidence for independent review,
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

`--reviewed` is a human attestation. The proof file is checked for matching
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
  Groups stay intact. D2 has related routes across splits, so validation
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
sinusoids around log-spaced centres (50–12000 Hz), plus 65 noise bands.
The upstream DSP code filters independent noise within each 480-sample
block. No sound ID, family, time, event labels, synth state or target-derived
features enter the model. The only objective is the sum of mean absolute
magnitude and log-magnitude STFT differences at six scales, 75% overlap.
Each pass starts from zero state at the beginning of a 20 s take.

Training would shuffle 36 full takes once per epoch, batch one, seed 0,
Adam 0.001, gradient norm limit 5. Validation uses fixed CPU noise seed
2026 in an isolated RNG context. `metrics.jsonl` records epoch means and
per-take validation values in `splits.json` validation order. Review every
epoch, check finite metrics and confirm `final.pt` has the requested epoch
and `best.pt` the lowest mean validation loss. Checkpoints contain model
state, contract and metrics; no resume support. They require this pilot's
`pilot(api.synth)` architecture. There is no streaming export, listening
evaluation, or evidence yet of learned timing, decay, pitch or transfer.
