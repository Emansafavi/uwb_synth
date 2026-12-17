# Echo tag-1 long pilot — 16–17 December 2026

**Preliminary; the report, rerenders and results have received independent OpenAI review.** This remains a limited synthetic pilot, not an independent test of generalisation.
On one synthetic validation take, matching controls gave lower spectral loss
than constant, shuffled or donor controls. This shows **full-system control
sensitivity**. Neither B1 nor B2 isolates learned dependence: in
`engine_ddsp/generic_ddsp.py:168–180`, `pseudo_f0 = 220 + 440 * sigmoid(mean(controls))`
directly drives harmonic synthesis. Every intervention changes this deterministic
pitch pathway as well as the network inputs. Even a network ignoring its inputs
could produce control-dependent audio.

## Data and scoring

Paths below are relative to `P` in the commands section. `paired_tag1_v1` has
three training curves (000/001/002: 3189/3190/3189 frames) and validation curve
003 (3188 frames), all from the same generator. No v2 data. The validation take
was held out of training but reused for checkpoint selection and comparisons;
there is **no independent test**. Seeds repeat training, not data collection.

Main (`paired_tag1_v1_3ctrl`) keeps x_normalized, y_normalized and speed_m_s
divided by 2.5, dropping x_m and y_m. B1 (`paired_tag1_v1_3ctrl_const`) trained
from scratch with the same three frame-weighted training means on every train
and validation frame: `[0.5019388, 0.50726193, 0.23996806]`. Checked both
variants against source controls and byte-identical audio targets. All retained
masks were valid. No timing shifts. Constant inputs still permit chunk-start
transients, recurrent dynamics and stochastic noise.

The trainer uses random 4 s training chunks, batch 8, Adam (configured LR
0.001 to 0.0001), hidden size 256, one sound, 32 harmonics, 65 noise bands,
100 Hz controls and mono 48 kHz audio. Evaluation sums mean absolute differences
of log spectral magnitudes at FFT sizes 4096/2048/1024/512/256/128, overlap
0.75, unmasked; lower is better. Validation and B2 use **seven consecutive
non-overlapping 400-frame chunks in one batch: 28.00 of 31.88 s**. The final
388 frames are unscored. Silence is all zeros against the same targets.

## Original training records

`echo_long_pilot_v1/{main,b1_const}/seedN/` contains CSVs and checkpoints;
process logs are adjacent `seedN.log` files. All six logs report completion;
41 finite CSV rows each (every 100 steps from 0, plus 3999), 4,000 steps.
Logged silence **27.568810**. The table uses CSV precision.

| Seed | Main best (step) | Main final | B1 best (step) | B1 final | B1 − main best |
|---|---:|---:|---:|---:|---:|
| 0 | 4.878660 (2500) | 4.916489 | 5.666764 (3600) | 5.680620 | 0.788104 |
| 1 | 4.898142 (2300) | 4.914684 | 5.670812 (3700) | 5.671990 | 0.772670 |
| 2 | 4.891328 (1900) | 4.909486 | 5.660447 (3500) | 5.664051 | 0.769119 |

Both systems beat silence by much more than their mutual difference. Best-loss
seed ranges are 0.019482 main and 0.010365 B1, smaller than every paired gap.
This is descriptive, not a significance test. All six `best.pt` steps match
CSV minima, not the trainer's final-weight fallback. All 54 checkpoints loaded
with finite model state; independent audit also reported finite checkpoints.
This does not check every training gradient. All 54 recorded
`b3c4283fc88766ecc799627fabb16c404a2ad073`, matching the imports worktree HEAD
and the launcher's working directory. A Git hash cannot establish whether the
worktree had uncommitted changes at training time. No retraining on resume.

## B2: same main checkpoint, different validation controls

`scripts/render_echo_pilot.py b2` stacks the loader's deterministic validation
items, retaining targets and sound IDs. Normal uses the original controls.
Shuffle uses one CPU generator seeded 123, drawing a separate `randperm(400)`
per chunk, moving all three channels together. It destroys smoothness and may
produce out-of-distribution synthesis artifacts. Donor uses only the first
training take (000), offsets 0, 400, …, 2400; no end clamp was needed. No
sampling across donors or permutations. The five noise seeds 0–4 are reset
before each forward and paired across conditions; reported means average those
five losses, not independent takes. Silence is evaluated once. Trainer logs
use a different noise schedule; a B2 mean need not equal a logged optimum.

Saved means to six decimals (`echo_long_pilot_v1/b2_main_cuda.json` and
`b2_main.json`, respectively; full precision, population SD and n in JSON).
The original files do not embed device metadata. Fresh device-specific replays
below support the attribution. Both training and the primary comparison use CUDA.

| Checkpoint | CUDA normal | Shuffle | Donor | CPU normal | Shuffle | Donor |
|---|---:|---:|---:|---:|---:|---:|
| best 0 | 4.878492 | 13.581206 | 6.119751 | 4.924762 | 13.596758 | 6.123691 |
| best 1 | 4.899159 | 15.310685 | 6.122019 | 4.968390 | 15.312324 | 6.154225 |
| best 2 | 4.890818 | 14.348936 | 6.135565 | 4.945961 | 14.399985 | 6.146873 |
| final 0 | 4.915737 | 13.772221 | 6.123822 | 4.968077 | 13.741286 | 6.136606 |
| final 1 | 4.914645 | 15.078382 | 6.111131 | 4.976930 | 15.079140 | 6.150721 |
| final 2 | 4.908240 | 14.865888 | 6.125787 | 4.974586 | 14.886558 | 6.170453 |

CUDA best averages: **4.88949 normal, 14.41361 shuffled, 6.12578 donor**.
Paired increases (+8.703 to +10.412 shuffled, +1.223 to +1.245 donor) exceed
the normal seed range (0.02067). Shuffled losses themselves span 1.72948.
CPU best averages: 4.94637, 14.43636, 6.14160. CPU normal is systematically
0.046–0.069 higher, larger than the normal seed spread and within-checkpoint
noise SD (below 0.0021 for best normal). Do not pool devices.

### Device check

Replayed **best only** on PyTorch 2.14.0+cu130, RTX 5090 and CPU, four
OpenMP threads. CUDA matched all saved best statistics exactly. CPU nonsilence
means differed from saved CPU by at most 0.00000134; CPU silence 27.568813
versus saved 27.568810. The systematic gap persists. `forward` draws noise
with `torch.rand` on the default CPU before `.to(impulse)`; the gap is not
explained by simply assuming different RNG streams.

One diagnostic used main best 0, normal batch, noise seed 0. In memory only,
I substituted the device for the phase sum in `engine_ddsp/synth.py:80`
(`original_cumsum(t.to(acc), dim).to(t)`), resetting the seed before each
forward, then scored on the model device:

| Model device | CPU sum | CUDA sum |
|---|---:|---:|
| CPU | 4.926898 | 4.877154 |
| CUDA | 4.927645 | 4.877154 |

Rescoring those same waveforms on CPU changed losses by less than 0.000001.
In this case the difference largely followed harmonic phase accumulation;
the full cause across checkpoints and perturbations remains unresolved. No
trainer files or published scores were modified by this diagnostic.

## Listening files and verification

The earlier `echo_long_pilot_v1_renders/` already had six readable nonempty
pairs. New outputs are in **`echo_long_pilot_recheck_20261217/`**, under
`{main,b1_const}_seed{0,1,2}_best/`: `tag1_curve_003_pred.wav`,
`tag1_curve_003_target.wav`, `render_manifest.json`. These are local ignored
artifacts, not committed. CUDA, seed 1234 once per take, separate forward
calls for seven 4 s chunks plus 3.88 s. State and phase restart at boundaries;
joins may be audible. This is not the scored batch. No gain normalization.

Read back all 12 new mono PCM16 WAVs: 48 kHz, 1,530,240 samples each,
nonzero, all six target PCM streams identical to the source. Finite before
conversion, zero clipped samples; decoded RMS within 0.000001 of manifests.
Pre-quantization RMS (target 0.026616631):

| Seed | Main | B1 |
|---|---:|---:|
| 0 | 0.018964544 | 0.025080170 |
| 1 | 0.018470224 | 0.019830573 |
| 2 | 0.017937085 | 0.026001286 |

These are technical checks, not a listening evaluation. No conclusions about
real dancers or new trajectories, pitch or timbre fidelity, bells or gongs,
real-time readiness, or sample-accurate alignment. The alignment diagnostic
did not identify a lag. Reviewers should check joins and level differences,
and keep the fixed pitch pathway in mind when comparing conditions.

## Commands

From the experiment worktree in Bash. Existing dataset indexes are required
for evaluation. Use a fresh `O` for any repeat; the value shown is the recorded
run. The two test files passed (36 tests, no skips after review fixes),
including whole-row shuffle, paired noise, tail length, fixed-seed repeat,
PCM, stale index, malformed input, symlink and overwrite checks.

After review, both commands cross-check the sorted tag-1 take directories,
index entries, channel order, splits and frame counts before using the trainer
loader. The loader receives canonical manifest and NPZ paths in memory so
an index alias cannot redirect relative audio. Variant generation rejects
linked manifests and NPZs. Both tools require explicit train/val splits.
Each take must have zero-based 100 Hz timestamps (1 µs tolerance),
matching manifest and NPZ bounds `[0, 480 × frames]`, and exactly that many
readable mono 48 kHz PCM16 samples. These are structural checks, not evidence
of timing accuracy or unchanged file contents since training. Both existing
variants passed read-only validation and loading (three train takes, seven
validation chunks each). The variant builder now checks every audio path
before creating its destination. Keep outputs outside the dataset root.

New B2 runs retain the checkpoint-keyed scores JSON and additionally require a
fresh `<out>.meta.json` sidecar. It records the device, Torch version, threads,
input roots, channels, validation and donor curves, chunk count and length,
noise and shuffle seeds, loss settings, checkpoint steps and stored trainer
hashes. The historical runs and recheck files predate this change; no sidecars
were retrofitted and no scores or listening files were replaced.

```bash
set -e
P=/home/marcello/Documents/uwb_synth/recordings/synthetic_pilot_20261216
R=$P/echo_long_pilot_v1
O=$P/echo_long_pilot_recheck_20261217
PY=/home/marcello/Documents/interactive_ddsp/.venv/bin/python
T=/home/marcello/Documents/interactive_ddsp-wt-imports
export OMP_NUM_THREADS=4
"$PY" -B -m pytest -p no:cacheprovider -q tests/test_{make_echo_3ctrl_variant,render_echo_pilot}.py
mkdir "$O"
for g in main b1_const; do
  D=$P/paired_tag1_v1_3ctrl
  if [[ $g == b1_const ]]; then D=${D}_const; fi
  for s in 0 1 2; do
    "$PY" -B scripts/render_echo_pilot.py render --ckpt "$R/$g/seed$s/best.pt" \
      --data_root "$D" --device cuda --seed 1234 --out "$O/${g}_seed${s}_best"
  done
done
for dev in cuda cpu; do
  "$PY" -B scripts/render_echo_pilot.py b2 --ckpt "$R"/main/seed{0,1,2}/best.pt \
    --data_root "$P/paired_tag1_v1_3ctrl" --device "$dev" --noise_seeds 5 \
    --out "$O/b2_$dev.json"
done
```

Historical recipe for provenance only. **Do not rerun into existing paths**:
the trainer truncates logs. `R/run_all.sh` ran the training line from `$T`
for `g=main,b1_const`, `s=0,1,2`; see `R/configs/$g.yaml` and per-run configs.
The loader built indexes on first use. To specify both B2 checkpoint sets the
corresponding Bash glob is `"$R"/main/seed{0,1,2}/{best,final}.pt`.

```bash
"$PY" scripts/make_echo_3ctrl_variant.py --src "$P/paired_tag1_v1" --dst "$P/paired_tag1_v1_3ctrl" --mode ctrl3
"$PY" scripts/make_echo_3ctrl_variant.py --src "$P/paired_tag1_v1" --dst "$P/paired_tag1_v1_3ctrl_const" --mode const3
# From $T, historical invocation:
"$PY" train_paired_ddsp.py --config "$R/configs/$g.yaml" --name "seed$s" --root "$R/$g" \
  --steps 4000 --batch 8 --lr 0.001 --eval_every 100 --seed "$s" --no_mask_loss
```
