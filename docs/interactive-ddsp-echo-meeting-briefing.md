# Meeting briefing: Interactive DDSP × Echo

**Meeting:** 11 December 2026. **Status update:** 14 December 2026.

## Collaboration in brief

The collaboration will explore whether **sound mappings learned from one interactive system can be transferred to another by swapping DDSP models**. Sentire and the planned Echo sonification provide two related but distinct settings for investigating this: both involve proximity, but they differ in their tracking, interactions and sound design.

The central question emerging from the meeting is:

> **When a DDSP model trained on one interactive system is used in another, does the resulting relationship between participants’ actions and sound remain understandable and intuitive?**

The study design is **not yet settled**. The conversation moved between validating a model against its original system and evaluating transfers between the two systems. Both may be valuable, but they answer different questions.

## Systems and current status

### Sentire and Interactive DDSP

Interactive DDSP learns a relationship between time-varying controls and audio. For Sentire, the discussed interaction includes a continuous proximity response, a touch event and behaviour associated with sustained touch.

A recent generated example sounded very close to the Sentire recording during the meeting. However, this was an **informal impression on laptop speakers**, and Marcello explicitly wanted to verify the files and results before relying on it. It is not yet evidence that the model faithfully reproduces the original sound or interaction.

A basic test of loading an earlier, monophonic model in SuperCollider had worked using an external UGen. The newer model and the complete live setup still require proper testing.

### Echo and `uwb_synth`

Eman’s planned sonification uses **two UWB tags and three anchors** to estimate participants’ positions. The `uwb_synth` prototype maps position and movement to individual sounds and proximity between participants to shared events. It can record control data, timing markers and separate audio stems for later training.

The present status is important:

- **`uwb_synth` was implemented on 14 December in a separate project**, after the meeting; it is not implemented in the Echo repository currently open.
- Its room geometry, tracking hardware, calibration and headphone routing still require installation checks.
- The complete live setup has not yet been verified in the room.
- Its current sounds and interaction thresholds are prototype choices, open to redesign.
- Its capture path provides material for DDSP work, but it does not yet include a DDSP training pipeline.

## Proposed research direction

The most focused direction discussed was to examine transfer between **two proximity-based interactive systems**, rather than claim broad generalization to arbitrary instruments or sensor types.

The collaboration's direction is to exchange models and study them in the other system:

1. The Sentire team trains a model on Sentire’s control–audio mapping and shares it with the Echo partner.
2. The Echo team trains another model on an Echo/`uwb_synth` mapping once suitable recordings exist and shares it with the Sentire partner.
3. Each partner studies the other’s model on their own interactive system, potentially alongside other conditions.
4. Participants are asked about their experience using the systems—not only listening to recordings.

One possible design mentioned in the meeting was to run comparable, UX-focused sessions in both Echo and Sentire, using the same questionnaire, and to vary or counterbalance the order of the models. Possible comparisons include each system’s own model versus the partner’s model, or an original system versus its clone; these are suggestions, not agreed conditions. The participants, setting, playback, order, roles, timing, consent, data sharing and procedure remain open.

A successful transfer would be a finding about these systems and conditions. **Two related systems alone would not establish generalization across interactive systems generally.**

## What should be evaluated?

The discussion distinguished two questions that should not be collapsed into one:

| Question | What it concerns |
|---|---|
| **Does the model reproduce its source mapping?** | Whether the model responds appropriately to controls and produces sound resembling the original system. |
| **Does the mapping transfer usefully?** | Whether people can understand and use the interaction when the learned mapping is driven by another system. |

Eman emphasized that **interaction matters independently of sonic resemblance**: even if a recording sounds close to the original, the clone should respond meaningfully as someone uses it. Marcello emphasized that transferring a learned mapping to another system is the wider motivation and potentially the more interesting research contribution.

Possible participant questions included:

- Is the relationship between your movement and the sound understandable?
- Does producing or changing the sound feel intuitive?
- Can you predict or deliberately influence what happens?
- How does the experience differ between model conditions?

These are initial ideas, not a finalized questionnaire. “Intuitive” in particular needs a more precise operational definition.

For a UX-focused study, possible dimensions to compare across model conditions include perceived agency and control, predictability of the action–sound relationship, ease of learning, engagement or enjoyment, and perceived sonic quality. Short exploratory tasks followed by common questions and open-ended feedback could help distinguish these dimensions. The tasks, measures and comparison conditions remain to be agreed; sonic resemblance alone is not a measure of user experience.

### Original versus clone

There was **no final agreement** on whether the original-versus-clone comparison should be a participant-study condition.

Marcello suggested first checking the apparent sonic similarity through a blind test, then deciding how much emphasis to place on that comparison. Eman argued that the clone’s *interaction* should also be checked, even if the sounds are difficult to distinguish. A useful distinction for planning is that an informal or developer blind-listening test could inform sonic-fidelity assessment, but it would not by itself establish interactive equivalence.

## Technical and design issues raised

### Mapping controls across systems

Even where both systems represent proximity, their control signals may differ in range, direction, timing, smoothing and response curve. Those differences could change how the same model feels. The project therefore needs to specify **which Echo signals drive which model inputs**, and how they are scaled or transformed.

Sentire’s behaviours were discussed as proximity, touch onset and sustained touch. The meeting proposed exposing these as separate controls to offer more flexibility—for example, allowing a receiving system to use or trigger them differently. This is a **design and training question to investigate**, not a demonstrated capability of the existing model.

Separating control signals also does not necessarily mean separating the generated sound into independent components. The meeting recognized that distinction.

### Recording and alignment

Training requires paired control and audio data with reliable alignment. The implemented `uwb_synth` capture path provides for controller ticks, OSC messages, audio stems and sample-clock markers; recording in the intended setup, these outputs and their adaptation to the Interactive DDSP data contract still need to be checked.

There was some uncertainty during the meeting about how data reached SuperCollider. The subsequent `uwb-synth` overview clarifies that its controller sends **OSC at 20 Hz**. MIDI was discussed as a possible way to represent multiple controls, but no switch was agreed, and multiple control signals do not in themselves require MIDI.

### Sound and interaction design

The collaborators discussed simplifying Echo’s playback—for example, using room speakers instead of separate headphones—and possible interactions based on participant-to-participant and participant-to-anchor proximity. These were **ideas, not decisions**. Echo’s eventual mapping should be designed for its own experience rather than merely copying Sentire.

## Open questions and next steps

1. **Verify the Sentire example.** Check the provenance of the recording and generated files, listen under appropriate conditions and assess both sound and response to controls.
2. **Specify the study conditions.** The partners plan reciprocal model exchange; decide what each transferred model is compared against and whether original-versus-clone is a separate evaluation or a study condition.
3. **Make `uwb_synth` room-ready.** Verify anchors and tags, measure and calibrate the space, and check tracking, playback routing and readiness for recording.
4. **Design and record an Echo mapping.** Define the interaction, capture labelled control–audio sessions and verify alignment before training.
5. **Specify the transfer interface.** Identify model inputs, their meaning and transformations; investigate control equivalence across systems and whether proximity, touch and sustained touch need separate controls.
6. **Test deployment and evaluation.** Verify the relevant DDSP models in SuperCollider, then develop an interactive protocol and questionnaire. Decide participants, setting, playback, condition order, partner roles, timing, consent and data sharing.

**For your review:** the main unresolved decision is how prominently to include the *original-versus-clone* benchmark alongside the *cross-system transfer* study. The meeting identifies both as relevant, but does not settle their roles.
