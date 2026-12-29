"""Fit turn_rate(t) = N * los_rate(t - delay) to recorded FLY flights (not dragonflies).

Data: Fabian et al. 2019, https://zenodo.org/records/5024278 (CC0), extracted to
data/flies/extracted. Nothing here feeds the dragonfly-inspired controller.
Run: python fit_flies.py
"""
import hashlib
from pathlib import Path

import numpy as np
from scipy.io import loadmat
from scipy.signal import savgol_filter

DATA = Path("data/flies/extracted/Data Publishing")
OUT = Path("results/flies_fit.md")
DT = 0.001                      # 1000 frames per second (paper, section 2)
DELAYS = np.arange(0, 61)       # ms
# Trimming is the paper's: skip the first 20% (take-off), stop 1 cm before contact.
SKIP, STOP_MM = 0.2, 10.0
WINDOW = 21                     # ms, Savitzky-Golay smoothing; others are reported, not chosen
# A near-still fly has no heading. Added AFTER the first fit was seen, so both are reported.
MIN_SPEED = 100.0               # mm/s
BOOT, SEED = 2000, 0            # bootstrap over flights; unrelated to the arena's seeds
SPECIES = ("Holcocephala", "Coenosia")


def load_flights(species):
    """Unique flights as (condition, fly, bead). Erratic first: 13 are copied into 'linear'."""
    seen, out = set(), []
    for cond in ("erratic", "linear"):
        for f in sorted((DATA / f"{species} {cond} targets").glob("*.mat")):
            m = loadmat(f)
            fly, bead = np.asarray(m["fly"], float), np.asarray(m["bead"], float)
            key = hashlib.sha256(fly.tobytes() + bead.tobytes()).digest()
            if fly.shape != bead.shape or fly.shape[1] != 3 or not np.isfinite(fly + bead).all():
                raise ValueError(f"bad flight file: {f}")
            if key not in seen:
                seen.add(key)
                out.append((cond, fly, bead))
    if not out:
        raise SystemExit(f"no {species} flights under {DATA}")
    return out


def rates(fly, bead, window=WINDOW):
    """Angular velocity vectors (rad/s) of the fly's heading and of the line of sight,
    with range (mm) and fly speed (mm/s)."""
    d = lambda x, k: savgol_filter(x, window, 3, deriv=k, delta=DT, axis=0)
    v, a = d(fly, 1), d(fly, 2)
    r, rv = d(bead - fly, 0), d(bead - fly, 1)
    turn = np.cross(v, a) / np.sum(v * v, axis=1, keepdims=True)
    los = np.cross(r, rv) / np.sum(r * r, axis=1, keepdims=True)
    return turn, los, np.linalg.norm(bead - fly, axis=1), np.linalg.norm(v, axis=1)


def stats(turn, los, rng, speed, skip=SKIP, stop_mm=STOP_MM, min_speed=MIN_SPEED):
    """Sufficient statistics of one flight for every delay, on the same turn samples."""
    near = np.flatnonzero(rng < stop_mm)
    end = near[0] if near.size else len(rng)
    start = max(int(skip * len(rng)), DELAYS[-1])
    if end - start < 2:
        return None
    use = speed[start:end] >= min_speed
    if use.sum() < 2:
        return None
    y = turn[start:end][use]
    x = [los[start - t:end - t][use] for t in DELAYS]
    return (np.array([np.sum(s * s) for s in x]), np.array([np.sum(s * y) for s in x]),
            np.sum(y * y), y.sum(axis=0), len(y))


def fit(xx, xy, yy):
    """Least-squares (delay index, N, squared error) over all delays."""
    sse = yy - xy ** 2 / xx
    i = int(np.argmin(sse))
    return i, xy[i] / xx[i], sse[i]


def evaluate(S):
    """Leave one whole flight out, then bootstrap flights for 95% intervals."""
    xx, xy, yy, ys, n = (np.array(c) for c in zip(*S))
    held = []
    for k in range(len(S)):
        i, gain, _ = fit(xx.sum(0) - xx[k], xy.sum(0) - xy[k], yy.sum() - yy[k])
        held.append(yy[k] - 2 * gain * xy[k, i] + gain ** 2 * xx[k, i])
    held = np.array(held)

    def summary(w):  # w = how many times each flight is drawn
        i, gain, _ = fit(w @ xx, w @ xy, w @ yy)
        spread = w @ yy - np.sum((w @ ys) ** 2) / (w @ n)
        deg = lambda sse: np.degrees(np.sqrt(sse / (w @ n)))
        return np.array([DELAYS[i], gain, deg(w @ held), deg(w @ yy), 1 - (w @ held) / spread])

    g = np.random.default_rng(SEED)
    boot = np.array([summary(np.bincount(g.integers(len(S), size=len(S)), minlength=len(S)))
                     for _ in range(BOOT)])
    point = summary(np.ones(len(S)))
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    return point, lo, hi, np.degrees(np.sqrt(held / n)), held, n


def species_stats(flights, window=WINDOW, **trim):
    kept = [(c, s) for c, f, b in flights if (s := stats(*rates(f, b, window), **trim))]
    return [c for c, _ in kept], [s for _, s in kept]


def main():
    lines = ["# Turn-rate fit, recorded FLIES (robber fly and killer fly, not dragonflies)", "",
             "Model: turn rate(t) = N x line-of-sight rate(t - delay), 3D, pooled least squares.",
             "Error is on whole flights left out one at a time. 95% intervals: bootstrap over "
             "flights. These numbers are not used by the dragonfly-inspired controller.",
             "Data: Fabian et al. 2019, https://zenodo.org/records/5024278 (CC0). "
             "Made by `python fit_flies.py`.", "",
             "Trimming: first 20% of each flight and the last 1 cm are dropped (the paper's rule). "
             "The speed rule also drops samples where the fly moves under 0.1 m/s, because its "
             "heading is then undefined. It was added after the first fit was seen.", "",
             "| Fly species | Speed rule | Flights | Samples | Delay (ms) | Gain N | "
             "Held-out RMSE (deg/s) | RMSE if no turn (deg/s) | Held-out R² |",
             "|---|---|---|---|---|---|---|---|---|"]
    detail, sens = [], []
    for sp in SPECIES:
        flights = load_flights(sp)
        for rule, speed in (("none (paper trim only)", 0.0), ("0.1 m/s", MIN_SPEED)):
            cond, S = species_stats(flights, min_speed=speed)
            p, lo, hi, per, held, n = evaluate(S)
            cell = lambda j, f: f"{p[j]:{f}} [{lo[j]:{f}}, {hi[j]:{f}}]"
            lines.append(f"| {sp} | {rule} | {len(S)} of {len(flights)} | {n.sum()} | "
                         f"{cell(0, '.0f')} | {cell(1, '.2f')} | {cell(2, '.0f')} | "
                         f"{cell(3, '.0f')} | {cell(4, '.2f')} |")
        # Detail and sensitivity below are for the speed-rule fit (the last one above).
        q = np.percentile(per, [25, 50, 75])
        detail.append(f"- {sp}: per-flight held-out RMSE median {q[1]:.0f} deg/s "
                      f"(quartiles {q[0]:.0f} to {q[2]:.0f}).")
        cond = np.array(cond)
        for c in ("linear", "erratic"):
            m = cond == c
            detail.append(f"  - {c} targets, {m.sum()} flights: held-out RMSE "
                          f"{np.degrees(np.sqrt(held[m].sum() / n[m].sum())):.0f} deg/s.")
        for label, kw in [("chosen settings", {}), ("speed rule 0.05 m/s", {"min_speed": 50.0}),
                          ("speed rule 0.2 m/s", {"min_speed": 200.0}), ("smoothing 11 ms", {"window": 11}),
                          ("smoothing 41 ms", {"window": 41}), ("skip first 0%", {"skip": 0.0}),
                          ("skip first 40%", {"skip": 0.4}), ("stop 5 mm out", {"stop_mm": 5.0}),
                          ("stop 20 mm out", {"stop_mm": 20.0})]:
            v = evaluate_point(species_stats(flights, **kw)[1])
            sens.append(f"| {sp} | {label} | {v[0]:.0f} | {v[1]:.2f} | {v[2]:.2f} |")
    lines += ["", "## Per flight and target type (with speed rule)", ""] + detail + [
        "", "## Sensitivity to processing choices (in-sample, with speed rule unless stated)", "",
        "| Fly species | Setting | Delay (ms) | Gain N | R² |", "|---|---|---|---|---|"] + sens
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(OUT.read_text(encoding="utf-8"))


def evaluate_point(S):
    """In-sample (delay, N, R²) without the bootstrap."""
    xx, xy, yy, ys, n = (np.sum(c, axis=0) for c in zip(*S))
    i, gain, sse = fit(xx, xy, yy)
    return DELAYS[i], gain, 1 - sse / (yy - np.sum(ys ** 2) / n)


if __name__ == "__main__":
    main()
