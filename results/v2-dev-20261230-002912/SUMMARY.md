## Chosen values at the edge of the search range (within 5%)

- 20 Hz pn `q` = 165.1425 (high edge of 1 to 200, log)
- 20 Hz pn `stick` = 28.9648 (high edge of 0 to 30, float)
- 20 Hz pn `gain` = 18.5272 (high edge of 0.5 to 20, log)
- 20 Hz kalman `confirm` = 6 (high edge of 2 to 6, int)
- 20 Hz kalman `lead` = 0.0186 (low edge of 0.0 to 1.2, float)
- 20 Hz dragonfly `lag` = 1 (low edge of 1 to 16, int)
- 2 Hz chase `grow` = 19.2133 (high edge of 0.0 to 20.0, float)
- 2 Hz pn `gain` = 1.8237 (high edge of 0.05 to 2, log)
- 2 Hz kalman `confirm` = 6 (high edge of 2 to 6, int)
- 2 Hz dragonfly `match_radius` = 3.0068 (low edge of 2.0 to 25.0, float)
- 2 Hz dragonfly `window` = 8 (high edge of 4 to 8, int)

## Dragonfly-inspired minus Kalman and proportional navigation

Capture-rate points, paired 95% interval, development seeds. Below zero: a loss.

| rate | scenario | dragonfly | kalman | pn | minus kalman | minus pn |
|---|---|---|---|---|---|---|
| 20 Hz | 1 Straight prey | 77.5% | 61.0% | 74.0% | +16.5 [+8.5, +24.5] | +3.5 [-4.5, +11.5] |
| 20 Hz | 2 Turning prey | 88.5% | 68.5% | 88.0% | +20.0 [+12.0, +28.0] | +0.5 [-5.5, +7.0] |
| 20 Hz | 3 Hidden behind obstacles | 90.5% | 62.0% | 86.5% | +28.5 [+20.5, +36.5] | +4.0 [-1.5, +9.5] |
| 20 Hz | 4 False dots | 100.0% | 81.5% | 37.5% | +18.5 [+13.0, +24.0] | +62.5 [+56.0, +69.0] |
| 20 Hz | 5 Similar moving dots | 35.0% | 80.5% | 80.0% | -45.5 [-54.0, -37.5] | -45.0 [-53.0, -36.5] |
| 2 Hz | 1 Straight prey | 40.0% | 51.0% | 50.5% | -11.0 [-20.0, -1.5] | -10.5 [-19.5, -1.0] |
| 2 Hz | 2 Turning prey | 55.0% | 53.0% | 55.0% | +2.0 [-7.5, +11.5] | +0.0 [-9.5, +9.5] |
| 2 Hz | 3 Hidden behind obstacles | 56.0% | 47.0% | 52.0% | +9.0 [-0.5, +18.5] | +4.0 [-5.0, +13.0] |
| 2 Hz | 4 False dots | 19.5% | 19.5% | 11.0% | +0.0 [-8.0, +7.5] | +8.5 [+1.5, +15.0] |
| 2 Hz | 5 Similar moving dots | 18.5% | 21.0% | 20.0% | -2.5 [-9.0, +4.0] | -1.5 [-9.0, +6.0] |

## Ablations at 2 Hz

Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.

| variant | Straight prey | Turning prey | Hidden behind obstacles | False dots | Similar moving dots |
|---|---|---|---|---|---|
| no gain | -1.0 [-6.0, +4.0] | -1.0 [-6.5, +4.5] | -1.0 [-5.5, +3.5] | +4.5 [-2.0, +11.0] | +0.0 [-5.0, +5.0] |
| no wta | -0.5 [-4.5, +3.0] | +2.0 [-2.5, +6.5] | -1.0 [-4.5, +2.5] | -1.5 [-4.5, +1.5] | +2.5 [-0.5, +6.0] |
| no units | -4.5 [-10.5, +1.0] | +3.5 [-2.0, +9.5] | +0.0 [-5.5, +5.5] | +1.0 [-3.5, +5.5] | +1.0 [-2.5, +5.0] |
| no gaze | -8.0 [-16.5, +0.0] | -1.0 [-8.0, +6.5] | +1.5 [-7.0, +10.0] | -0.5 [-5.0, +4.0] | -0.5 [-5.0, +4.0] |
| all off | -3.0 [-11.0, +4.5] | -3.0 [-10.0, +4.0] | +4.5 [-4.0, +13.0] | +7.5 [+1.0, +13.5] | -1.5 [-6.5, +3.5] |
