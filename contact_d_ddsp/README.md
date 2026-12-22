# Contact D DDSP: first trained model

DDSP training, evaluation and rendering code for the shared Contact D sound of this
repository's instrument (synth source frozen at `811bca4`).
Developed in `buscon/interactive_ddsp`, copied here on 2026-12-22.

Only the shared mono Contact D sound is modelled. The participants' own voices, the
`/uwb/strike` sounds and the other contact gongs are not trained yet.

## Contents

- `scripts/contact_d/`: data audit (`readiness.py`), loader, model, trainer, evaluation, rendering
- `configs/contact_d.yaml`: training configuration
- `tests/contact_d/`: tests on synthetic fixtures (no dataset needed)
- `docs/contact_d/MILESTONE_20261222.md`: results, limits and how to reproduce (start here)
- `docs/contact_d/`: interface, preregistration, data audit, incidents
- `docs/ECHO_DDSP_TRAINING_HANDOUT.md`: general training guidance, written before this run

Needs Python 3.12 with torch, numpy, soundfile, matplotlib, PyYAML and pytest.

```bash
cd contact_d_ddsp
python3 -m pytest -q tests/contact_d
```

## Files that are not in the repository

Models and audio are too large for the repository. They are on Marcello's Linux
workstation; ask him for copies.

| What | Location |
|---|---|
| 2ch checkpoint | `~/contact-d-v3-runs/train-2ch/best.pt` (sha256 `36a2eaab...aff7610`) |
| 3ch checkpoint | `~/contact-d-v3-runs/train-3ch/best.pt` (sha256 `85fc3847...ace02d36`) |
| All validation renders | `~/contact-d-v3-runs/listen-2ch/`, `~/contact-d-v3-runs/listen-3ch/` |
| Short listening selection | `~/contact-d-v3-runs/selection/` |
| Training logs and evaluation | `~/contact-d-v3-runs/train-*/`, `~/contact-d-v3-runs/eval-*.json` |
| Datasets D1 and D2 | `UWB_D_20261220T182624Z`, `UWB_D2_20261221T102519Z` under `~/Documents/uwb_synth/` |

D1 takes 025-030 are sealed test takes: do not open them without agreement.

## Listening files from now on

Every generated audio set uses the same naming and folder pattern, scenario order and
time windows, and includes all interaction scenarios with all OSC streams and sounds,
both together and each one alone.
