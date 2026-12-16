# Graph Report - uwb_synth  (2026-12-16)

## Corpus Check
- 28 files · ~15,768 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 1, .scd 1)

## Summary
- 319 nodes · 567 edges · 18 communities (11 shown, 7 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 17 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `bbf7b1d9`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- positions.py
- test_ingest.py
- TrackingTests
- test_ingest.py
- Meeting briefing: Interactive DDSP × Echo
- Capture
- test_dance_audio.py
- .test_two_tags_track_then_fade_when_ranges_stop
- ECHO UWB Dance
- export_mono.py
- Start the UWB immersion system
- Room
- inbox.md
- Proximity
- GRAPHIFY_HOOKS.md
- graphify-hook-update.sh
- install-graphify-hooks.sh

## God Nodes (most connected - your core abstractions)
1. `TrackingTests` - 18 edges
2. `Room` - 17 edges
3. `Capture` - 13 edges
4. `main()` - 13 edges
5. `export()` - 12 edges
6. `main()` - 12 edges
7. `RangeFilter` - 11 edges
8. `Controller` - 11 edges
9. `make_wav()` - 11 edges
10. `read_ranges()` - 10 edges

## Surprising Connections (you probably didn't know these)
- `SenderTests` --uses--> `RangeFilter`  [INFERRED]
  tests/test_ingest.py → range_filter.py
- `TrackingTests` --uses--> `Proximity`  [INFERRED]
  tests/test_tracking.py → positions.py
- `TrackingTests` --uses--> `Room`  [INFERRED]
  tests/test_tracking.py → positions.py
- `SessionCaptureTests` --uses--> `Capture`  [INFERRED]
  tests/test_session_capture.py → session_capture.py
- `TrackingTests` --uses--> `Controller`  [INFERRED]
  tests/test_tracking.py → positions.py

## Import Cycles
- None detected.

## Communities (18 total, 7 thin omitted)

### Community 0 - "positions.py"
Cohesion: 0.12
Nodes (4): demo_positions(), demo_ranges(), main(), read_ranges()

### Community 1 - "test_ingest.py"
Cohesion: 0.08
Nodes (10): main(), RangeFilter, accept_datagram(), main(), print_reading(), receive_ranges(), main(), start_state_server() (+2 more)

### Community 2 - "TrackingTests"
Cohesion: 0.09
Nodes (4): Controller, osc_message(), decode(), TrackingTests

### Community 3 - "test_ingest.py"
Cohesion: 0.06
Nodes (7): Handler, snapshot(), datagram(), frame(), FrameTests, ReceiverTests, SenderTests

### Community 4 - "Meeting briefing: Interactive DDSP × Echo"
Cohesion: 0.14
Nodes (13): Collaboration in brief, Echo and `uwb_synth`, Mapping controls across systems, Meeting briefing: Interactive DDSP × Echo, Open questions and next steps, Original versus clone, Proposed research direction, Recording and alignment (+5 more)

### Community 6 - "test_dance_audio.py"
Cohesion: 0.15
Nodes (3): DanceAudioTest, rms_channels(), udp_port()

### Community 9 - "ECHO UWB Dance"
Cohesion: 0.12
Nodes (14): Before recording, Check and share, During the take, Recording Echo for the Interactive DDSP collaboration, Start and stop a take, What is recorded?, Capture for DDSP, ECHO UWB Dance (+6 more)

### Community 10 - "export_mono.py"
Cohesion: 0.18
Nodes (7): export(), input_info(), main(), mix_chunk(), ExportTests, make_wav(), sample()

### Community 11 - "Start the UWB immersion system"
Cohesion: 0.33
Nodes (5): Audio and room checks, Before first use, Monitor and troubleshoot, Start everything, Start the UWB immersion system

### Community 12 - "Room"
Cohesion: 0.08
Nodes (6): Room, solve_2x2(), main(), port_number(), sc_string(), RecordTakeTests

### Community 13 - "inbox.md"
Cohesion: 0.40
Nodes (4): Day one - setting up, range_filter.py, serial_monitor.py, uwb_frame.py

## Knowledge Gaps
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Room` connect `Room` to `positions.py`, `TrackingTests`?**
  _High betweenness centrality (0.098) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `TrackingTests` (e.g. with `Controller` and `Proximity`) actually correct?**
  _`TrackingTests` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Should `positions.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12315270935960591 - nodes in this community are weakly interconnected._
- **Why does `Capture` connect `Capture` to `positions.py`?**
  _High betweenness centrality (0.077) - this node is a cross-community bridge._
- **Should `test_ingest.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07673469387755102 - nodes in this community are weakly interconnected._
- **Why does `TrackingTests` connect `TrackingTests` to `positions.py`, `Room`, `Proximity`?**
  _High betweenness centrality (0.067) - this node is a cross-community bridge._
- **Should `TrackingTests` be split into smaller, more focused modules?**
  _Cohesion score 0.09269162210338681 - nodes in this community are weakly interconnected._