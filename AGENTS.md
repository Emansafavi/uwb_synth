# UWB Positioning System for DDSP Training

## Project Overview

This project is to create a room setup with UWB anchors and Raspberry Pi's communicating over UDP and OSC to create sound which is mapped to two participants moving in the room. The system must respond to both zones and interactions between the two tags.

## Project Goals

- Create a functional UWB positioning system for immersive audio experiences
- Enable recording of sufficient data to train a DDSP (Differentiable Digital Signal Processing) model
- Support research evaluation and eventual paper publication
- Provide comprehensive documentation in Obsidian vault

## System Architecture

### Hardware Components
- Local Ubuntu host with USB UWB anchor
- Two Raspberry Pi computers with UWB anchors (Bob and Alice)
- OSC communication for audio synthesis

### Software Components
- Python-based positioning system
- UDP communication between Pis and host
- OSC protocol for audio control
- Session capture functionality for data recording

## Implementation Context

As Clawy, a professional programmer with expertise in:
- Python development
- Git version control
- JavaScript and HTTP server setup
- System integration

This work is supervised by Eman, a Research Associate at the University, with the goal of:
1. Developing a functional positioning system
2. Recording sufficient data for DDSP training
3. Writing a research paper about the setup and evaluation

## Documentation Requirements

All documentation must be maintained in the project's Obsidian vault at `/home/dc/uwb_synth/.echo-vault/` to ensure proper tracking of:
- System architecture and implementation details
- Hardware setup procedures
- Calibration processes
- Data recording protocols for DDSP training
- Research methodology and evaluation criteria

## Next Steps

1. Implement the signal processing utility fix identified in the analysis
2. Verify full system functionality with both demo and live modes
3. Begin documentation in Obsidian vault
4. Establish data capture procedures for DDSP training
5. Prepare for research evaluation and paper writing

## Current Status

### Bug Status
- **Bug Fixed**: The signal processing utilities bug has been resolved
- File: `src/uwb_utils.py` (line 21) - Distance calculation now correctly divides instead of multiplies
- Fix applied: Replaced buggy implementation with correct division-based calculation
- Test verification: All unit tests now pass with correct expected values

### Testing Requirements  
- Run comprehensive test suite to ensure no regressions
- Verify all tracking functionality works correctly
- Test both demo mode (`./start demo`) and live mode scenarios

## Implementation Details

Based on my analysis, the main system files do NOT directly import `uwb_utils`. The `uwb_utils.py` file is only used in:
1. `tests/test_uwb_utils.py` - Test file
2. `demo_bug_fix.py` - Demo script for testing the bug fix

This means that the core positioning system (`positions.py`, `receiver_udp.py`, etc.) is not currently affected by this bug.

### Files That Need to Be Updated
1. `src/uwb_utils.py` - Replace with `src/uwb_utils_fixed.py` contents
2. Update `demo_bug_fix.py` if needed (it already has both buggy and fixed versions)

## Key Files to Monitor

### Critical Files:
- `src/uwb_utils.py` (buggy - needs replacement)
- `src/uwb_utils_fixed.py` (fixed version ready for use)
- `tests/test_uwb_utils.py` (test file that imports uwb_utils)
- `demo_bug_fix.py` (demo script with both versions)

### Documentation Files:
- `START_HERE.md` - Main usage instructions
- `room.json` - Room configuration
- `requirements.txt` - Dependencies