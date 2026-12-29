# Turn-rate fit, recorded FLIES (robber fly and killer fly, not dragonflies)

Model: turn rate(t) = N x line-of-sight rate(t - delay), 3D, pooled least squares.
Error is on whole flights left out one at a time. 95% intervals: bootstrap over flights. These numbers are not used by the dragonfly-inspired controller.
Data: Fabian et al. 2019, https://zenodo.org/records/5024278 (CC0). Made by `python fit_flies.py`.

| Fly species | Flights | Delay (ms) | Gain N | Held-out RMSE (deg/s) | RMSE if no turn (deg/s) | Held-out R² |
|---|---|---|---|---|---|---|
| Holcocephala | 113 of 113 | 43 [32, 50] | 1.74 [1.39, 2.47] | 465 [341, 586] | 481 [367, 600] | 0.06 [-0.02, 0.15] |
| Coenosia | 66 of 67 | 27 [18, 32] | 1.06 [0.95, 1.18] | 2334 [1844, 2777] | 2372 [1899, 2807] | 0.03 [0.02, 0.05] |

## Per flight and target type

- Holcocephala: per-flight held-out RMSE median 192 deg/s (quartiles 151 to 348).
  - linear targets, 96 flights: held-out RMSE 453 deg/s.
  - erratic targets, 17 flights: held-out RMSE 521 deg/s.
- Coenosia: per-flight held-out RMSE median 595 deg/s (quartiles 333 to 2986).
  - linear targets, 59 flights: held-out RMSE 2368 deg/s.
  - erratic targets, 7 flights: held-out RMSE 1984 deg/s.

## Sensitivity to processing choices (in-sample, nothing picked from this)

| Fly species | Setting | Delay (ms) | Gain N | R² |
|---|---|---|---|---|
| Holcocephala | chosen settings | 43 | 1.74 | 0.10 |
| Holcocephala | smoothing 11 ms | 40 | 1.67 | 0.09 |
| Holcocephala | smoothing 41 ms | 43 | 1.72 | 0.10 |
| Holcocephala | skip first 0% | 37 | 1.58 | 0.07 |
| Holcocephala | skip first 40% | 36 | 1.31 | 0.21 |
| Holcocephala | stop 5 mm out | 54 | 1.60 | 0.08 |
| Holcocephala | stop 20 mm out | 29 | 2.46 | 0.12 |
| Coenosia | chosen settings | 27 | 1.06 | 0.03 |
| Coenosia | smoothing 11 ms | 27 | 1.07 | 0.03 |
| Coenosia | smoothing 41 ms | 27 | 1.04 | 0.03 |
| Coenosia | skip first 0% | 27 | 1.03 | 0.03 |
| Coenosia | skip first 40% | 27 | 1.18 | 0.24 |
| Coenosia | stop 5 mm out | 24 | 0.70 | 0.03 |
| Coenosia | stop 20 mm out | 21 | 1.12 | 0.03 |
