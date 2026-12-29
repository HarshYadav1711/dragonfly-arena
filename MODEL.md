# The dragonfly-inspired controller

It is a small hand-written program that borrows four ideas from studies of dragonfly vision and flight. It is not a simulation of any neuron or nervous system. It receives only the `Observation` of [SPEC.md](SPEC.md) and the known constants, and imports nothing from `baselines.py`.

| Part | Module | Flag to switch it off |
|------|--------|-----------------------|
| 1. Predictive gain | `dragonfly/gain.py` | `gain` |
| 2. Winner-takes-all selection | `dragonfly/select.py` | `wta` |
| 3. Sixteen direction units | `dragonfly/direction.py` | `units` |
| 4. Gaze angle and forward model | `dragonfly/steer.py` | `gaze` |

`DragonflyAgent(gain=False)` or `python tune_dragonfly.py --off gain` runs without a part.

## Published findings

What the papers report, and how much of each was read for this file.

| Finding | Source | Read |
|---------|--------|------|
| In the dragonfly neuron CSTMD1, gain rises by over 50% at a focus just ahead of a moving target's path and falls by up to 50% in surrounding locations. After the target disappears the focus spreads forward; pauses of 100 and 300 ms were tested, and weaker facilitation persisted for over 500 ms. | Wiederman, Fabian, Dunbier, O'Carroll (2017), *eLife*, [10.7554/eLife.26478](https://doi.org/10.7554/eLife.26478) | first part of the full text |
| Given two targets, CSTMD1 responds to one and ignores the other. | Wiederman, O'Carroll (2013), *Current Biology* 23:156, [10.1016/j.cub.2012.11.048](https://doi.org/10.1016/j.cub.2012.11.048) | abstract |
| CSTMD1 locks on to the selected target even when high-contrast distracters appear, can still switch mid-trial, and can be biased by an earlier target on the same trajectory. | Lancer, Evans, Fabian, O'Carroll, Wiederman (2019), *J Neurosci* 39:8497, [PMC6807275](https://pmc.ncbi.nlm.nih.gov/articles/PMC6807275) | abstract |
| Sixteen target-selective descending neurons give a population vector of the target's direction. | Gonzalez-Bellido, Peng, Yang, Georgopoulos, Olberg (2013), *PNAS* 110:696, [10.1073/pnas.1210489109](https://doi.org/10.1073/pnas.1210489109) | abstract |
| Interception steering uses forward and inverse models of the dragonfly's body and models of prey motion. Predictive head rotations track the prey's angle. | Mischiati et al. (2015), *Nature* 517:333, [10.1038/nature14045](https://doi.org/10.1038/nature14045) | abstract |

## Our assumptions and engineering choices

**Mapping to the arena.** The recordings are in degrees of visual angle, from a neuron looking at a screen. The arena is a flat world seen from above, measured in units. Every distance, width and time constant here is our own choice. We carry over only the two percentages (+50% and up to 50%) as starting values, and a hold of about 300 ms, which is a pause length the study tested, not a limit it measured. All are then tuned like any other parameter.

**Coordinates.** The gain map and selection work in arena coordinates, using the agent's exact pose, not in retinal coordinates.

**Gain map.** A Gaussian bump on a lowered background, evaluated only at dot positions. Its offset ahead, width, boost, suppression and coasting time are tuned. It coasts in a straight line at the known prey speed.

**Selection.** Dots are linked to remembered locations by distance. Each location's activity is a running average of closeness to the agent times gain, raised when the dot continues a straight line fitted to that location's last few points. The winner changes only when a challenger beats it by a margin. Closeness as salience, the line fit and the margin are ours. The line fit also smooths the position used for steering.

**Direction units.** Sixteen half-wave rectified cosine units driven by the selected target's displacement, each with a leaky average. The tuning shape is ours. Note that the population vector of such units is, up to a constant, just the time-averaged displacement vector, so sixteen units add nothing beyond that smoothing. Here "direction" means the target's direction of motion.

**Steering.** The turn command is proportional to the gaze angle plus a lead term, the part of the target's motion across the line of sight. The lead term resembles constant-bearing interception; it is our choice. The forward model covers only the effect of the agent's own turn, which it knows exactly; it does not model the effect of its own movement forward.

**Search.** With nothing to chase the agent goes to the centre and circles.

**Not included.** It does not watch for fleeing and does not give up a target it has reached without a capture. The Kalman baseline does both. Neither is one of the four parts.

## What switching a part off removes

- `gain`: sensitivity is flat and there is no coasting; the last seen position is held.
- `wta`: the dot with the highest closeness times gain wins each step, with no memory, priming or switching resistance.
- `units`: no direction estimate, so also no forward offset of the map, no coasting motion and no steering lead.
- `gaze`: steer on the raw bearing to the selected position, with no forward model. The lead term stays.

## Tuning

`python tune_dragonfly.py` uses the baselines' procedure and budget (300 random trials screened on seeds 0-49, the best 20 re-run on seeds 0-199, 95,000 episodes), with every part switched on. The result and the search record are in `dragonfly/params.json`. Ablations reuse those parameters without retuning, so they show what the tuned whole loses without a part, not the best each smaller model could do. No test seed has been used.

## Development-seed ablations

These are [SPEC v1](SPEC-v1.md) numbers. At 2 Hz (`period=10`) the controller's time step is 0.5 s.

Seeds 0-199, which are also the tuning seeds, so optimistic. `python tune_dragonfly.py --report` reproduces them.

| Scenario | full | no gain | no wta | no units | no gaze | all off | Kalman |
|---|---|---|---|---|---|---|---|
| 1 Straight prey | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| 2 Turning prey | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| 3 Hidden behind obstacles | 99.5% | 99.5% | 99.5% | 99.5% | 99.5% | 99.5% | 99.5% |
| 4 False dots | 100% | 100% | 83% | 100% | 100% | 82% | 100% |
| 5 Similar moving dots | 35.5% | 34% | 29% | 38% | 33% | 26% | 90% |

Only selection (`wta`) shows a clear effect on its own: 17 points on False dots (95% interval 12.0 to 22.5). No effect of `gain`, `units` or `gaze` is shown: their intervals are zero or include zero. Scenarios 1-3 are at the ceiling even with every part off, so they cannot show whether a part helps. On Similar moving dots the controller is 54.5 points behind the Kalman baseline (47.5 to 61.5).
