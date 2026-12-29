# Turn-rate fit, recorded FLIES (robber fly and killer fly, not dragonflies)

Model: turn rate(t) = N x line-of-sight rate(t - delay), 3D, pooled least squares.
Error is on whole flights left out one at a time. 95% intervals: bootstrap over flights. These numbers are not used by the dragonfly-inspired controller.
Data: Fabian et al. 2019, https://zenodo.org/records/5024278 (CC0). Made by `python fit_flies.py`.

Trimming: first 20% of each flight and the last 1 cm are dropped (the paper's rule). The speed rule also drops samples where the fly moves under 0.1 m/s, because its heading is then undefined. It was added after the first fit was seen.

| Fly species | Speed rule | Flights | Samples | Delay (ms) | Gain N | Held-out RMSE (deg/s) | RMSE if no turn (deg/s) | Held-out R² |
|---|---|---|---|---|---|---|---|---|
| Holcocephala | none (paper trim only) | 113 of 113 | 42291 | 43 [32, 50] | 1.74 [1.39, 2.47] | 465 [341, 586] | 481 [367, 600] | 0.06 [-0.02, 0.15] |
| Holcocephala | 0.1 m/s | 113 of 113 | 41939 | 41 [31, 48] | 1.60 [1.26, 2.30] | 282 [238, 332] | 306 [274, 340] | 0.15 [-0.03, 0.27] |
| Coenosia | none (paper trim only) | 66 of 67 | 13160 | 27 [18, 32] | 1.06 [0.95, 1.18] | 2334 [1844, 2777] | 2372 [1899, 2807] | 0.03 [0.02, 0.05] |
| Coenosia | 0.1 m/s | 66 of 67 | 12134 | 26 [18, 30] | 1.18 [1.10, 1.29] | 424 [366, 486] | 649 [596, 709] | 0.45 [0.39, 0.52] |

## Per flight and target type (with speed rule)

- Holcocephala: per-flight held-out RMSE median 190 deg/s (quartiles 150 to 292).
  - linear targets, 96 flights: held-out RMSE 230 deg/s.
  - erratic targets, 17 flights: held-out RMSE 472 deg/s.
- Coenosia: per-flight held-out RMSE median 339 deg/s (quartiles 276 to 434).
  - linear targets, 59 flights: held-out RMSE 401 deg/s.
  - erratic targets, 7 flights: held-out RMSE 597 deg/s.

## Sensitivity to processing choices (in-sample, with speed rule unless stated)

| Fly species | Setting | Delay (ms) | Gain N | R² |
|---|---|---|---|---|
| Holcocephala | chosen settings | 41 | 1.60 | 0.22 |
| Holcocephala | speed rule 0.05 m/s | 41 | 1.62 | 0.20 |
| Holcocephala | speed rule 0.2 m/s | 41 | 1.59 | 0.24 |
| Holcocephala | smoothing 11 ms | 39 | 1.57 | 0.19 |
| Holcocephala | smoothing 41 ms | 41 | 1.58 | 0.23 |
| Holcocephala | skip first 0% | 35 | 1.45 | 0.20 |
| Holcocephala | skip first 40% | 36 | 1.31 | 0.21 |
| Holcocephala | stop 5 mm out | 52 | 1.47 | 0.14 |
| Holcocephala | stop 20 mm out | 28 | 2.31 | 0.29 |
| Coenosia | chosen settings | 26 | 1.18 | 0.47 |
| Coenosia | speed rule 0.05 m/s | 26 | 1.17 | 0.44 |
| Coenosia | speed rule 0.2 m/s | 26 | 1.19 | 0.50 |
| Coenosia | smoothing 11 ms | 26 | 1.19 | 0.46 |
| Coenosia | smoothing 41 ms | 26 | 1.16 | 0.47 |
| Coenosia | skip first 0% | 26 | 1.18 | 0.47 |
| Coenosia | skip first 40% | 27 | 1.18 | 0.49 |
| Coenosia | stop 5 mm out | 24 | 0.76 | 0.26 |
| Coenosia | stop 20 mm out | 21 | 1.29 | 0.48 |
