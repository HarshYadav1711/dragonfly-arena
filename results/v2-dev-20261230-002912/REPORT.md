# DEVELOPMENT-SEED (not a result: these seeds were used for tuning) evaluation

SPEC v2 world, scenario levels 1:7, 2:6, 3:6, 4:1, 5:1.

Commit `423d6eb299b321e73233680e5fca429797f7728d` with uncommitted changes. Seeds 0-199; LLM not run.

## Verdict: dragonfly-inspired controller vs Kalman baseline (SPEC.md)

| scenario | capture-rate difference, points [95% CI] | verdict |
|---|---|---|
| 1 Straight prey | +16.5 [+8.5, +24.5] | PASS (better) |
| 2 Turning prey | +20.0 [+12.0, +28.0] | PASS (better) |
| 3 Hidden behind obstacles | +28.5 [+20.5, +36.5] | PASS (better) |
| 4 False dots | +18.5 [+13.0, +24.0] | PASS (better) |
| 5 Similar moving dots | -45.5 [-54.0, -37.5] | FAIL (worse) |

## Where we lose

Dragonfly-inspired controller against the others; 95% interval entirely on the bad side.

- 5 Similar moving dots, vs kalman (all seeds): capture rate (points) -45.5 [-54.0, -37.5]
- 5 Similar moving dots, vs kalman (all seeds): wrong-target locks +3.16 [+2.65, +3.67]
- 5 Similar moving dots, vs pn (all seeds): capture rate (points) -45.0 [-53.0, -36.5]
- 5 Similar moving dots, vs pn (all seeds): wrong-target locks +3.02 [+2.50, +3.54]
- Capture rate not shown better than pursuit (all seeds) in scenarios 5.
- Capture rate not shown better than chase (all seeds) in scenarios 1, 2, 3, 5.
- Capture rate not shown better than pn (all seeds) in scenarios 1, 2, 3.
- Slower per action than kalman (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pursuit (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than chase (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pn (all seeds) in scenarios 1, 2, 3, 4, 5.

## Capture rate, all seeds (0-199)

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly | 77.5% | 88.5% | 90.5% | 100.0% | 35.0% |
| kalman | 61.0% | 68.5% | 62.0% | 81.5% | 80.5% |
| pursuit | 66.0% | 78.5% | 72.0% | 70.5% | 30.5% |
| chase | 78.0% | 83.0% | 86.5% | 81.5% | 27.5% |
| pn | 74.0% | 88.0% | 86.5% | 37.5% | 80.0% |
| no gain | 83.5% | 91.5% | 88.5% | 100.0% | 34.5% |
| no wta | 67.5% | 80.5% | 75.0% | 91.5% | 35.0% |
| no units | 83.0% | 92.0% | 90.5% | 100.0% | 34.5% |
| no gaze | 77.5% | 89.5% | 88.5% | 100.0% | 33.5% |
| all off | 73.0% | 81.0% | 81.5% | 74.5% | 31.5% |

## Ablations

Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.

| variant | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| no gain | -6.0 [-13.0, +1.0] | -3.0 [-8.5, +2.5] | +2.0 [-4.0, +8.0] | +0.0 [+0.0, +0.0] | +0.5 [-3.5, +4.5] |
| no wta | +10.0 [+2.0, +18.0] | +8.0 [+2.0, +14.0] | +15.5 [+9.0, +22.0] | +8.5 [+5.0, +12.5] | +0.0 [-5.5, +5.5] |
| no units | -5.5 [-12.5, +1.5] | -3.5 [-8.5, +1.5] | +0.0 [-5.0, +5.0] | +0.0 [+0.0, +0.0] | +0.5 [-3.0, +4.0] |
| no gaze | +0.0 [-5.5, +5.0] | -1.0 [-5.0, +3.0] | +2.0 [-2.5, +6.5] | +0.0 [+0.0, +0.0] | +1.5 [-0.5, +4.0] |
| all off | +4.5 [-3.5, +12.5] | +7.5 [+1.0, +14.0] | +9.0 [+3.0, +15.0] | +25.5 [+19.5, +31.5] | +3.5 [-4.5, +11.5] |

## 2 Hz: every controller observes and acts every 10 steps

Capture rate. Secondary to the verdict above, which is at 20 Hz.

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly@2hz | 40.0% | 55.0% | 56.0% | 19.5% | 18.5% |
| kalman@2hz | 51.0% | 53.0% | 47.0% | 19.5% | 21.0% |
| pursuit@2hz | 47.5% | 49.0% | 46.5% | 8.5% | 14.0% |
| chase@2hz | 46.0% | 52.5% | 55.5% | 23.0% | 16.0% |
| pn@2hz | 50.5% | 55.0% | 52.0% | 11.0% | 20.0% |
| no gain@2hz | 41.0% | 56.0% | 57.0% | 15.0% | 18.5% |
| no wta@2hz | 40.5% | 53.0% | 57.0% | 21.0% | 16.0% |
| no units@2hz | 44.5% | 51.5% | 56.0% | 18.5% | 17.5% |
| no gaze@2hz | 48.0% | 56.0% | 54.5% | 20.0% | 19.0% |
| all off@2hz | 43.0% | 58.0% | 51.5% | 12.0% | 20.0% |

Capture-rate points, dragonfly@2hz minus the row, paired 95% interval. Below zero: a loss.

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| kalman@2hz | -11.0 [-20.0, -1.5] | +2.0 [-7.5, +11.5] | +9.0 [-0.5, +18.5] | +0.0 [-8.0, +7.5] | -2.5 [-9.0, +4.0] |
| pursuit@2hz | -7.5 [-16.5, +1.5] | +6.0 [-2.5, +14.5] | +9.5 [-0.5, +19.5] | +11.0 [+5.0, +17.0] | +4.5 [-1.0, +10.5] |
| chase@2hz | -6.0 [-15.5, +3.5] | +2.5 [-5.5, +11.0] | +0.5 [-9.0, +9.5] | -3.5 [-10.5, +3.5] | +2.5 [-3.5, +8.5] |
| pn@2hz | -10.5 [-19.5, -1.0] | +0.0 [-9.5, +9.5] | +4.0 [-5.0, +13.0] | +8.5 [+1.5, +15.0] | -1.5 [-9.0, +6.0] |
| no gain@2hz | -1.0 [-6.0, +4.0] | -1.0 [-6.5, +4.5] | -1.0 [-5.5, +3.5] | +4.5 [-2.0, +11.0] | +0.0 [-5.0, +5.0] |
| no wta@2hz | -0.5 [-4.5, +3.0] | +2.0 [-2.5, +6.5] | -1.0 [-4.5, +2.5] | -1.5 [-4.5, +1.5] | +2.5 [-0.5, +6.0] |
| no units@2hz | -4.5 [-10.5, +1.0] | +3.5 [-2.0, +9.5] | +0.0 [-5.5, +5.5] | +1.0 [-3.5, +5.5] | +1.0 [-2.5, +5.0] |
| no gaze@2hz | -8.0 [-16.5, +0.0] | -1.0 [-8.0, +6.5] | +1.5 [-7.0, +10.0] | -0.5 [-5.0, +4.0] | -0.5 [-5.0, +4.0] |
| all off@2hz | -3.0 [-11.0, +4.5] | -3.0 [-10.0, +4.0] | +4.5 [-4.0, +13.0] | +7.5 [+1.0, +13.5] | -1.5 [-6.5, +3.5] |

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
