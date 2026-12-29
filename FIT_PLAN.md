# Draft plan: a turn-rate rule fitted to male-male chases

Status: approved with changes. Nothing has been fitted and the data has not been seen. Everything it produces is **provisional**.

Source: Fabian, Yarger, Chen, Lin (2026), *J. R. Soc. Interface* 23:20260131, [10.1098/rsif.2026.0131](https://doi.org/10.1098/rsif.2026.0131), CC BY 4.0, read as text from the Oxford repository copy. Figures and supplementary material were not read. Data: Dryad [10.5061/dryad.qrfj6q5ws](https://doi.org/10.5061/dryad.qrfj6q5ws), CC0 1.0.

These are male *Trithemis aurora* chasing rival males, not hunting prey.

## What the paper reports

| Item | Value |
|---|---|
| Frame rate | 250 fps, two synchronised cameras |
| Data | 102 paired trajectories (204), median 1.06 s (Q1-Q3 0.80-1.66) |
| Frame units | world coordinates from stereo, z vertical; units inside the files not yet known |
| Smoothing | cubic smoothing splines, p = 0.003, after outlier removal |
| Roles | by error angle (velocity to line of sight); one at advantage in 80.1% of frames |
| Horizontal steering | pure pursuit, turn rate = k x error angle. k = 7.6 /s (±140°, R² 0.60); 9.1 /s (±110°, R² 0.65) |
| Delay | 16 ms (pursuit fit), 24 ms (mutual information) |
| Vertical steering | k = 5.5 /s, aims 12.3° below the opponent, delay 28 ms |
| Fit method | robust linear regression, Tukey bisquare; azimuth above 70° elevation discarded |
| Flight | median 2.1 m/s; median range 219 mm; median line-of-sight rate 364°/s |
| Speed | changes with range: slows within 25 cm, speeds up beyond 50 cm |
| Limit named by authors | individuals were not identified across recordings |

## Approaches

| | Rule | For | Against |
|---|---|---|---|
| A | k x error(t - τ) | the paper's law, two numbers | tests nothing the authors have not |
| B | N x LOS rate(t - τ) + gain | what was first asked | without a bearing term it holds a course, it does not turn toward the target |
| C | N x LOS rate(t - τ) + k x error(t - τ) | contains A (N = 0) and LOS-only (k = 0), so held-out data picks | the two inputs are correlated, so N and k may be poorly separated |

**Model choice:** use A unless C's held-out error beats A's, with a 95% bootstrap interval of the difference that excludes zero in C's favour. B is reported for reference and is never chosen.

In arena terms C has the same form as the proportional navigation baseline, plus a delay. If N comes out near 0 it is pure pursuit with a measured gain.

## Fit

1. **Pursuer:** frames where one animal is at advantage (the paper's definition; confirm the threshold in the authors' code by reading it, not running it). Also fit all frames within ±140° to check we recover about k = 7.6, R² 0.60. If not, find out why before going on.
2. **Signals:** horizontal plane only. Heading is the horizontal velocity direction; turn rate is its rate of change; error and LOS rate are from horizontal azimuth. Drop elevation above 70°.
3. **Delay:** τ searched over 0-80 ms in 4 ms steps on training folds only.
4. **Held out:** whole pairs, both animals together, 5-fold. If file names show that pairs share a recording, hold out whole recordings instead. **Individuals were not identified, so the same male may appear in both the fitting and the held-out data.** Held-out scores do not show that the rule carries over to new males.
5. **Report:** N, k, τ per fold; held-out R² and RMS turn rate for A, B, C and "predict no turn"; intervals by bootstrap over pairs. The model choice uses the per-pair difference in held-out RMS turn-rate error, A minus C: C only if the whole interval is above zero.

Known biases: the splines use future frames, so a short delay is poorly resolved; turn and error come from a closed loop, so the fit describes behaviour and does not show cause.

## From 3D to the 2D arena

- **Lost:** elevation, the 12.3° aim below the rival, diving and climbing turns, descending spirals, gravity.
- **Delay:** 16-24 ms is under half of one 50 ms step, so it rounds to 0 steps. The arena cannot show it.
- **Speed:** ours is fixed (hunter 15, prey 10.5). The paper finds that a faster pursuer under pure pursuit overshoots and loops.
- **Scale:** k is in 1/s and does not carry over by itself to a slower, larger world. Proposal, fixed before any run: use k as fitted and clip to the arena's 4 rad/s. It saturates at about 4 / 7.6 rad = 30° of error.
- **Goal:** the males keep a rival in view and avoid contact. The arena scores contact with fleeing prey.
- **Behind:** the fit covers ±140°. Using the same law further back is our choice, not data.

## Controller and comparison

- New controller `fitted` in its own file, using the existing tracker, search behaviour and controller interface. Only the steering line differs. Existing controllers and their parameter files stay as they are.
- It uses the model chosen above. Its gains and delay come from the data only and are never adjusted on arena results.
- **Current parameters, for a first look:** every controller keeps its version 1 parameters, and `fitted` borrows proportional navigation's tracker parameters. Nothing is tuned.
- Development seeds 0-199 only, five scenarios. No test seeds.

### Success test

For each scenario, over development seeds 0-199: `d = captured_fitted - captured_other` per seed. The statistic is the mean of `d`, with a 95% percentile bootstrap interval over seeds (10,000 resamples, bootstrap random seed 0).

- **`fitted` beats Kalman in a scenario only if that interval is entirely above zero.** An interval including zero means not shown to be better; entirely below zero means worse.
- The same intervals are reported against the dragonfly-inspired controller and proportional navigation.
- All five scenarios are reported, losses included. No pooled score, no correction for multiple comparisons.
- All of it is **provisional**: version 1 parameters on the version 2 arena.
- **No claim goes in a README or pitch until all controllers are retuned on version 2.**

## Needed before the fit

The zip and its README in `data/combat/`, and `scipy` to read `.mat` files (a new install).
