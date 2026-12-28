# DEVELOPMENT-SEED (not a result: these seeds were used for tuning) evaluation

Commit `8d9b0d8130c3350d1ad9248d4ddb405d9c3b1a32` with uncommitted changes. Seeds 0-199; LLM and its comparisons on 0-4.

## Verdict: dragonfly-inspired controller vs Kalman baseline (SPEC.md)

| scenario | capture-rate difference, points [95% CI] | verdict |
|---|---|---|
| 1 Straight prey | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 2 Turning prey | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 3 Hidden behind obstacles | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 4 False dots | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 5 Similar moving dots | -54.5 [-61.5, -47.5] | FAIL (worse) |

## Where we lose

Dragonfly-inspired controller against the others; 95% interval entirely on the bad side.

- 1 Straight prey, vs kalman (all seeds): capture time (s, both captured) +0.18 [+0.09, +0.28]
- 2 Turning prey, vs kalman (all seeds): capture time (s, both captured) +0.16 [+0.08, +0.24]
- 4 False dots, vs kalman (all seeds): capture time (s, both captured) +0.72 [+0.52, +0.91]
- 5 Similar moving dots, vs kalman (all seeds): capture rate (points) -54.5 [-61.5, -47.5]
- 5 Similar moving dots, vs kalman (all seeds): wrong-target locks +3.26 [+2.75, +3.77]
- 2 Turning prey, vs pursuit (all seeds): capture time (s, both captured) +0.11 [+0.03, +0.20]
- 2 Turning prey, vs chase (all seeds): capture time (s, both captured) +0.12 [+0.04, +0.21]
- 3 Hidden behind obstacles, vs chase (all seeds): capture time (s, both captured) +0.36 [+0.19, +0.54]
- 3 Hidden behind obstacles, vs chase (all seeds): recovery (points) -11.4 [-18.5, -4.9]
- 5 Similar moving dots, vs chase (all seeds): capture time (s, both captured) +0.67 [+0.17, +1.34]
- 4 False dots, vs pn (all seeds): capture time (s, both captured) +0.43 [+0.19, +0.65]
- 5 Similar moving dots, vs pn (all seeds): capture rate (points) -55.5 [-63.0, -48.0]
- 5 Similar moving dots, vs pn (all seeds): wrong-target locks +3.52 [+3.00, +4.04]
- Capture rate not shown better than kalman (all seeds) in scenarios 1, 2, 3, 4.
- Capture rate not shown better than pursuit (all seeds) in scenarios 1, 2.
- Capture rate not shown better than chase (all seeds) in scenarios 1, 2, 3.
- Capture rate not shown better than pn (all seeds) in scenarios 1, 2, 3, 4.
- Slower per action than kalman (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pursuit (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than chase (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pn (all seeds) in scenarios 1, 2, 3, 4, 5.

## Capture rate, all seeds (0-199)

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly | 100.0% | 100.0% | 99.5% | 100.0% | 35.5% |
| kalman | 100.0% | 100.0% | 99.5% | 100.0% | 90.0% |
| pursuit | 100.0% | 100.0% | 96.5% | 80.5% | 26.5% |
| chase | 100.0% | 100.0% | 100.0% | 94.0% | 21.5% |
| pn | 100.0% | 100.0% | 99.5% | 100.0% | 91.0% |
| no gain | 100.0% | 100.0% | 99.5% | 100.0% | 34.0% |
| no wta | 100.0% | 100.0% | 99.5% | 83.0% | 29.0% |
| no units | 100.0% | 100.0% | 99.5% | 100.0% | 38.0% |
| no gaze | 100.0% | 100.0% | 99.5% | 100.0% | 33.0% |
| all off | 100.0% | 100.0% | 99.5% | 82.0% | 26.0% |

## Capture rate, LLM subset (0-4)

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| llm | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dragonfly | 100.0% | 100.0% | 100.0% | 100.0% | 60.0% |
| kalman | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| pursuit | 100.0% | 100.0% | 80.0% | 60.0% | 40.0% |
| chase | 100.0% | 100.0% | 100.0% | 100.0% | 40.0% |
| pn | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| no gain | 100.0% | 100.0% | 100.0% | 100.0% | 80.0% |
| no wta | 100.0% | 100.0% | 100.0% | 80.0% | 60.0% |
| no units | 100.0% | 100.0% | 100.0% | 100.0% | 60.0% |
| no gaze | 100.0% | 100.0% | 100.0% | 100.0% | 80.0% |
| all off | 100.0% | 100.0% | 100.0% | 100.0% | 40.0% |

## Ablations

Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.

| variant | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| no gain | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +1.5 [-4.5, +7.5] |
| no wta | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +17.0 [+12.0, +22.5] | +6.5 [-1.0, +14.0] |
| no units | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | -2.5 [-8.5, +4.0] |
| no gaze | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +2.5 [-2.0, +7.5] |
| all off | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +18.0 [+13.0, +23.5] | +9.5 [+2.5, +17.0] |

## LLM

llama3.2:3b: 1000 calls, 462057 prompt and 4000 reply tokens, 0 invalid replies, 0 timeouts, 1.14 s per call. Its prompt and settings were not tuned, unlike the parameters of the other controllers (Pure pursuit has none).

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
- Compute time was measured with 4 worker processes on Intel64 Family 6 Model 165 Stepping 2, GenuineIntel.
