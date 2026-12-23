# Listening check

Download `contact-d-listening.zip`. The same explanation is inside it.

```text
CONTACT D: ORIGINAL SYNTH vs TRAINED MODEL - LISTENING CHECK

The models were trained on your simulated uwb_synth recordings. Each model imitates one sound
from the control data. Please check whether it still sounds and behaves like your instrument.

FILE NAMES:  <scenario>_take<ID>_<sound>_<version>.flac
Example:     02_gong_dropout_take023_shared_2_model.flac

1. SCENARIO - a few seconds cut from one recording ("take") of two simulated participants.
   All files of a scenario cover exactly the same seconds.
   01_gong          two gong strikes, about 1.4 and 4.1 s                       5 s
   02_gong_dropout  tracking lost (silence, about 1.2-2.0 s), then a gong       6 s
   03_false_gong    NO gong at all. The name is left over: an older model,
                    not included here, invented a gong at this point            4.5 s
   04_movement      the participants move around                                5 s
   05_sustained     a held, fairly steady passage                               5 s
   06_silence       short tracking loss, about 1.7-2.1 s                        4 s
   07_zone_change   participants enter other room zones, voices change timbre   5 s
   Scenario names mostly describe the shared sound. The voice files have no gong.

2. SOUND
   voice0   participant 1's own sound    controlled by room zone, position, speed
   voice1   participant 2's own sound    the same, for them
   shared   the sound they make together, with gong   controlled by their distance
   all      voice0 + voice1 + shared, mixed with the synth's gains, no limiter

3. VERSION
   1_original   your synth: what the model should imitate
   2_model      the trained model, rendered offline
   3_live       the model running in SuperCollider (shared only, scenarios 01-06, mono)

SUGGESTED ORDER
   a) shared in 01 and 02: compare 1_original, 2_model, 3_live
   b) voice0 and voice1 in 07: original against model
   c) all: does the mix sound like the installation?

PLACES WORTH A CLOSE LISTEN (seconds from the start of the file)
   06_silence voice0        2.00-2.15  short stop/restart, largest voice error
   02_gong_dropout voice1   1.55-2.00  release, silence, restart
   04_movement voice0       2.6-2.8    glass tone slightly loud; pulse from 3.25
   07_zone_change voice1    1.35, 3.2-3.6, 4.25-4.7   timbre changes, quick pitch steps
   07_zone_change voice0    0.4-0.45, 2.35, 4.4       change to pad, pitch steps
   06_silence shared        1.65-2.15  model stops late
   02_gong_dropout shared   1.2-2.0, 2.25             dropout, then gong
   Clicks at the start or end of a file come from the hard cuts, not from the model.

QUESTIONS FOR YOU
   - Do the model versions behave like your instrument in each scenario?
   - Are the gong attack and decay right?
   - Are the silences and restarts right?

WHAT THESE RECORDINGS DO NOT SHOW
   - Synthetic data only; no real sensors or speakers.
   - The takes used here also selected the model checkpoints, so this is not a held-out test.
   - Much is built into the models, not learned: pitches, voice scale and modulation rates,
     and the shared sound's bell pulse timing.
   - The shared model is told when the gong strikes (from the tracker rule); it learns
     the gong's sound, not when to strike.
   - By our preset criteria the voice models do not count as passing: too few pauses to
     test pause behaviour (both), stereo image untestable (voice0).
   - The shared model passes its streaming check only after a fix made after it first failed.
   - The separate bell and gong strikes (/uwb/strike) are not modelled.
```
