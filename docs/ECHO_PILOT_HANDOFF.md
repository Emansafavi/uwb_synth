# Echo pilot handoff

Integration branch: `orch/echo-pilot`, based on `recording-mono-graphify`
at `65b8b13`. Nothing in this orchestration is pushed or merged into the
starting branch. The separate `interactive_ddsp` import fix remains at
`b3c4283` on `orch/echo-pilot-1-imports`; its protected checkout has not been
merged into. The user decides whether to integrate that fix.

## Outcomes and review

- Alignment: `ECHO_ALIGNMENT_DIAGNOSTIC.md` reports no identifiable lag; this
  neither proves nor disproves alignment. No timing shift was applied.
- Data: `ECHO_DATA_EXPANSION.md` describes 12 new synthetic takes and a
  nine-train/three-validation dataset. Capture used isolated dummy JACK at a
  1024-frame period; timing precision is limited.
- Events: `ECHO_SHARED_EVENTS_DESIGN.md` is a design, not an implementation.
- Training and listening files: `ECHO_LONG_PILOT_REPORT.md` records all six
  runs, baselines, checkpoints, reconstructed audio and caveats. Full-system
  control sensitivity cannot be attributed to learned conditioning alone,
  because controls also enter a deterministic pseudo-f0 pathway. Validation
  uses one synthetic take, not an independent test.

Local run artifacts and handout are in the ignored directory
`/home/marcello/Documents/uwb_synth/recordings/synthetic_pilot_20261216/`;
they are not committed or backed up by this branch. Listening files are under
`echo_long_pilot_recheck_20261217/`. Check audible chunk joins and level
differences. The CPU/CUDA loss difference remains incompletely explained.

## Delegation record

| Work | Agent / model | Result |
|---|---|---|
| Initial plan review | researcher-opus / claude-agent/opus | Approved with changes |
| Trainer imports | general / claude-agent/sonnet | `b3c4283` in separate repository |
| Alignment | general / claude-agent/sonnet | `f6a866c` |
| Expansion | general / claude-agent/sonnet | `6829691` |
| Event design | researcher-opus / claude-agent/opus | `c473fc5` |
| Initial pilot execution | general / claude-agent/sonnet | Six runs completed; session interrupted before handoff |
| Pilot completion and hardening | general / openai/gpt-6.3-astra | `b0a4312`, `dfbc0f9`, `afb3fe8` |
| Independent results, tool and fix reviews | general / openai/gpt-6.3-astra | Audited results; reviewed and verified safeguards |
| Integration verification | general / openai/gpt-6.3-astra | 93 passed, 4 failed, 115 subtests passed in the DDSP Python 3.10 environment; see below |

Claude was used with the user's earlier approval. On 17 December the user
changed the instruction to OpenAI agents only; subsequent delegated work used
OpenAI. The independent results audit was therefore OpenAI, not Opus.

## Final verification and environment

The full suite in the DDSP Python 3.10 environment had four failures: the
alignment CLI test needs Matplotlib, which is not installed there, and three
pre-existing ingest tests use `unittest.TestCase.enterContext`, which needs
Python 3.11 or newer. Under system Python 3.12, all ten alignment tests and all
seven ingest tests passed. The whitespace check passed. The independent
review also checked the saved B2 averages and all 12 reconstructed WAVs.
