## Chosen values at the edge of the search range (within 5%)

- 20 Hz chase `gain` = 18.3091 (high edge of 1 to 20, log)
- 20 Hz pn `q` = 322.1129 (high edge of 1 to 400, log)
- 20 Hz pn `stick` = 57.9296 (high edge of 0 to 60, float)
- 20 Hz pn `gain` = 36.5256 (high edge of 0.5 to 40, log)
- 20 Hz kalman `confirm` = 12 (high edge of 2 to 12, int)
- 20 Hz dragonfly `match_radius` = 19.263 (high edge of 2.0 to 20.0, float)
- 2 Hz chase `max_coast` = 8 (high edge of 1 to 8, int)
- 2 Hz pn `confirm` = 6 (high edge of 2 to 6, int)
- 2 Hz pn `max_coast` = 1 (low edge of 1 to 8, int)
- 2 Hz pn `visit` = 0.052 (low edge of 0.0 to 8.0, float)
- 2 Hz pn `flee_weight` = 1.9609 (low edge of 0 to 60, float)
- 2 Hz pn `stick` = 2.4768 (low edge of 0 to 60, float)
- 2 Hz pn `n` = 0.0836 (low edge of 0.0 to 8.0, float)
- 2 Hz dragonfly `coast_steps` = 0 (low edge of 0 to 8, int)
- 2 Hz dragonfly `match_radius` = 1.8804 (low edge of 1.0 to 25.0, float)
- 2 Hz dragonfly `decay` = 0.0535 (low edge of 0.05 to 0.9, float)

## Earlier settings as candidates

Mean capture rate over the 5 scenarios, seeds 0-199.

| rate | controller | chosen | chosen mean | earlier settings |
|---|---|---|---|---|
| 20 Hz | chase | random trial 396 | 72.0% | version 1 68.2%, v2 round 1 71.3% |
| 20 Hz | pn | random trial 16 | 74.7% | version 1 59.1%, v2 round 1 73.2% |
| 20 Hz | kalman | random trial 14 | 80.5% | version 1 48.4%, v2 round 1 70.7%, calibration 71.9% |
| 20 Hz | dragonfly | random trial 509 | 79.6% | version 1 66.1%, v2 round 1 78.3% |
| 2 Hz | chase | random trial 688 | 39.2% | v2 round 1 38.6% |
| 2 Hz | pn | random trial 133 | 38.3% | v2 round 1 37.7% |
| 2 Hz | kalman | random trial 670 | 39.6% | v2 round 1 38.3% |
| 2 Hz | dragonfly | random trial 528 | 38.8% | v2 round 1 37.8% |

## Dragonfly-inspired minus Kalman and proportional navigation

Capture-rate points, paired 95% interval, development seeds. Below zero: a loss.

| rate | scenario | dragonfly | kalman | pn | minus kalman | minus pn |
|---|---|---|---|---|---|---|
| 20 Hz | 1 Straight prey | 81.0% | 74.0% | 75.0% | +7.0 [-0.5, +15.0] | +6.0 [-1.5, +13.5] |
| 20 Hz | 2 Turning prey | 91.0% | 88.0% | 85.0% | +3.0 [-3.0, +9.0] | +6.0 [-0.5, +12.5] |
| 20 Hz | 3 Hidden behind obstacles | 90.5% | 78.5% | 85.5% | +12.0 [+5.5, +18.5] | +5.0 [-1.0, +11.0] |
| 20 Hz | 4 False dots | 100.0% | 93.5% | 50.5% | +6.5 [+3.0, +10.0] | +49.5 [+43.0, +56.5] |
| 20 Hz | 5 Similar moving dots | 35.5% | 68.5% | 77.5% | -33.0 [-42.5, -23.5] | -42.0 [-50.5, -33.5] |
| 2 Hz | 1 Straight prey | 48.5% | 47.5% | 53.5% | +1.0 [-8.0, +10.0] | -5.0 [-14.5, +4.5] |
| 2 Hz | 2 Turning prey | 54.5% | 52.0% | 52.5% | +2.5 [-7.0, +12.0] | +2.0 [-7.5, +11.5] |
| 2 Hz | 3 Hidden behind obstacles | 48.5% | 46.0% | 45.5% | +2.5 [-7.0, +11.5] | +3.0 [-6.5, +13.0] |
| 2 Hz | 4 False dots | 24.0% | 29.5% | 27.0% | -5.5 [-14.0, +2.5] | -3.0 [-11.5, +5.5] |
| 2 Hz | 5 Similar moving dots | 18.5% | 23.0% | 13.0% | -4.5 [-11.0, +2.0] | +5.5 [-0.5, +11.5] |

## Ablations at 2 Hz

Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.

| variant | Straight prey | Turning prey | Hidden behind obstacles | False dots | Similar moving dots |
|---|---|---|---|---|---|
| no gain | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +14.5 [+8.0, +21.0] | -1.5 [-7.0, +4.5] |
| no wta | +0.0 [-2.0, +2.0] | +0.0 [-2.0, +2.0] | +0.5 [-1.0, +2.5] | +2.5 [+0.0, +5.0] | +0.0 [+0.0, +0.0] |
| no units | -2.0 [-5.5, +1.5] | +2.0 [-0.5, +5.0] | +0.0 [-2.5, +2.5] | +0.5 [-1.0, +2.5] | -2.0 [-4.5, +0.0] |
| no gaze | +5.5 [-1.5, +13.0] | -0.5 [-7.0, +6.0] | -2.0 [-9.5, +5.5] | +1.0 [-1.5, +3.5] | +0.0 [-2.5, +2.5] |
| all off | +6.0 [-1.5, +13.5] | +1.5 [-5.0, +8.0] | -3.5 [-11.0, +4.0] | +11.5 [+5.0, +18.0] | -1.5 [-7.0, +4.0] |
