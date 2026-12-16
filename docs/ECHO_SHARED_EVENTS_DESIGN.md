# Shared bell/gong stem: event representation design (design only)

Scope: how the shared stem (`shared_mono.wav`) could be modeled alongside the
tag-1 pilot. Nothing here is implemented or trained. Claims cite repository
files. **[S]** marks speculation or anything not verified on a real capture.

## (a) What defines a strike, and what the log has

The audible output is a deterministic function of: event time, type
(bell/gong), and the shared gate that cuts the tail short.

| Ingredient | Source | In the take? |
|---|---|---|
| Strike decision (FAR→BELL entry, BELL repeat after `bell_interval_s` 2.4 s, entry into GONG) | `Proximity.update`, `positions.py:242-268`; thresholds `room.json:27-30` (1.8 / 0.75 / 0.2 m / 2.4 s) | Yes: `ticks.jsonl` → `proximity.strike` (0 none, 1 bell, 2 gong), plus `distance_m`, `mode`, `reason`; the bytes sent are in `osc_hex` |
| **Sent** vs **accepted** | SC accepts `/uwb/strike` only if both `live` flags are true and both `lastSeen` < 1 s old on the sclang clock (`dance.scd:194-199`) | **No** acceptance record. Inferable **[S]**: a strike requires both tags `tracked` (`positions.py:345-352`), and `/uwb/tag` with active=1 for both tags is sent earlier in the same tick, so a sent strike is nearly always accepted. Exceptions (UDP loss, patch not ready, races) are invisible |
| Manual test strikes | Panel buttons, `dance.scd:306-307` | **No**. `RECORDING_FOR_EMAN.md` asks operators not to use them |
| Sound | `\danceBell`: modes 523.25 Hz × [1, 2, 3.01, 4.23], `Env.perc(0.008, 2.5)`; `\danceGong`: 65.406 Hz × [1, 1.499, 2, 2.76, 4.03, 6.19], `Env.perc(0.038, 4.7)` (`dance.scd:82-100`) | Implicit (code); amplitude is fixed and does not depend on speed or distance |
| Tail truncation | Each strike synth multiplies by `Env.asr(…, 0.12)` gated by the **product** of both voices' `fresh` flags (`dance.scd:83-84, 58`) | Not logged directly. Can be reconstructed from the `/uwb/tag` active flags and heartbeats **[S]**, with timing up to the 1 s `Sweep` window |
| Overlap | Synths are unbounded and summed on `pairBus`. A bell every 2.4 s overlaps the previous 2.5 s decay; a gong after a bell sums with it | Derivable from the event list |
| Timing | Ticks run at about 20 Hz, so the decision is quantized to about 50 ms after the distance crossing. `/uwb/sync` follows `/uwb/strike` in the same tick; the recorder's `SendReply` gives the **server block** in which `t_tick` was applied (`dance.scd:119-125, 241-248`) | Sync markers give block resolution (`BlockSize`, often 64 samples, about 1.3 ms **[S]**: check `block_size` in the CSV). The strike `s_new` and the sync `/n_set` are sent unbundled, in order, from sclang. That they land in the same block is likely but unverified **[S]**. The audible onset adds an attack of 8 ms (bell) or 38 ms (gong) |

**Summary:** the log gives *sent* strikes with type, tick sequence and an
audio frame accurate to about one block. It lacks *accepted* status, manual
strikes and the exact strike-synth node start sample.

## (b) Candidate representations for the existing trainer

Trainer facts that constrain the choice (`interactive_ddsp/engine_ddsp/generic_ddsp.py`,
`paired_data.py`, `train_paired_ddsp.py`):

- Input is `[frames, n_controls]` at 100 Hz (480 samples per frame). Each
  channel has its own MLP, then a causal single-layer GRU (hidden 512) that is
  **zero-initialized per 10 s random chunk**.
- Harmonic synthesis uses `pseudo_f0 = 220 + 440·sigmoid(mean(controls))`
  (`generic_ddsp.py:168-169`), so it covers 220–660 Hz with **integer
  harmonics only**. Then filtered noise (65 bands) and a learned
  exponentially decaying `Reverb` with a 1 s IR (`synth.py:112-123`).
- The loss is multi-scale log-STFT L1, optionally masked by
  `valid_mask.any(-1)`.
- `paired_take_v1` rejects `semantics: trigger` (`paired_take_v1.md:16, 84`)
  and rejects sub-frame state pulses (§4.4).

Consequences: the stock model **cannot express the gong fundamental**
(65 Hz < 220 Hz), cannot place the bell's inharmonic partials (3.01, 4.23), and
lets event channels change pitch through the mean of the controls. It will
fall back to noise bands and reverb **[S, but follows from the code]**.

| # | Representation | Pros | Cons |
|---|---|---|---|
| R1 | **Impulse train**: 1 in the onset frame, per type | Trivial; exact frame | One-frame spike through a per-channel MLP; the GRU must count up to about 470 frames of decay from zero state. Chunks that start mid-tail have no cause visible. Violates `paired_take_v1` trigger rejection |
| R2 | **Decaying-envelope state channels**: per type, `sum_i exp(-(t-t_i)/τ_type)` gated by the shared gate (τ matched to `Env.perc`, curve -4) | Continuous ZOH-compatible state, so it can pass `paired_take_v1` as `state`. Causes in earlier chunks stay visible. Overlap is additive | Hand-designed envelope partly answers the task. Still fed through stock pseudo-f0, so pitch is wrong |
| R3 | **Time-since-last-event + type one-hot** (log-scaled, clipped at about 6 s), plus count of active voices | Compact; GRU-friendly; no τ assumption | Loses the earlier event when tails overlap (bell every 2.4 s). The one-hot of only the last event misattributes summed tails |
| R4 | **Event-conditioned decoder with learned templates**: output = Σ_i g_type · T_type(t − t_i) · gate(t), with T_type a learned waveform or harmonic+noise template (about 5 s) | Matches the generator exactly (linear superposition of fixed templates). Few parameters. Sample-accurate if onsets are given in samples | Not "DDSP from controls": a new module and loss path outside `GenericControlDDSP`. Needs the onset list, not frames |
| R5 | **Hybrid modal**: differentiable modal bank (learned mode freqs, decays, amps per type; init from FFT peaks) excited at onsets; continuous controls (distance etc.) only modulate gain/brightness through a small GRU | Interpretable, controllable live; tails are physically correct; GRU only learns small residuals | Most bespoke; risks "learning" the SC code; requires adding inharmonic synthesis |

## (c) Recommended minimal first experiment

**Recommendation:** treat the shared stem as a **separate model and dataset**
from the tag voice, and start with **R2 control channels into a
template/modal decoder (R4/R5-lite)**. Keep R2-into-stock-`GenericControlDDSP`
as a baseline that is expected to fail, because it shows the pitch limitation.

1. **Data.** Synthetic/demo takes first (`record_take.py --demo`). The
   generator is known, so ground truth is exact. At least 30 accepted bell and
   10 gong events in train and the same in a distinct validation take, with
   isolated events (no other strike within 5 s) **and** overlapping cases.
   Optionally render a dense "strike sweep" take scripted through the existing
   OSC path **[S: needs a small driver, not written]**.
2. **Event table.** From `ticks.jsonl` (`proximity.strike` ≠ 0) joined by
   `sequence` to `stems.wav.sync.csv` → `onset_sample` at block resolution,
   type, gate-loss sample. Validate each against the shared stem by onset
   detection, using an energy rise within the attack window. This also *measures*
   the unknown `s_new` versus marker offset and flags non-accepted strikes.
3. **Controls.** Channels `bell_env`, `gong_env` (R2) and `shared_gate`,
   ZOH-sampled to 100 Hz. They are declared `state`, so `paired_take_v1` stays
   intact; triggers are never passed through it. Keep the raw onset list
   alongside for R4.
4. **Model.** Per type, K learned modes with frequency, T60 and amplitude
   (init from a long-window FFT of isolated events) plus a noise transient,
   excited at onset samples, multiplied by a gate, then summed. Loss:
   multi-scale STFT, using the existing loss functions, with an added
   **log-energy-envelope L1** so the low-level tails are not swamped.
5. **Chunking.** 10 s chunks with a **5 s burn-in** (loss masked for frames
   whose causing event precedes the chunk start), or use R2 so the cause is
   always visible.

**Evaluation**

- **Onset timing:** median |Δ| between predicted and reference onsets. Target
  ≤ 1 block plus attack; report the distribution, not only the mean.
- **Tail decay:** T60 and EDC slope per type on isolated events (reference:
  2.5 s bell, 4.7 s gong envelopes); spectral-peak frequency error in cents for
  the first 4–6 modes.
- **Overlap:** linear additivity error on overlapping pairs versus the sum of
  the isolated templates.
- **Gate:** truncation within 0.12 s plus 1 frame of gate loss.
- **No leakage:** (i) the tag-1 model's output must not correlate with
  strike onsets: event-locked average of its envelope versus a shuffled-onset
  null, as in `ECHO_ALIGNMENT_DIAGNOSTIC.md`; (ii) the shared model fed
  tag-only controls must produce silence; (iii) cross-stem check that
  `tag_1_mono.wav` has no event-locked energy. It should not, because the
  recorder taps pre-mix buses (`dance.scd:104-125`), but verify on real
  takes.
- **Floor:** compare with the existing silence baseline loss
  (`train_paired_ddsp.py:135`) **and** a "copy the template" oracle.

**Failure modes**

- **Event sparsity:** a few events per minute; most frames are silent or
  tail. Random 10 s chunks will often contain no onset, so oversample
  onset-containing chunks.
- **Long overlapping tails** (gong 4.7 s > chunk/2, bell repeats at 2.4 s):
  causes fall outside the chunk; R3 aliases overlaps.
- **Unlogged acceptance and manual strikes:** audio with no event, giving
  label noise. Detect these with step 2.
- **Gate truncation** looks like a different decay if not modeled.
- **Multi-mic bleed** (real acoustic recordings only **[S]**): the current
  stems are digital buses with no bleed. Any future room or headphone-mic
  capture would mix tag voices into the shared stem, breaking the leakage
  tests, and would need source separation or a close-mic plan.
- **Stock pseudo-f0** cannot reach the gong (see (b)).

## (d) What to log differently in real UWB recordings

1. In SC, when `\danceStrike` **accepts** (and on manual buttons), write a row
   to the sync CSV such as `strike,<seq>,<frame>,<kind>,<manual>`. Better: have
   the strike synth itself `SendReply` at its first block
   (`Impulse.kr(0)` + `Phasor` block counter, as the recorder does) so the
   frame is the **synth's own start block**.
2. Also log **rejected** strikes with the reason (`live` / `stale`).
3. Log shared-gate transitions (product of `fresh` flags) with frame.
4. Record `BlockSize`, `SampleRate` and patch git hash/SynthDef parameters in
   `session.json`, so templates can be tied to a patch version.
5. Keep `proximity.distance_m` per tick. This is already there, and it allows
   a later continuous "approach" control.
6. Operator note listing any proximity-slider or patch change. The slider is
   post-recorder and so harmless to stems, but record it anyway.

## (e) Open questions for Eman / Sentire

1. Is the goal to *re-synthesize the same bell/gong* (then R4/R5 is enough and
   learning adds little) or to learn a *new, gesture-dependent* event timbre,
   for example strike strength from approach speed? The latter needs a target
   sound that actually varies; the current patch has fixed amplitude.
2. Should event semantics enter Sentire at all, or should the shared layer
   stay rule-based in SC while DDSP handles only continuous voices?
3. Would Sentire accept an extension to `paired_take_v1`, such as a sibling
   `events` table with sample positions and an `event_conditioned` profile,
   rather than forcing triggers into ZOH state?
4. Should the trainer's pseudo-f0 be replaced by a configurable or learned
   f0 range per sound (required for 65 Hz)?
5. Real-time target: must the event decoder run in the same causal
   `realtime_forward` loop, at 480-sample latency?
6. Are thresholds (1.8 / 0.75 m, 2.4 s) final, or will they change between
   recordings? This affects whether templates transfer across takes.
