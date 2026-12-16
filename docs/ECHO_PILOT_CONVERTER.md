# UWB tag-1 paired pilot conversion

Example (replace paths and the actual configured first tag ID):

```sh
python3 scripts/prepare_echo_pilot.py \
  --train recordings/synthetic_pilot_20261216/take_a recordings/synthetic_pilot_20261216/take_b \
  --val recordings/synthetic_pilot_20261216/take_c \
  --tag-id 37 --out recordings/echo_pilot_prepared
```

Train and validation must contain distinct complete takes, not slices of the
same take. The output must not already exist. Requires NumPy, SoundFile, and
the `interactive_ddsp` checkout at the path hard-coded in the script. It
invokes that checkout's unmodified `prepare_paired_take.py`, with a package
bootstrap to avoid its currently broken `engine_ddsp/__init__.py` imports
(`model.py` and `data.py` are absent). That workaround does not fix normal
trainer imports: check the actual training environment independently.

The five ordered channels are decoded from submitted binary OSC messages for
the chosen tag: `/uwb/tag` arguments 1 and 2, X and Y in meters;
`/uwb/motion` arguments 1 and 2, X and Y normalized to room width and depth;
and `/uwb/motion` argument 3, speed in meters per second. Index 0 is the tag
ID in both packets. Unique synthetic `/pilot/<name>` addresses and increasing
argument indices preserve all channels and their order in the existing loader,
which otherwise collapses channels by OSC address. Missing motion or tag
messages, inactive gates, missing markers or ticks, incomplete submissions,
nonfinite values, and overlong marker gaps split the valid spans. The longest
inward-aligned active span is selected, earliest on ties. Consequently a span
of at least 10 seconds is selected whenever one is available; shorter spans
are accepted but flagged in provenance and may not supply a 10-second chunk.
Malformed or ambiguous marker ordering and packet encoding still fail the take.
The default maximum gap is 0.2 s, configurable with `--max-gap-s`.

Submitted `/uwb/sync` sequence numbers join tick logs to server-frame markers.
The markers are measured when the server handles them, after OSC submission:
server block quantization, scheduling, network delivery, synthesis smoothing
and attack prevent sample-accurate control or audible-onset claims. The first
and last matched marker bound the usable audio. The bounds are rounded inward
to 480-sample boundaries; each output 100 Hz frame takes the latest marked
control state at or before its start (ZOH). This explicitly samples the source
events onto the 100 Hz grid before the paired-take CLI; intermediate changes
within a frame are not preserved. No extrapolation beyond the last marker is
performed.

The mono 48 kHz float stem is cropped and quantized to a separate PCM16 file,
without resampling; nonfinite or over-range audio is rejected. Original files
are untouched, and source hashes, crop bounds and timing limitations are
recorded in each output alignment manifest, along with candidate spans,
excluded sample ranges and break counts. The aligned output is verified for
finite and fully valid controls. The loader needs the physical cropped WAV
because it ignores `audio_sample_bounds`.

Test: `python3 -m unittest discover -s tests -p test_prepare_echo_pilot.py -v`.
The generated fixture exercises both dataset splits and the actual loader
module, imported directly to bypass the broken package initializer. Successful
fixture tests do not establish readiness of real captures or training imports.
