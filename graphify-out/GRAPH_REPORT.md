# Graph Report - uwb_synth  (2026-12-14)

## Corpus Check
- 27 files · ~14,361 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 1, .scd 1)

## Summary
- 305 nodes · 554 edges · 25 communities (10 shown, 15 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 17 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `72c9634a`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- positions.py
- test_ingest.py
- TrackingTests
- snapshot
- .fit
- Capture
- test_dance_audio.py
- frame
- ECHO UWB Dance
- export_mono.py
- Start the UWB immersion system
- record_take.py
- inbox.md
- Capture
- Proximity
- test_tracking.py
- Controller
- TagTrack
- Room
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
7. `make_wav()` - 11 edges
8. `Controller` - 11 edges
9. `RangeFilter` - 11 edges
10. `read_ranges()` - 10 edges

## Surprising Connections (you probably didn't know these)
- `TrackingTests` --uses--> `Controller`  [INFERRED]
  tests/test_tracking.py → positions.py
- `TrackingTests` --uses--> `Proximity`  [INFERRED]
  tests/test_tracking.py → positions.py
- `SenderTests` --uses--> `RangeFilter`  [INFERRED]
  tests/test_ingest.py → range_filter.py
- `TrackingTests` --uses--> `Room`  [INFERRED]
  tests/test_tracking.py → positions.py
- `SessionCaptureTests` --uses--> `Capture`  [INFERRED]
  tests/test_session_capture.py → session_capture.py

## Import Cycles
- None detected.

## Communities (25 total, 15 thin omitted)

### Community 0 - "positions.py"
Cohesion: 0.15
Nodes (4): demo_positions(), demo_ranges(), main(), read_ranges()

### Community 1 - "test_ingest.py"
Cohesion: 0.07
Nodes (13): main(), RangeFilter, accept_datagram(), main(), print_reading(), receive_ranges(), main(), start_state_server() (+5 more)

### Community 3 - "snapshot"
Cohesion: 0.12
Nodes (3): Handler, snapshot(), ReceiverTests

### Community 6 - "test_dance_audio.py"
Cohesion: 0.11
Nodes (3): DanceAudioTest, rms_channels(), udp_port()

### Community 7 - "frame"
Cohesion: 0.13
Nodes (3): frame(), FrameTests, SenderTests

### Community 9 - "ECHO UWB Dance"
Cohesion: 0.12
Nodes (14): Before recording, Check and share, During the take, Recording Echo for the Interactive DDSP collaboration, Start and stop a take, What is recorded?, Capture for DDSP, ECHO UWB Dance (+6 more)

### Community 10 - "export_mono.py"
Cohesion: 0.15
Nodes (8): export(), input_info(), main(), mix_chunk(), osc_message(), ExportTests, make_wav(), sample()

### Community 11 - "Start the UWB immersion system"
Cohesion: 0.33
Nodes (5): Audio and room checks, Before first use, Monitor and troubleshoot, Start everything, Start the UWB immersion system

### Community 12 - "record_take.py"
Cohesion: 0.23
Nodes (4): main(), port_number(), sc_string(), RecordTakeTests

### Community 13 - "inbox.md"
Cohesion: 0.40
Nodes (4): Day one - setting up, range_filter.py, serial_monitor.py, uwb_frame.py

## Knowledge Gaps
- **15 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Room` connect `Room` to `positions.py`, `TrackingTests`, `.fit`, `record_take.py`, `test_tracking.py`, `Controller`, `.weights`?**
  _High betweenness centrality (0.107) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `TrackingTests` (e.g. with `Controller` and `Proximity`) actually correct?**
  _`TrackingTests` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Should `test_ingest.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07049180327868852 - nodes in this community are weakly interconnected._
- **Why does `Capture` connect `Capture` to `positions.py`, `Capture`?**
  _High betweenness centrality (0.084) - this node is a cross-community bridge._
- **Should `snapshot` be split into smaller, more focused modules?**
  _Cohesion score 0.125 - nodes in this community are weakly interconnected._
- **Why does `TrackingTests` connect `TrackingTests` to `positions.py`, `Proximity`, `test_tracking.py`, `Controller`, `Room`, `.tick`?**
  _High betweenness centrality (0.073) - this node is a cross-community bridge._
- **Should `test_dance_audio.py` be split into smaller, more focused modules?**
  _Cohesion score 0.10952380952380952 - nodes in this community are weakly interconnected._