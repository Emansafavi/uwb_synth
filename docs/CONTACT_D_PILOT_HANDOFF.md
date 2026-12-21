# Contact D DDSP pilot: report and handoff

Status snapshot: 21 December 2026. This is a **development-only, one-epoch CPU pilot**, not a trained production system or an independent test. The integrated checkout is at `4153d33cdfc07216b88207ae1c52c0264a20116f` on `orch/contact-d-ddsp`. Its workflow is documented in [`ddsp_contact_workflow/README.md`](../ddsp_contact_workflow/README.md); the implementation and tests are `ddsp_contact_workflow/contact.py` and `tests/test_ddsp_contact_workflow.py`.

**Decision required:** review the evidence, diagnostic failure to establish timing sensitivity, gradients and listening examples before deciding whether another experiment is warranted. A GPU proof and a separate, explicit authorization to train are required before any server training; `--reviewed` is an attestation, not approval by itself. Keep D1 test sealed.

## What was implemented

The three commits after `bbf7b1d` are:

| Commit | Change |
|---|---|
| `716bcf4cc77dae09b128b25ea63a24f416c42944` | Added the development-only paired-data projection, custom causal DDSP pilot, proof/training workflow, documentation and tests. |
| `d3278ea1c4efb9122d405f99bdb6131a692dff5b` | Added cross-collection sealed-family checks, proof path checks, atomic checkpoint writes and checkpoint replay/ablation diagnostics; expanded low-frequency coverage and synthetic tests. |
| `4153d33cdfc07216b88207ae1c52c0264a20116f` | Preserved causal FIR history, crossfaded filters and ramped amplitudes; retained full phase gradients, logged group norms and clipped groups independently; added convolution, spectral, boundary and gradient tests. |

Only `[proximity, valid]` enters a 96-unit unidirectional GRU with 24 continuous-phase oscillators and 65 noise bands. Controls are projected from the aligned source; no instrument identity, pitch, event labels or target-derived features are supplied. It trains on whole 20-second, mono 48 kHz takes with a six-scale magnitude and log-magnitude STFT loss. The oscillator amplitude ramp and noise-filter crossfade are causal but can soften or delay responses; the FIR has a 64-sample (1.33 ms) centre delay. See the workflow README for precise signal processing and caveats.

The upstream stock trainer and generic decoder are not used. Only pinned bytes of `engine_ddsp/paired_data.py` and `synth.py` from `interactive_ddsp` are loaded; the inspected upstream revision was `abf69757bd552619e8c66cf11ab1c02e98316a88`. Each invocation stages a fresh projected dataset and verifies the loader's result.

## Data boundary

The workflow checks the pinned collection checksums and inventory, including the shared family-to-split registry, **before opening any selected take payload**. D1 train is 001–018, validation 019–024, and **test 025–030 is excluded before opening take files**. D2 validation is 033, 034, 037, 038, 053 and 054; the other D2 takes 031–054 are training. The resulting development set has 36 training and 12 validation takes. The upstream loader only receives this new projection, not the original recording root.

Do not open, stage, render, tune against, or evaluate the D1 held-out payloads for this handoff or subsequent development. Root inventory metadata is checked for family separation; this is not permission to inspect test take payloads. D2 has related routes across splits, so even a good D2 validation result would not establish independent-performance generalization.

## Proof and one-epoch results

Evidence:

* Proof: `/private/var/folders/hr/bs8nsl616g5__00st_1sfnsw0000gn/T/opencode/contact-proof.ElwfcA/check/proof.json`. This temporary path may not persist: preserve the evidence in a trusted location outside checkouts and recording trees if needed.
* Run: `/Users/marcellolussana/worktrees/uwb-synth-contact-d-ddsp/pilot-one-epoch-4153d33/`. It contains `contract.json`, `splits.json`, `metrics.jsonl`, `gradients.jsonl`, `diagnostics.json`, `best.pt`, `final.pt` and `dev-renders/`.
* `proof.json` reports `passed: true`, initial first-training-take loss **32.8298874**, and 12 finite validation scores. The proof does a forward and gradient check without an optimizer step, and checks exact repeated validation. It is a compatibility check, not evidence of musical fidelity or successful optimization.
* Contract: one epoch, seed 0, CPU `arm64`, Python `3.10.20`, NumPy `2.2.6`, Torch `2.12.1`, CUDA `null`. The run contract and proof contract should be checked together when moving evidence.
* One epoch recorded mean training loss **32.3025225** and mean validation loss **28.9337533**. The training mean covers losses during the epoch as parameters changed, so it is not directly a post-training full-dataset evaluation. There is only one epoch; `best.pt` and `final.pt` both correspond to epoch 1.

The run's reloaded checkpoints report identical diagnostics, with scores in `splits.json` validation order:

| Validation inputs | Mean loss | Comparison with aligned |
|---|---:|---|
| Aligned | 28.9337533 | Reference |
| Constant proximity, original validity | 29.2038 | Aligned lower on 12/12 takes |
| Both controls circularly shifted 10 s | 28.9153 | Aligned lower on only 3/12 takes |

Lower loss is better. The shifted mean is **lower** than aligned by about 0.0185, so these results do **not** establish learned timing or interaction sensitivity. The constant and shifted controls are imperfect interventions: constant proximity may be atypical, and shifting creates a wrap boundary. Review individual takes and families rather than relying on means.

The proof's first-take pre-clipping norms were total **324.543**, shared **232.054**, tuning **226.885**, amplitude **0.561**, noise **1.256**. The run has 36 logged steps; total preclip norms range approximately **144.78–1362.93**. Four disjoint groups are independently capped at 5, so this is not global clipping; the combined clipped norm can reach 10 and shared layers remain vulnerable to tuning dominance. Inspect per-group clipping frequency and gradient behaviour before considering extension. One epoch does not validate the benefit of this clipping scheme.

## Review, listening and outstanding limitations

Three reviews were performed: an OpenAI reviewer, t2q (Mistral 5 Flash), and t2r (Gemini Neon). t2q identified split and checkpoint issues in the initial version; t2r identified gradient imbalance and a noise FIR issue. An OpenAI reviewer reproduced those findings, clarified that the FIR defect was tap placement rather than circular convolution, and verified the revised DSP and proof. The user explicitly approved local integration and the one-epoch CPU pilot. The proof file itself can be forged and is not authenticated approval; trusted local paths and human review remain necessary. The source checks the contract and reported values, not the identity of an authorizer. Review durations were not reliably recorded.

The pilot contains a **separate local development renderer** and five target/synth pairs under `dev-renders/`: validation curves 019, 022, 033, 037 and 053. The training workflow itself does not save listening renders. Consult `dev-renders/LISTENING_GUIDE.md` and `manifest.json` for provenance, hashes, levels and comparison instructions; start quietly, align each pair, and compare at original gain before the guide's approximate RMS comparison. No listening evaluation is recorded in that guide. Curve 019's tracking loss precedes a strike rather than occurring during a gong tail; the selected examples cannot establish tail preservation during tracking loss. Curve 037 has end-of-take tail truncation.

Additional limitations: one short optimization run, no independent test, no verified streaming deployment, no independent transfer validation, and no automated behavioural scoring. Validation uses fixed CPU-generated noise in an isolated RNG context; exact replay is checked for each saved checkpoint in the recorded runtime, not guaranteed across platforms. The checkpoint contains model state, contract and metrics **but no optimizer state or resume support**. Continuing from weights is not equivalent to resuming this Adam run, and the supplied training CLI starts a new model.

## Integrity and provenance

SHA-256 values below are identities for the named bytes, not signatures or authorization. The workflow source hash was checked against the integrated checkout; the artifact hashes identify the local files, not files that may later be copied.

| Item | SHA-256 |
|---|---|
| `ddsp_contact_workflow/contact.py` | `7d04d4a9e4ca7945551130c2e544572809b94e82194e18e24c246f5092f5f2ec` |
| Pinned upstream `synth.py` | `0b78dddd09a5d8b0586c7bc703c866fd5a9d7c6d241aa3c66acfcbf6eb340381` |
| Pinned upstream `paired_data.py` | `49cccb374a8ff5d9bda30d67bad5334541fc8fa3b608b4006637b6e1bc2949fb` |
| D1 collection `SHA256SUMS` | `f03014e703407578391007f9fe8414c5eb429e8b9887ed7b8e3c5e2f089b0f39` |
| D2 collection `SHA256SUMS` | `4c083342ba137de572c48304c172765f99f97ed099fde808d0b00d8d69b8258b` |
| `best.pt`, `final.pt` | `d9349b8ebfad7e6c3280139841b5df6097f5c19b9aa8030d29a216a6db54018c` |
| `contract.json` | `3b67836f3283fe1c33d5c518bf52248936c74eb179eb1b25e089e72a94840dbe` |
| `metrics.jsonl` | `460433f01df5c1dded90d63c5ae03eb6b78029b90b3bb63e391ad37713091320` |
| `diagnostics.json` | `70e8bd09053f8a23870e07d33d46d6761f47ce216c4cbb662562f1ee2555adee` |
| Local proof `proof.json` | `96ebc5f638c1d96340fc3fb488877a7d07016ca5213924206d3dc9be193e9689` |

The module and collection values are pinned in the code and proof contract; the workflow rechecks their bytes on execution. Small pilot artifacts and the CPU proof are included under `artifacts/contact-d-pilot/`. The recording collections, staged paired data, and listening WAVs are not included in Git. Transfer or obtain them separately with appropriate permissions; a Git push alone does not transfer them. Render scripts and the manifest contain original local paths that must be adapted on another machine.

The Git-tracked proof is retained as historical evidence only. The CLI requires
proof files outside Git checkouts, and a new GPU proof must be generated on the
server for its exact runtime and budget. The copied checkpoints are CPU-pilot
weights and do not provide optimizer state.

## Safe server migration and next steps

No server host, storage path, scheduler, GPU model or installation details have been established. Obtain those and permission to transfer recordings before choosing a destination. Do not copy data to an unapproved system. Follow the workflow README; the outline below does not authorize training.

1. Make a separate checkout on the approved server at the intended reviewed revision. Verify its commit and `contact.py` SHA-256 above; do not overwrite or reset existing work. Provision a compatible Python environment and the intended CUDA-enabled PyTorch separately, following the server's actual operating procedures. Confirm the two pinned `interactive_ddsp` module hashes, and securely transfer or mount the two approved source collections, preserving their checksums and split boundary.
2. Select an intended epoch budget **before proof**. Choose trusted canonical absolute paths for recordings, upstream code and a fresh output directory outside both roots and all Git checkouts; its parent must exist. Set `CUBLAS_WORKSPACE_CONFIG=:4096:8` **before starting Python** for CUDA. Use the README's test and proof commands with actual local paths, `--device cuda` and the selected `--epochs`; proof stages development data and uses GPU resources but performs no optimizer step.
3. Inspect the new `contract.json`, `splits.json`, `paired/index.json` and `proof.json`; verify no held-out takes were staged, runtime/device/budget are as intended, gradients and all scores are finite, and deterministic replay passes. CUDA has not been verified by the recorded CPU proof; unsupported deterministic operations should fail. Record failures rather than disabling guards to make a run pass.
4. Arrange independent review of the implementation, budget, server proof and data handling. **Then obtain separate explicit authorization to train.** Only after that, use the README's separate `train` command with the new proof's canonical `proof.json` path, identical device and budget, a new output directory, and `--reviewed`. A copied CPU proof cannot authorize a different GPU/runtime: the contract includes workflow, module and collection hashes, model, scales, epoch budget, seed, device, hardware, Python, NumPy, Torch and CUDA versions.
5. Monitor finite metrics and per-head preclip norms, then verify `best.pt`, `final.pt`, `metrics.jsonl` and `diagnostics.json`, including checkpoint replay and aligned/constant/shift comparisons. Preserve logs, contract, split inventory, proof and checkpoints outside Git with appropriate access controls. Validate copied hashes. Do not claim interaction learning or generalization without the further behavioural, listening and independently designed evaluation described above.

For proof input the implementation requires a canonical absolute regular `proof.json` of at most 64 KiB, with one hard link, outside protected roots and checkouts. Use trusted directories without concurrent writers: the path checks do not protect against a forged report or concurrent replacement. Do not assume bitwise reproducibility across hardware.
