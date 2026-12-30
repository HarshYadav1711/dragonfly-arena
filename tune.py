"""Tune the baselines on development seeds only.

python tune.py           random search, writes baselines.json
python tune.py --report  print dev-seed results for the saved parameters
python tune.py --hz 2    the same for controllers held to 2 Hz (baselines_2hz.json)
"""

import argparse
import json
import math
from multiprocessing import Pool

import numpy as np

from arena import DT, SCENARIOS
from baselines import CONTROLLERS, paths
from run import Held, run_episode

SEARCH_SEED = 0
TRIALS = 300  # per controller, the same for all
SCREEN_SEEDS = range(0, 50)
FINALISTS = 20
DEV_SEEDS = range(0, 200)

# name: (low, high, kind). "log" samples log-uniformly, "int" includes both ends.
TRACKER_SPACE = {
    "q": (1, 200, "log"), "r": (0.5, 6.0, "float"), "gate": (4, 25, "float"),
    "confirm": (2, 6, "int"), "max_coast": (5, 80, "int"), "speed_snap": (0.0, 1.0, "float"),
    "visit": (0.0, 2.5, "float"), "flee_radius": (10, 25, "float"),
    "flee_weight": (0, 60, "float"), "stick": (0, 30, "float"),
}
SPACES = {
    "chase": {"gate": (1, 20, "float"), "grow": (0.0, 2.0, "float"), "max_coast": (1, 80, "int"), "gain": (1, 20, "log")},
    "pn": {**TRACKER_SPACE, "q": (1, 400, "log"), "stick": (0, 60, "float"),
           "n": (0.0, 8.0, "float"), "gain": (0.5, 40, "log")},
    "kalman": {**TRACKER_SPACE, "confirm": (2, 12, "int"), "lead": (0.0, 1.2, "float"), "gain": (1, 20, "log")},
}


PERIODS = {20: 1, 2: 10}  # decisions per second -> steps between decisions

# At 2 Hz: step counts are divided by 10, per-call distances widened, proportional gains divided by 10.
SPACES_2HZ = {
    "chase": {"gate": (1, 25, "float"), "grow": (0.0, 40.0, "float"), "max_coast": (1, 8, "int"), "gain": (0.1, 2, "log")},
    "pn": {"max_coast": (1, 8, "int"), "visit": (0.0, 8.0, "float"), "gain": (0.05, 4, "log")},
    "kalman": {"max_coast": (1, 8, "int"), "visit": (0.0, 8.0, "float"), "gain": (0.1, 2, "log")},
}
CONFIG, CONFIG_2HZ = paths("v1")  # this script never writes the final v2r2 files


def space_for(name, period):
    return SPACES[name] if period == 1 else {**SPACES[name], **SPACES_2HZ[name]}


def clip(params, space):
    """Trial 0: the defaults, moved inside this rate's ranges."""
    return {k: min(max(params[k], low), high) for k, (low, high, _) in space.items()}


def sample(rng, space):
    params = {}
    for key, (low, high, kind) in space.items():
        if kind == "int":
            params[key] = int(rng.integers(low, high + 1))
        elif kind == "log":
            params[key] = round(math.exp(rng.uniform(math.log(low), math.log(high))), 4)
        else:
            params[key] = round(float(rng.uniform(low, high)), 4)
    return params


def evaluate(job):
    """Return {scenario: (capture rate, median capture time in s or None)}."""
    name, params, seeds, period = job
    assert seeds.start >= 0 and seeds.stop <= 200, "development seeds only"
    agent = Held(CONTROLLERS[name](params, period), period)
    results = {}
    for scenario in SCENARIOS:
        times = []
        for seed in seeds:
            captured, steps, _ = run_episode(agent, scenario, seed)
            if captured:
                times.append(steps * DT)
        results[scenario] = (len(times) / len(seeds), float(np.median(times)) if times else None)
    return results


def score(results):
    """Mean capture rate over scenarios; faster median capture breaks ties."""
    rates = [rate for rate, _ in results.values()]
    times = [20.0 if t is None else t for _, t in results.values()]
    return (float(np.mean(rates)), -float(np.mean(times)))


def search(pool, name, period=1, extra={}):
    """extra: {label: params} that skip the screen cut and always reach the finalists."""
    agent = CONTROLLERS[name]
    rng = np.random.default_rng([SEARCH_SEED, list(SPACES).index(name)])
    # Trial 0 is the hand-picked default, so tuning can never end below it on the screen seeds.
    space = space_for(name, period)
    trials = [clip(agent({}, period).p, space)] + [sample(rng, space) for _ in range(TRIALS - 1)]
    trials += list(extra.values())
    screened = [score(r) for r in pool.map(evaluate, [(name, p, SCREEN_SEEDS, period) for p in trials])]
    top = sorted(range(TRIALS), key=screened.__getitem__, reverse=True)[:FINALISTS]
    top += range(TRIALS, len(trials))
    full = pool.map(evaluate, [(name, trials[i], DEV_SEEDS, period) for i in top])
    best = max(range(len(top)), key=lambda k: score(full[k]))
    print(f"{name}: best trial {top[best]}, dev mean capture rate {score(full[best])[0]:.3f}")
    finalists = [
        {"trial": i, "screen_capture_rate": round(screened[i][0], 4), "dev_capture_rate": round(score(r)[0], 4)}
        for i, r in zip(top, full)
    ]
    extras = {label: finalists[top.index(TRIALS + n)] for n, label in enumerate(extra)}
    return trials[top[best]], {"best_trial": top[best], "finalists": finalists, "extra": extras}


def report(pool, period=1):
    params = json.loads((CONFIG if period == 1 else CONFIG_2HZ).read_text())["params"]
    results = pool.map(evaluate, [(name, params[name], DEV_SEEDS, period) for name in CONTROLLERS])
    print(f"Development seeds {DEV_SEEDS[0]}-{DEV_SEEDS[-1]} (also the tuning seeds, so optimistic).")
    print("capture rate / median capture time of captured episodes")
    print(f"{'scenario':<28}" + "".join(f"{name:>17}" for name in CONTROLLERS))
    for scenario, label in SCENARIOS.items():
        cells = []
        for result in results:
            rate, time = result[scenario]
            cells.append(f"{rate:.1%} / " + ("-" if time is None else f"{time:.2f} s"))
        print(f"{scenario} {label:<26}" + "".join(f"{c:>17}" for c in cells))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="do not tune, only print results")
    parser.add_argument("--hz", type=int, default=20, choices=PERIODS, help="decisions per second")
    args = parser.parse_args()
    period = PERIODS[args.hz]
    with Pool() as pool:
        if not args.report:
            found = {name: search(pool, name, period) for name in CONTROLLERS}
            (CONFIG if period == 1 else CONFIG_2HZ).write_text(json.dumps({
                "params": {name: params for name, (params, _) in found.items()},
                "search": {
                    "method": "random search (trial 0 = defaults): screen all trials, re-run the finalists on all dev seeds",
                    "objective": "mean capture rate over the 5 scenarios, then lower mean median capture time",
                    "search_seed": SEARCH_SEED,
                    "trials_per_controller": TRIALS,
                    "screen_seeds": [SCREEN_SEEDS[0], SCREEN_SEEDS[-1]],
                    "finalists": FINALISTS,
                    "final_seeds": [DEV_SEEDS[0], DEV_SEEDS[-1]],
                    "episodes_per_controller": 5 * (TRIALS * len(SCREEN_SEEDS) + FINALISTS * len(DEV_SEEDS)),
                    "spaces": {name: space_for(name, period) for name in CONTROLLERS},
                    "results": {name: log for name, (_, log) in found.items()},
                },
            }, indent=1) + "\n")
        report(pool, period)


if __name__ == "__main__":
    main()
