# Graph Report - uwb_synth-wt-integration  (2026-12-17)

## Corpus Check
- 44 files · ~31,329 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: (none) 2, .scd 1)

## Summary
- 507 nodes · 1021 edges · 34 communities (21 shown, 13 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 22 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `1873c491`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- render_echo_pilot.py
- numpy
- AlignmentDiagnosticTests
- math
- Meeting briefing: Interactive DDSP × Echo
- Capture
- time
- ECHO UWB Dance
- pathlib
- Start the UWB immersion system
- Room
- inbox.md
- TrajectoryTests
- .tick
- json
- convert_dataset
- Echo tag-1 long pilot — 16–17 December 2026
- TagTrack
- 1. Regenerating the synthetic set
- echo_alignment_diagnostic.py
- GRAPHIFY_HOOKS.md
- graphify-hook-update.sh
- install-graphify-hooks.sh
- frame
- Shared bell/gong stem: event representation design (design only)
- DanceAudioTest
- TrackingTests
- Control-audio alignment diagnostic (report only)
- ECHO_PILOT_CONVERTER.md
- positions.py
- Echo pilot handoff

## God Nodes (most connected - your core abstractions)
1. `Room` - 18 edges
2. `TrackingTests` - 18 edges
3. `record_take()` - 18 edges
4. `Capture` - 15 edges
5. `main()` - 13 edges
6. `Controller` - 12 edges
7. `export()` - 12 edges
8. `convert_take()` - 12 edges
9. `main()` - 12 edges
10. `AlignmentDiagnosticTests` - 11 edges

## Surprising Connections (you probably didn't know these)
- `TrackingTests` --uses--> `Proximity`  [INFERRED]
  tests/test_tracking.py → positions.py
- `SenderTests` --uses--> `RangeFilter`  [INFERRED]
  tests/test_ingest.py → range_filter.py
- `TrackingTests` --uses--> `Controller`  [INFERRED]
  tests/test_tracking.py → positions.py
- `record_take()` --calls--> `Room`  [EXTRACTED]
  scripts/generate_echo_expansion.py → positions.py
- `TrackingTests` --uses--> `Room`  [INFERRED]
  tests/test_tracking.py → positions.py

## Import Cycles
- None detected.

## Communities (34 total, 13 thin omitted)

### Community 0 - "render_echo_pilot.py"
Cohesion: 0.19
Nodes (12): check_output(), cmd_b2(), cmd_render(), eval_variants(), _import_ddsp(), indexed_dataset(), load_model(), main() (+4 more)

### Community 1 - "numpy"
Cohesion: 0.08
Nodes (24): _bell_pair(), _circle(), fold(), free_port(), _interaction(), jack_isolation(), main(), make_plan() (+16 more)

### Community 2 - "AlignmentDiagnosticTests"
Cohesion: 0.23
Nodes (3): AlignmentDiagnosticTests, make_take(), smooth_walk()

### Community 3 - "math"
Cohesion: 0.09
Nodes (9): RangeFilter, accept_datagram(), main(), print_reading(), receive_ranges(), main(), start_state_server(), update_range() (+1 more)

### Community 4 - "Meeting briefing: Interactive DDSP × Echo"
Cohesion: 0.14
Nodes (13): Collaboration in brief, Echo and `uwb_synth`, Mapping controls across systems, Meeting briefing: Interactive DDSP × Echo, Open questions and next steps, Original versus clone, Proposed research direction, Recording and alignment (+5 more)

### Community 6 - "time"
Cohesion: 0.10
Nodes (5): main(), Handler, snapshot(), datagram(), ReceiverTests

### Community 9 - "ECHO UWB Dance"
Cohesion: 0.12
Nodes (14): Before recording, Check and share, During the take, Recording Echo for the Interactive DDSP collaboration, Start and stop a take, What is recorded?, Capture for DDSP, ECHO UWB Dance (+6 more)

### Community 10 - "pathlib"
Cohesion: 0.07
Nodes (12): export(), input_info(), main(), mix_chunk(), convert_take(), decode_osc(), digest(), ExportTests (+4 more)

### Community 11 - "Start the UWB immersion system"
Cohesion: 0.33
Nodes (5): Audio and room checks, Before first use, Monitor and troubleshoot, Start everything, Start the UWB immersion system

### Community 13 - "inbox.md"
Cohesion: 0.40
Nodes (4): Day one - setting up, range_filter.py, serial_monitor.py, uwb_frame.py

### Community 16 - "json"
Cohesion: 0.16
Nodes (18): read_ranges(), _src(), test_audio_must_stay_inside_take(), test_const3_uses_train_mean_everywhere(), test_ctrl3(), test_last_take_symlink_escape_rejected_before_copy(), test_missing_split_not_silently_inferred(), test_refuses_overwrite() (+10 more)

### Community 17 - "convert_dataset"
Cohesion: 0.33
Nodes (3): osc_message(), convert_dataset(), PilotTests

### Community 18 - "Echo tag-1 long pilot — 16–17 December 2026"
Cohesion: 0.25
Nodes (7): B2: same main checkpoint, different validation controls, Commands, Data and scoring, Device check, Echo tag-1 long pilot — 16–17 December 2026, Listening files and verification, Original training records

### Community 20 - "1. Regenerating the synthetic set"
Cohesion: 0.22
Nodes (8): 1. Regenerating the synthetic set, 2. Plan: collecting real UWB recordings with Eman, Echo data expansion, Isolation safeguard (no audible output), Limitations, Real-time load and xruns, Validation the generator performs per take, What varies

### Community 21 - "echo_alignment_diagnostic.py"
Cohesion: 0.11
Nodes (16): main(), port_number(), sc_string(), analyze_series(), analyze_take(), derived_series(), discover_takes(), excess_frames() (+8 more)

### Community 25 - "frame"
Cohesion: 0.13
Nodes (3): frame(), FrameTests, SenderTests

### Community 26 - "Shared bell/gong stem: event representation design (design only)"
Cohesion: 0.29
Nodes (6): (a) What defines a strike, and what the log has, (b) Candidate representations for the existing trainer, (c) Recommended minimal first experiment, (d) What to log differently in real UWB recordings, (e) Open questions for Eman / Sentire, Shared bell/gong stem: event representation design (design only)

### Community 27 - "DanceAudioTest"
Cohesion: 0.22
Nodes (3): DanceAudioTest, rms_channels(), udp_port()

### Community 31 - "Control-audio alignment diagnostic (report only)"
Cohesion: 0.50
Nodes (3): Control-audio alignment diagnostic (report only), Limitations, Method

### Community 33 - "positions.py"
Cohesion: 0.13
Nodes (5): Controller, demo_positions(), demo_ranges(), main(), decode()

### Community 36 - "Echo pilot handoff"
Cohesion: 0.40
Nodes (4): Delegation record, Echo pilot handoff, Final verification and environment, Outcomes and review

## Knowledge Gaps
- **13 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Room` connect `TrackingTests` to `positions.py`, `numpy`, `Room`, `echo_alignment_diagnostic.py`, `.weights`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Should `numpy` be split into smaller, more focused modules?**
  _Cohesion score 0.07738095238095238 - nodes in this community are weakly interconnected._
- **Why does `record_take()` connect `numpy` to `positions.py`, `math`, `Capture`, `time`, `pathlib`, `.tick`, `json`, `TrackingTests`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **Should `math` be split into smaller, more focused modules?**
  _Cohesion score 0.08943089430894309 - nodes in this community are weakly interconnected._
- **Why does `Capture` connect `Capture` to `positions.py`, `pathlib`, `numpy`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._
- **Should `Meeting briefing: Interactive DDSP × Echo` be split into smaller, more focused modules?**
  _Cohesion score 0.14285714285714285 - nodes in this community are weakly interconnected._
- **Should `Capture` be split into smaller, more focused modules?**
  _Cohesion score 0.1437908496732026 - nodes in this community are weakly interconnected._