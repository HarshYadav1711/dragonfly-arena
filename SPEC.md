# dragonfly-arena spec, version 2

Version 1 is kept unchanged in [SPEC-v1.md](SPEC-v1.md), and its results stay as reported. **Version 2 was prompted by the version 1 results** (development seeds): most scenarios were at or near the ceiling, so they could not tell controllers apart, and every LLM reply turned the same way. Those results, including the dragonfly-inspired controller's, had been seen before version 2 was written. The difficulty of each scenario was then chosen with the Kalman baseline alone ([Difficulty](#difficulty)). No test seed had been run.

A 2D hunting game. One hunter, one true prey. Controllers see only noisy, unlabeled dots and steer by turning.

## World

| Item | Value |
|------|-------|
| Arena | 100 x 100 units, origin bottom-left, y up, solid walls, no wrapping |
| Time step | 0.05 s (20 steps/s) |
| Episode limit | 20 s (400 steps) |
| Hunter speed | 15 units/s, fixed |
| Hunter max turn rate | 4 rad/s |
| Prey speed | 10.5 units/s (0.7 x hunter), fixed |
| Prey max turn rate | 3 rad/s |
| Capture radius | 2 units, centre to centre, hunter to true prey |
| Flee radius | 15 units |
| Observation noise | Gaussian per axis, independent per dot and step; standard deviation set by the scenario's [difficulty](#difficulty) |
| Dropouts and jinking | set by the scenario's [difficulty](#difficulty) |

Heading is in radians, 0 along +x, counterclockwise positive.

**Start.** The hunter gets a random position and heading. The prey starts at least 30 units away with a random heading. Nothing starts inside an obstacle.

**Walls and obstacles.** The hunter slides: the part of its motion into the surface is removed and its heading does not change. Prey and decoys bounce: their heading is reflected.

**Capture.** The episode ends as a capture when the hunter is within the capture radius of the true prey after a step. Otherwise it ends as a miss at 400 steps.

**Fleeing.** When the hunter is within the flee radius, the prey turns toward the direction directly away from the hunter, at up to its max turn rate. This replaces the scenario's own motion while it lasts. The prey uses the hunter's true position.

**Jinking.** The direction it flees toward is off by an angle drawn uniformly from [-jink, jink] rad, redrawn every 10 steps (0.5 s).

**Dropouts.** For each block of 10 steps, the prey and each decoy are independently missing from the observation with the dropout probability. False dots do not drop out.

## Observation

Each step a controller receives exactly:

- its own position `(x, y)` and heading, without noise
- a list of dot positions `[(x, y), ...]`, noisy, shuffled every step, with no labels, IDs or velocities

The list may be empty. Arena size, speeds and turn rates are known constants. Controllers are not told the scenario, the obstacle positions or which dot is the prey. One parameter set per controller covers all scenarios. Controllers may keep memory within an episode, never across episodes.

## Action

One number `turn` in [-1, 1]: the fraction of the hunter's max turn rate, positive is counterclockwise. Values outside the range are clipped. A non-finite value counts as 0. Speed is not controllable.

## Scenarios

| # | Name | Prey motion when not fleeing | Extra |
|---|------|------------------------------|-------|
| 1 | Straight prey | constant heading | none |
| 2 | Turning prey | turn rate drawn uniformly from [-1.5, 1.5] rad/s, redrawn every 1-3 s | none |
| 3 | Hidden behind obstacles | as 2 | 5 circular obstacles, radius 4-8, not overlapping |
| 4 | False dots | as 2 | 10 false dots, placed uniformly at random anew each step |
| 5 | Similar moving dots | as 2 | 4 decoys |

- **Obstacles** block both movement and sight. The prey dot is missing while the segment from hunter to prey crosses an obstacle.
- **Decoys** have the prey's speed, motion rule, bounce and noise, but **do not flee**. Touching a decoy or a false dot does nothing. A controller therefore has two cues that separate the prey from a decoy: the prey reacts to the hunter, and a dot the hunter reaches without ending the episode is not the prey.

## Difficulty

A fixed ladder of 11 levels, k = 0 to 10: noise standard deviation 1.0 + 0.5k units, dropout probability 0.07k, jink 0.25k rad. Level 0 is the version 1 world and reproduces its episodes exactly. Speeds do not change, because controllers know them and are not told the scenario.

| Scenario | Level | Noise SD | Dropout | Jink (rad) | Kalman capture, seeds 0-199, retuned for this choice |
|---|---|---|---|---|---|
| 1 Straight prey | 7 | 4.5 | 0.49 | 1.75 | 75.0% |
| 2 Turning prey | 6 | 4.0 | 0.42 | 1.50 | 74.5% |
| 3 Hidden behind obstacles | 6 | 4.0 | 0.42 | 1.50 | 78.0% |
| 4 False dots | 1 | 1.5 | 0.07 | 0.25 | 62.0% |
| 5 Similar moving dots | 1 | 1.5 | 0.07 | 0.25 | 70.0% |

**Rule, fixed before the first calibration run** (`calibrate.py`, record in `calibration.json`): a scenario takes the first level at which Kalman captures at most 80% of development seeds, screened with its version 1 parameters. Kalman is then retuned on the chosen levels, and any scenario still above 80% moves up one level until none is. A level below 40% would be reported, not adjusted; none was. The retuned parameters were thrown away. The calibration does not load the dragonfly-inspired controller.

**Limits.** The choice was not blind: the version 1 results were known. The Kalman baseline watches for fleeing and the dragonfly-inspired controller does not, so a harder, jinking prey may affect the two differently.

## Seeds and pairing

- Development seeds: 0-199. Test seeds: 10000-10999.
- A seed and scenario fix the starting layout, obstacles and every random draw. Layout, motion, noise, dropouts and jinking use separate random streams, and the number of draws per step never depends on what the hunter does.
- **Pairing** means the same seed and scenario, so the same start and random draws. Because the prey flees, trajectories differ between controllers once the hunter gets close.

## Controllers

| Controller | Description | Test seeds |
|------------|-------------|------------|
| Dragonfly-inspired | design to be specified in a later step | all 1000 |
| Kalman baseline | constant-velocity Kalman filter with nearest-neighbour dot association, steering to a predicted intercept point | all 1000 |
| Pure pursuit | turns toward the nearest dot; holds 0 when there is none | all 1000 |
| LLM | local model (Ollama), prompted with the observation | 10000-10199 |

Every tuned controller (dragonfly-inspired, Kalman, proportional navigation, simple chase) is retuned on version 2 development seeds with the same budget: 300 random trials (900 in the [second, final round](#second-tuning-round)) screened on seeds 0-49, the best 20 re-run on seeds 0-199. Budgets are reported. Pure pursuit has no parameters.

**Search ranges widened for version 2 (2026-12-29).** Made before any version 2 retuning results existed. The only version 2 capture rates seen until then were the calibration's (Kalman). The version 1 ranges were set for noise SD 1.0 and no dropouts, so every range of every tuned controller was checked against the hardest version 2 levels (noise SD 4.5, dropout 0.49), with one standard per kind of parameter:

- **Noise estimate:** must include the largest noise SD.
- **Distance for linking a dot to the last position:** must reach the 99th percentile of the distance between two noisy dots of the same prey (19.3 units), plus the prey's movement between observations (0.5 units at 20 Hz, 5.25 at 2 Hz).
- **Time for bridging a missing prey:** must reach 80 steps. A dropout that has started lasts more than 7 blocks (70 steps) with probability 0.49^7 = 0.7%. Occlusion is not counted.

| Parameter | Controller | 20 Hz | 2 Hz (calls) | Reason |
|---|---|---|---|---|
| `r` | Kalman, proportional navigation | 0.5-2.0 to 0.5-6 | same | noise estimate |
| `gate` | simple chase | 1-20, unchanged | 1-20 to 1-25 | linking distance |
| `match_radius` | dragonfly-inspired | 2-8 to 2-20 | 2-20 to 2-25 | linking distance |
| `max_coast` | simple chase | 1-60 to 1-80 | 1-6 to 1-8 | bridging time |
| `coast_steps` | dragonfly-inspired | 4-8 to 4-80 | 0-2 to 0-8 | bridging time; one dropout block is 10 steps, longer than the old limit |

All other ranges are unchanged. The tracker's `gate` is measured in units of its own uncertainty, so it follows `r`. `max_coast` (Kalman, proportional navigation) and `max_miss` (dragonfly-inspired) already reach 80 steps, and `sigma` (up to 15) already covers the noise. `window` and `lag` were not widened: the prey changes direction every 0.5-3 s, so it is not clear that longer memory is needed. The other ranges are not set by noise or dropout.

The dragonfly-inspired search also gained `prime_sd` (selection's tolerance around the predicted path, fixed at 1.5 in version 1): 0.5-8 at 20 Hz, 0.5-20 at 2 Hz. It is inside the same 300 trials.

**Limit:** the difficulty levels were calibrated with Kalman's `r` capped at 2.0. The levels are not changed, so the retuned Kalman may capture more than 80% in some scenarios.

### Second tuning round

**Decided on 2026-12-30, after seeing the first version 2 results**, including every controller's development-seed capture rates and the dragonfly-inspired controller's differences from the baselines. No test seed had been run. The first round (300 trials) and its results are at commit `6f26f01`. **The second round is the final tuning round:** no parameter, range or budget changes after it, whatever it shows.

Why: the first round's Kalman captured less in scenarios 1-3 (61%, 68.5%, 62%) than the parameters of the calibration's retune (75%, 74.5%, 78%), with a lower mean (70.7% against 71.9%), so 300 trials had not found its best; and eleven chosen values sat at the edge of their range.

- **Budget:** 900 random trials per controller and rate, screened on seeds 0-49, the best 20 re-run on seeds 0-199. Same for all.
- **Extra candidates:** each controller's version 1 and first-round version 2 best settings, and for Kalman the calibration's last retune (rebuilt and checked against `calibration.json`), are screened and always re-run on seeds 0-199 next to the 20 finalists. Version 1 never tuned at 2 Hz and the calibration was 20 Hz only, so 2 Hz has the first-round settings alone.
- **Edges:** every chosen value within 5% of the edge of its range had that bound doubled (upper edge) or halved (lower edge), unless it is a natural limit. Natural limits: `lag` = 1 (the shortest possible) and `lead` = 0 (no interception lead).

| Rate | Controller | Parameter | First round | Second round |
|---|---|---|---|---|
| 20 Hz | proportional navigation | `q` | 1-200 | 1-400 |
| 20 Hz | proportional navigation | `stick` | 0-30 | 0-60 |
| 20 Hz | proportional navigation | `gain` | 0.5-20 | 0.5-40 |
| 20 Hz and 2 Hz | Kalman | `confirm` | 2-6 | 2-12 |
| 2 Hz | simple chase | `grow` | 0-20 | 0-40 |
| 2 Hz | proportional navigation | `gain` | 0.05-2 | 0.05-4 |
| 2 Hz | dragonfly-inspired | `match_radius` | 2-25 | 1-25 |
| 2 Hz | dragonfly-inspired | `window` | 4-8 | 4-16 |

The 2 Hz proportional navigation search inherits the new `q` and `stick` ranges, as it inherits every range it does not override.

**2 Hz table.** A second table holds every controller to the LLM's rate: it observes and acts every 10 steps and holds the turn in between. Each tuned controller is retuned for this rate with the same budget. Ranges that count calls, per-call distances and proportional gains are rescaled; the rule and ranges are in `tune.py` and `tune_dragonfly.py`. This table is secondary: the success criterion uses the 20 Hz controllers.

**Direction gate.** The LLM enters no comparison until it turns the right way on at least 32 of 40 fixed states (`gate.py`): one noiseless unlabeled dot, 30 to 150 degrees left (20 states) or right (20) of the heading. A zero, invalid or late reply is wrong. Prompts and models are tried on a separate set of 40 practice states. `evaluate.py` refuses to run the LLM without a recorded pass for the same model, options and prompt. If nothing passes, the LLM is left out and reported as failing the gate.

**LLM protocol.** The model is queried every 10 steps (2 Hz) and the turn value is held in between. During evaluation the simulation pauses while the model answers, so the LLM is not penalised for latency; wall-clock latency is reported next to its results. The model may reason first, in at most 200 tokens; only a last line of the form `ANSWER: <number>` is read. An unparseable reply keeps the previous value (0 at the start) and is counted and reported. The model name, version and prompt are recorded with the results. LLM comparisons are paired on seeds 10000-10199 only.

**Hosted models (added 2026-12-29, beyond the approved plan).** The plan had one LLM, run locally with no paid calls. Two hosted free-tier models are now also put to the direction gate: `gemini-helium` (Gemini API, thinking level medium) and `groq:openai/gpt-oss-120b` (through a local FreeLLMAPI proxy, reasoning effort medium). No test seed had been run. Controllers, scenarios and tuned parameters are unchanged.

- Same states, prompt and pass mark for both. The reply limit is 4096 tokens including thinking, not the 200 above. Sampling settings are left at the provider's defaults, so a run may not reproduce.
- Every reply's served model is logged. A reply whose served model differs from the pinned one or is missing, a proxy fallback or cache hit, or any failed or late call stops the run; a late call is not scored as wrong. The served model is what the API or proxy reports.
- A hosted model gets the 40 final states only after a practice pass, and once. A final run that stops part way counts as used.
- LLM episodes for a model that passes need a separate decision.

**Hosted gate results (2026-12-29).**

- `groq:openai/gpt-oss-120b` passed: 40/40 on practice and 40/40 on the single final run (pass mark 32), no invalid replies, median latency 1.31 s and 1.49 s, every reply reported as served by `groq/openai/gpt-oss-120b` (`gate_result_freellmapi.json`). The gate shows only that it turns the right way toward one noiseless dot, not that it can catch prey.
- **Its episodes were not run, because of the free limits.** The protocol needs up to 40,000 calls (1,000 episodes), about 68 million tokens. Groq's published 100 requests and 200,000 tokens a day (the page does not clearly say these are the free-plan figures) allow about 100 calls a day, so about 400 days. It therefore appears in no capture-rate comparison.
- `gemini-helium` has no score: its one practice run stopped on the second call with HTTP 503 (high demand). The one reply received was served by `gemini-helium`. It was not rerun and never saw the final states.

## Success criteria

Fixed before any code, and unchanged in version 2.

For each scenario, over test seeds 10000-10999:

1. For each seed, `d = captured_dragonfly - captured_kalman`, which is -1, 0 or 1.
2. The statistic is the mean of `d`: the paired capture-rate difference.
3. Its 95% confidence interval is a percentile bootstrap over seeds, 10,000 resamples, bootstrap random seed 0.

**The dragonfly-inspired controller counts as better than the Kalman baseline in a scenario only if that 95% interval is entirely above zero.** If the interval includes zero, it is not shown to be better. If it is entirely below zero, it is worse.

All five scenarios are reported, wins and losses alike. No pooled score replaces the per-scenario verdicts. The five intervals are not corrected for multiple comparisons, and the report says so.

## Live demo

One view: a pygame window (`demo.py`). A browser page is not built. The view shows only what is being computed now. A recording, if ever shown, is labelled as a recording. While the simulation is paused waiting for the LLM, the view says so.
