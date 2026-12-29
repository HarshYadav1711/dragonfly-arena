# dragonfly-arena spec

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
| Observation noise | Gaussian, standard deviation 1.0 unit per axis, independent per dot and step |

Heading is in radians, 0 along +x, counterclockwise positive.

**Start.** The hunter gets a random position and heading. The prey starts at least 30 units away with a random heading. Nothing starts inside an obstacle.

**Walls and obstacles.** The hunter slides: the part of its motion into the surface is removed and its heading does not change. Prey and decoys bounce: their heading is reflected.

**Capture.** The episode ends as a capture when the hunter is within the capture radius of the true prey after a step. Otherwise it ends as a miss at 400 steps.

**Fleeing.** When the hunter is within the flee radius, the prey turns toward the direction directly away from the hunter, at up to its max turn rate. This replaces the scenario's own motion while it lasts. The prey uses the hunter's true position.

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

## Seeds and pairing

- Development seeds: 0-199. Test seeds: 10000-10999.
- A seed and scenario fix the starting layout, obstacles and every random draw. Layout, motion and noise use separate random streams, and the number of draws per step never depends on what the hunter does.
- **Pairing** means the same seed and scenario, so the same start and random draws. Because the prey flees, trajectories differ between controllers once the hunter gets close.

## Controllers

| Controller | Description | Test seeds |
|------------|-------------|------------|
| Dragonfly-inspired | design to be specified in a later step | all 1000 |
| Kalman baseline | constant-velocity Kalman filter with nearest-neighbour dot association, steering to a predicted intercept point | all 1000 |
| Pure pursuit | turns toward the nearest dot; holds 0 when there is none | all 1000 |
| LLM | local model (Ollama), prompted with the observation | 10000-10199 |

The dragonfly-inspired controller and the Kalman baseline get the same tuning budget on development seeds, and both budgets are reported.

**LLM protocol.** The model is queried every 10 steps (2 Hz) and the turn value is held in between. During evaluation the simulation pauses while the model answers, so the LLM is not penalised for latency; wall-clock latency is reported next to its results. An unparseable reply keeps the previous value (0 at the start) and is counted and reported. The model name, version and prompt are recorded with the results. LLM comparisons are paired on seeds 10000-10199 only.

## Success criteria

Fixed before any code.

For each scenario, over test seeds 10000-10999:

1. For each seed, `d = captured_dragonfly - captured_kalman`, which is -1, 0 or 1.
2. The statistic is the mean of `d`: the paired capture-rate difference.
3. Its 95% confidence interval is a percentile bootstrap over seeds, 10,000 resamples, bootstrap random seed 0.

**The dragonfly-inspired controller counts as better than the Kalman baseline in a scenario only if that 95% interval is entirely above zero.** If the interval includes zero, it is not shown to be better. If it is entirely below zero, it is worse.

All five scenarios are reported, wins and losses alike. No pooled score replaces the per-scenario verdicts. The five intervals are not corrected for multiple comparisons, and the report says so.

## Live demo

One view: a pygame window (`demo.py`). A browser page is not built. The view shows only what is being computed now. A recording, if ever shown, is labelled as a recording. While the simulation is paused waiting for the LLM, the view says so.
