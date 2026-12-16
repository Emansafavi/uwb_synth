# Control-audio alignment diagnostic (report only)

```sh
python3 scripts/echo_alignment_diagnostic.py \
  --dataset recordings/synthetic_pilot_20261216/paired_tag1_v1 \
  --out recordings/synthetic_pilot_20261216/alignment_diag_v1 \
  [--max-lag-s 1.0] [--n-null 200] [--seed 0] [--clip-s 10]
```

`--out` must not exist (existing directories, even empty, are refused). The
script only reads `<take>/aligned_controls.npz` and `<take>/raw/audio.wav`;
it never shifts, resamples or rewrites data. Outputs: `report.json`, one
`<take>_alignment.png` per take (envelope, controls, cross-correlation curves
with the designed window shaded) and a short `<take>_clip.wav`.

Test: `python3 -m unittest discover -s tests -p test_echo_alignment_diagnostic.py -v`

## Method

1. Audio RMS per 480-sample block = 100 Hz envelope, frame-aligned with controls.
2. Series: the five controls plus `abs_d_<control>` (|d/dt| of x/y channels)
   and `path_speed_m_s` (hypot of d x_m, d y_m).
3. Standardized cross-correlation over lags +/- `--max-lag-s`.
   **Positive lag = audio envelope follows the control.** The best lag is
   the argmax of |corr|.
4. Null: circular shifts of the envelope (>= max(2*max_lag, n/10) frames),
   statistic = max |corr| over the lag window, p = (1+#null>=obs)/(N+1). This
   respects autocorrelation and the lag search, but is **not** corrected for
   the number of controls/takes (and the minimum p is 1/(N+1)).
5. Designed lag window: synth `Lag.kr` 0.2-0.4 s (dance.scd:55-76) plus
   controller smoothing 0.12 s (positions.py) = **0.32-0.52 s**. The 0.35 s
   controller hold only bridges dropouts and is not counted as steady delay.
   Excess = 0 inside the window, else signed frames to the nearest edge;
   flagged when |excess| > 1 frame (10 ms).
6. Identifiability: a lag is `lag_identifiable` only if p < 0.05, |peak| >=
   0.2, the peak is not within 5 frames of the search edge, and at most 21 lags
   lie within 95% of the peak |corr|. **Excess flags on non-identifiable lags
   carry no information about misalignment.**

## Limitations

- Envelope correlation is not onset-accurate alignment. Timing in the dataset
  comes from audio-server block markers, not sample-accurate onsets.
- A `Lag.kr(t)` time is a 60 dB settle time; its effective group delay is much
  shorter than `t` (about t/6.9 for the one-pole time constant), so the designed
  window is conservative/wide, not a precise prediction.
- The envelope depends non-linearly and non-injectively on controls (zone
  crossfades, tremolo, gates). Slow common trends produce broad correlation
  plateaus with arbitrary argmax; that is why sharpness is reported.
- Frame resolution is 10 ms; no sub-frame interpolation.
- A DC-heavy or slow envelope may need high-pass filtering before lag
  estimation; this is not done here.
