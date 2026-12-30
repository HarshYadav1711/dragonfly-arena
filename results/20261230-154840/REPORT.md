# TEST-SEED evaluation

SPEC v2 world, scenario levels 1:7, 2:6, 3:6, 4:1, 5:1.

Commit `9275f50eb1f329f076f7bef4ce665e9db9743e8e`. Seeds 10000-10999; LLM not run.

## Verdict: dragonfly-inspired controller vs Kalman baseline (SPEC.md)

| scenario | capture-rate difference, points [95% CI] | verdict |
|---|---|---|
| 1 Straight prey | +4.9 [+1.7, +8.3] | PASS (better) |
| 2 Turning prey | +2.4 [-0.2, +5.0] | FAIL (not shown better) |
| 3 Hidden behind obstacles | +4.3 [+1.2, +7.4] | PASS (better) |
| 4 False dots | +8.4 [+6.7, +10.2] | PASS (better) |
| 5 Similar moving dots | -32.3 [-36.4, -28.1] | FAIL (worse) |

## Where we lose

Dragonfly-inspired controller against the others; 95% interval entirely on the bad side.

- 4 False dots, vs kalman (all seeds): capture time (s, both captured) +0.67 [+0.46, +0.88]
- 5 Similar moving dots, vs kalman (all seeds): capture rate (points) -32.3 [-36.4, -28.1]
- 5 Similar moving dots, vs kalman (all seeds): wrong-target locks +2.75 [+2.49, +3.00]
- 5 Similar moving dots, vs pursuit (all seeds): capture time (s, both captured) +0.75 [+0.06, +1.47]
- 4 False dots, vs pn (all seeds): capture time (s, both captured) +0.96 [+0.67, +1.25]
- 5 Similar moving dots, vs pn (all seeds): capture rate (points) -44.3 [-47.9, -40.6]
- 5 Similar moving dots, vs pn (all seeds): wrong-target locks +2.84 [+2.60, +3.07]
- Capture rate not shown better than kalman (all seeds) in scenarios 2.
- Slower per action than kalman (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pursuit (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than chase (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pn (all seeds) in scenarios 1, 2, 3, 4, 5.

## Capture rate, all seeds (10000-10999)

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly | 81.6% | 89.4% | 85.1% | 100.0% | 34.9% |
| kalman | 76.7% | 87.0% | 80.8% | 91.6% | 67.2% |
| pursuit | 66.5% | 77.9% | 71.6% | 74.1% | 26.8% |
| chase | 75.5% | 80.4% | 81.7% | 83.2% | 30.5% |
| pn | 75.6% | 84.5% | 81.0% | 51.5% | 79.2% |
| no gain | 83.4% | 86.9% | 86.9% | 100.0% | 35.5% |
| no wta | 77.7% | 84.5% | 84.1% | 91.8% | 34.1% |
| no units | 80.8% | 89.6% | 88.3% | 100.0% | 34.3% |
| no gaze | 81.7% | 89.7% | 86.9% | 100.0% | 34.7% |
| all off | 73.0% | 83.3% | 83.0% | 73.2% | 28.1% |

## Ablations

Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.

| variant | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| no gain | -1.8 [-4.9, +1.4] | +2.5 [-0.2, +5.2] | -1.8 [-4.6, +1.1] | +0.0 [+0.0, +0.0] | -0.6 [-2.8, +1.5] |
| no wta | +3.9 [+0.8, +7.2] | +4.9 [+2.2, +7.7] | +1.0 [-1.7, +3.8] | +8.2 [+6.5, +9.9] | +0.8 [-1.9, +3.4] |
| no units | +0.8 [-2.3, +4.0] | -0.2 [-2.7, +2.3] | -3.2 [-5.9, -0.5] | +0.0 [+0.0, +0.0] | +0.6 [-1.4, +2.6] |
| no gaze | -0.1 [-2.6, +2.4] | -0.3 [-2.3, +1.8] | -1.8 [-4.3, +0.7] | +0.0 [+0.0, +0.0] | +0.2 [-1.4, +1.7] |
| all off | +8.6 [+5.0, +12.3] | +6.1 [+3.2, +9.0] | +2.1 [-1.0, +5.3] | +26.8 [+24.1, +29.5] | +6.8 [+3.5, +10.2] |

## 2 Hz: every controller observes and acts every 10 steps

Capture rate. Secondary to the verdict above, which is at 20 Hz.

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly@2hz | 45.0% | 47.7% | 50.7% | 23.8% | 20.0% |
| kalman@2hz | 44.9% | 49.1% | 47.5% | 24.1% | 18.1% |
| pursuit@2hz | 44.0% | 43.7% | 44.4% | 11.2% | 13.8% |
| chase@2hz | 43.4% | 46.8% | 47.4% | 26.4% | 17.7% |
| pn@2hz | 46.4% | 47.3% | 46.7% | 25.9% | 12.1% |
| no gain@2hz | 45.0% | 47.7% | 50.7% | 13.2% | 18.0% |
| no wta@2hz | 44.5% | 47.5% | 50.9% | 23.8% | 19.7% |
| no units@2hz | 45.3% | 46.7% | 50.8% | 24.4% | 20.0% |
| no gaze@2hz | 43.9% | 46.6% | 45.3% | 23.8% | 19.8% |
| all off@2hz | 44.3% | 47.5% | 45.8% | 12.7% | 16.6% |

Capture-rate points, dragonfly@2hz minus the row, paired 95% interval. Below zero: a loss.

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| kalman@2hz | +0.1 [-4.1, +4.2] | -1.4 [-5.5, +2.7] | +3.2 [-1.1, +7.5] | -0.3 [-3.9, +3.3] | +1.9 [-1.1, +4.8] |
| pursuit@2hz | +1.0 [-3.1, +5.1] | +4.0 [-0.4, +8.2] | +6.3 [+2.0, +10.5] | +12.6 [+9.6, +15.6] | +6.2 [+3.4, +9.0] |
| chase@2hz | +1.6 [-2.1, +5.2] | +0.9 [-2.8, +4.5] | +3.3 [-0.4, +7.1] | -2.6 [-6.1, +0.8] | +2.3 [-0.4, +4.9] |
| pn@2hz | -1.4 [-5.6, +2.9] | +0.4 [-4.0, +4.5] | +4.0 [+0.0, +8.1] | -2.1 [-5.8, +1.6] | +7.9 [+5.1, +10.7] |
| no gain@2hz | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +10.6 [+7.7, +13.4] | +2.0 [-0.6, +4.6] |
| no wta@2hz | +0.5 [-0.3, +1.3] | +0.2 [-0.7, +1.1] | -0.2 [-1.1, +0.7] | +0.0 [-1.2, +1.2] | +0.3 [-0.3, +0.9] |
| no units@2hz | -0.3 [-1.6, +1.0] | +1.0 [-0.4, +2.4] | -0.1 [-1.3, +1.1] | -0.6 [-1.6, +0.4] | +0.0 [-0.9, +1.0] |
| no gaze@2hz | +1.1 [-2.2, +4.4] | +1.1 [-2.0, +4.1] | +5.4 [+2.0, +8.7] | +0.0 [-1.2, +1.2] | +0.2 [-0.8, +1.2] |
| all off@2hz | +0.7 [-2.6, +4.0] | +0.2 [-2.9, +3.3] | +4.9 [+1.6, +8.2] | +11.1 [+8.1, +13.9] | +3.4 [+0.8, +6.0] |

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
