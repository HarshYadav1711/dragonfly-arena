# DEVELOPMENT-SEED (not a result: these seeds were used for tuning) evaluation

SPEC v2 world, scenario levels 1:7, 2:6, 3:6, 4:1, 5:1.

Commit `6f26f01faa055bd608d96196fc1850c87dab04ee` with uncommitted changes. Seeds 0-199; LLM not run.

## Verdict: dragonfly-inspired controller vs Kalman baseline (SPEC.md)

| scenario | capture-rate difference, points [95% CI] | verdict |
|---|---|---|
| 1 Straight prey | +7.0 [-0.5, +15.0] | FAIL (not shown better) |
| 2 Turning prey | +3.0 [-3.0, +9.0] | FAIL (not shown better) |
| 3 Hidden behind obstacles | +12.0 [+5.5, +18.5] | PASS (better) |
| 4 False dots | +6.5 [+3.0, +10.0] | PASS (better) |
| 5 Similar moving dots | -33.0 [-42.5, -23.5] | FAIL (worse) |

## Where we lose

Dragonfly-inspired controller against the others; 95% interval entirely on the bad side.

- 4 False dots, vs kalman (all seeds): capture time (s, both captured) +0.57 [+0.02, +1.09]
- 5 Similar moving dots, vs kalman (all seeds): capture rate (points) -33.0 [-42.5, -23.5]
- 5 Similar moving dots, vs kalman (all seeds): wrong-target locks +2.83 [+2.26, +3.42]
- 5 Similar moving dots, vs pn (all seeds): capture rate (points) -42.0 [-50.5, -33.5]
- 5 Similar moving dots, vs pn (all seeds): wrong-target locks +2.79 [+2.25, +3.33]
- Capture rate not shown better than kalman (all seeds) in scenarios 1, 2.
- Capture rate not shown better than pursuit (all seeds) in scenarios 5.
- Capture rate not shown better than chase (all seeds) in scenarios 1, 3.
- Capture rate not shown better than pn (all seeds) in scenarios 1, 2, 3.
- Slower per action than kalman (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pursuit (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than chase (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pn (all seeds) in scenarios 1, 2, 3, 4, 5.

## Capture rate, all seeds (0-199)

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly | 81.0% | 91.0% | 90.5% | 100.0% | 35.5% |
| kalman | 74.0% | 88.0% | 78.5% | 93.5% | 68.5% |
| pursuit | 66.0% | 78.5% | 72.0% | 70.5% | 30.5% |
| chase | 77.5% | 84.5% | 84.0% | 85.5% | 28.5% |
| pn | 75.0% | 85.0% | 85.5% | 50.5% | 77.5% |
| no gain | 79.0% | 86.5% | 87.5% | 100.0% | 33.5% |
| no wta | 78.0% | 85.0% | 85.0% | 92.0% | 39.0% |
| no units | 81.0% | 89.5% | 90.0% | 100.0% | 37.0% |
| no gaze | 81.5% | 88.5% | 90.5% | 100.0% | 35.0% |
| all off | 74.5% | 83.5% | 85.0% | 77.5% | 29.0% |

## Ablations

Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.

| variant | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| no gain | +2.0 [-5.5, +9.0] | +4.5 [-1.5, +10.5] | +3.0 [-3.0, +9.0] | +0.0 [+0.0, +0.0] | +2.0 [-3.0, +7.0] |
| no wta | +3.0 [-3.5, +10.0] | +6.0 [+0.0, +12.0] | +5.5 [+0.0, +11.0] | +8.0 [+4.5, +12.0] | -3.5 [-9.5, +2.5] |
| no units | +0.0 [-7.0, +7.0] | +1.5 [-4.5, +7.5] | +0.5 [-5.0, +6.0] | +0.0 [+0.0, +0.0] | -1.5 [-5.5, +2.5] |
| no gaze | -0.5 [-6.0, +5.0] | +2.5 [-2.5, +7.5] | +0.0 [-4.0, +4.0] | +0.0 [+0.0, +0.0] | +0.5 [-2.0, +3.0] |
| all off | +6.5 [-1.0, +14.0] | +7.5 [+1.0, +14.5] | +5.5 [-0.5, +11.5] | +22.5 [+17.0, +28.5] | +6.5 [-1.0, +14.0] |

## 2 Hz: every controller observes and acts every 10 steps

Capture rate. Secondary to the verdict above, which is at 20 Hz.

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly@2hz | 48.5% | 54.5% | 48.5% | 24.0% | 18.5% |
| kalman@2hz | 47.5% | 52.0% | 46.0% | 29.5% | 23.0% |
| pursuit@2hz | 47.5% | 49.0% | 46.5% | 8.5% | 14.0% |
| chase@2hz | 46.5% | 52.0% | 52.5% | 25.5% | 19.5% |
| pn@2hz | 53.5% | 52.5% | 45.5% | 27.0% | 13.0% |
| no gain@2hz | 48.5% | 54.5% | 48.5% | 9.5% | 20.0% |
| no wta@2hz | 48.5% | 54.5% | 48.0% | 21.5% | 18.5% |
| no units@2hz | 50.5% | 52.5% | 48.5% | 23.5% | 20.5% |
| no gaze@2hz | 43.0% | 55.0% | 50.5% | 23.0% | 18.5% |
| all off@2hz | 42.5% | 53.0% | 52.0% | 12.5% | 20.0% |

Capture-rate points, dragonfly@2hz minus the row, paired 95% interval. Below zero: a loss.

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| kalman@2hz | +1.0 [-8.0, +10.0] | +2.5 [-7.0, +12.0] | +2.5 [-7.0, +11.5] | -5.5 [-14.0, +2.5] | -4.5 [-11.0, +2.0] |
| pursuit@2hz | +1.0 [-8.5, +11.0] | +5.5 [-3.5, +14.5] | +2.0 [-7.5, +12.0] | +15.5 [+8.5, +22.0] | +4.5 [-1.5, +10.5] |
| chase@2hz | +2.0 [-6.5, +10.5] | +2.5 [-5.5, +10.5] | -4.0 [-12.0, +4.0] | -1.5 [-9.5, +6.0] | -1.0 [-6.5, +4.5] |
| pn@2hz | -5.0 [-14.5, +4.5] | +2.0 [-7.5, +11.5] | +3.0 [-6.5, +13.0] | -3.0 [-11.5, +5.5] | +5.5 [-0.5, +11.5] |
| no gain@2hz | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +14.5 [+8.0, +21.0] | -1.5 [-7.0, +4.5] |
| no wta@2hz | +0.0 [-2.0, +2.0] | +0.0 [-2.0, +2.0] | +0.5 [-1.0, +2.5] | +2.5 [+0.0, +5.0] | +0.0 [+0.0, +0.0] |
| no units@2hz | -2.0 [-5.5, +1.5] | +2.0 [-0.5, +5.0] | +0.0 [-2.5, +2.5] | +0.5 [-1.0, +2.5] | -2.0 [-4.5, +0.0] |
| no gaze@2hz | +5.5 [-1.5, +13.0] | -0.5 [-7.0, +6.0] | -2.0 [-9.5, +5.5] | +1.0 [-1.5, +3.5] | +0.0 [-2.5, +2.5] |
| all off@2hz | +6.0 [-1.5, +13.5] | +1.5 [-5.0, +8.0] | -3.5 [-11.0, +4.0] | +11.5 [+5.0, +18.0] | -1.5 [-7.0, +4.0] |

## Notes

- All metrics per scenario, with paired intervals, are in DETAILS.md.
- capture rate: captured episodes / episodes.
- median capture time: seconds, over captured episodes only.
- wrong-target locks: times per episode the hunter entered a decoy's capture radius (scenario 5; false dots are redrawn every step, so there is nothing to lock on to in 4).
- recovery after occlusion: occlusion = prey hidden for at least 0.5 s; recovered = captured within 5 s of the prey reappearing (scenario 3).
- compute time per action: wall-clock of act(), averaged over all steps; LLM holds its turn between calls.
- Intervals: percentile bootstrap over seeds, 10,000 resamples, seed 0. They are not corrected for multiple comparisons.
- Ablations reuse the full controller's tuned parameters without retuning.
- The simulation pauses while the LLM answers, so latency does not count against it.
- The wrong-target and recovery definitions are this evaluation's own; SPEC.md names the metrics without defining them.
- Occlusions depend on where each hunter went, so agents do not face the same number of them.
- Compute time was measured with 8 worker processes on Intel64 Family 6 Model 165 Stepping 2, GenuineIntel.
