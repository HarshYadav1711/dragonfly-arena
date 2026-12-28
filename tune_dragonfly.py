"""Tune the dragonfly-inspired controller and run its ablations, on development seeds only.

python tune_dragonfly.py                    random search with the Kalman budget, writes dragonfly/params.json
python tune_dragonfly.py --report           ablation table on the development seeds
python tune_dragonfly.py --off gain units   one variant with those parts switched off
"""

import argparse
import json
from multiprocessing import Pool

import numpy as np

from arena import DT, SCENARIOS
from baselines import KalmanAgent
from dragonfly import CONFIG, DEFAULTS, PARTS, DragonflyAgent
from run import run_episode
from tune import DEV_SEEDS, FINALISTS, SCREEN_SEEDS, SEARCH_SEED, TRIALS, sample, score

SPACE = {
    "boost": (0.0, 1.0, "float"), "suppression": (0.0, 0.5, "float"), "sigma": (1.5, 15, "log"),
    "offset": (0.0, 4.0, "float"), "coast_steps": (4, 8, "int"),
    "range": (5, 200, "log"), "match_radius": (2.0, 8.0, "float"), "decay": (0.5, 0.98, "float"),
    "priming": (0.0, 2.0, "float"), "resist": (0.0, 1.5, "float"), "window": (4, 16, "int"),
    "max_miss": (5, 80, "int"),
    "lag": (1, 16, "int"), "unit_decay": (0.0, 0.95, "float"),
    "gain": (1, 20, "log"), "lead": (0.0, 1.2, "float"), "gaze_alpha": (0.1, 1.0, "float"),
}


def evaluate(job):
    """Return {scenario: [(captured, seconds), ...]} over the seeds. params None means Kalman."""
    params, off, seeds = job
    assert seeds.start >= 0 and seeds.stop <= 200, "development seeds only"
    agent = KalmanAgent() if params is None else DragonflyAgent(params, **{part: False for part in off})
    results = {}
    for scenario in SCENARIOS:
        episodes = [run_episode(agent, scenario, seed)[:2] for seed in seeds]
        results[scenario] = [(captured, steps * DT) for captured, steps in episodes]
    return results


def summary(results):
    """The {scenario: (capture rate, median capture time)} form that tune.score ranks."""
    out = {}
    for scenario, episodes in results.items():
        times = [t for captured, t in episodes if captured]
        out[scenario] = (len(times) / len(episodes), float(np.median(times)) if times else None)
    return out


def search(pool):
    rng = np.random.default_rng([SEARCH_SEED, 3])  # 0-2 are the baselines
    trials = [{k: DEFAULTS[k] for k in SPACE}] + [sample(rng, SPACE) for _ in range(TRIALS - 1)]
    screened = [score(summary(r)) for r in pool.map(evaluate, [(p, (), SCREEN_SEEDS) for p in trials])]
    top = sorted(range(TRIALS), key=screened.__getitem__, reverse=True)[:FINALISTS]
    full = [score(summary(r)) for r in pool.map(evaluate, [(trials[i], (), DEV_SEEDS) for i in top])]
    best = max(range(len(top)), key=full.__getitem__)
    CONFIG.write_text(json.dumps({
        "params": trials[top[best]],
        "search": {
            "method": "the baselines' procedure (tune.py): screen all trials, re-run the finalists on all dev seeds",
            "search_seed": SEARCH_SEED,
            "trials": TRIALS,
            "screen_seeds": [SCREEN_SEEDS[0], SCREEN_SEEDS[-1]],
            "finalists_count": FINALISTS,
            "final_seeds": [DEV_SEEDS[0], DEV_SEEDS[-1]],
            "episodes": 5 * (TRIALS * len(SCREEN_SEEDS) + FINALISTS * len(DEV_SEEDS)),
            "space": SPACE,
            "best_trial": top[best],
            "finalists": [
                {"trial": i, "screen_capture_rate": round(screened[i][0], 4), "dev_capture_rate": round(s[0], 4)}
                for i, s in zip(top, full)
            ],
        },
    }, indent=1) + "\n")
    print(f"best trial {top[best]}, dev mean capture rate {full[best][0]:.3f}")


def difference(full, other):
    """Paired capture-rate difference (other - full) with a 95% bootstrap interval, as in SPEC.md."""
    d = np.array([float(b[0]) - float(a[0]) for a, b in zip(full, other)])
    means = d[np.random.default_rng(0).integers(len(d), size=(10_000, len(d)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return f"{d.mean() * 100:+.1f} [{low * 100:+.1f}, {high * 100:+.1f}]"


def report(pool):
    params = json.loads(CONFIG.read_text())["params"]
    variants = {"full": (params, ())}
    variants |= {f"no {part}": (params, (part,)) for part in PARTS}
    variants |= {"all off": (params, PARTS), "kalman": (None, ())}
    results = dict(zip(variants, pool.map(evaluate, [(*v, DEV_SEEDS) for v in variants.values()])))

    print(f"Development seeds {DEV_SEEDS[0]}-{DEV_SEEDS[-1]} (also the tuning seeds, so optimistic).")
    print("\ncapture rate / median capture time of captured episodes (s)")
    print(f"{'scenario':<28}" + "".join(f"{name:>14}" for name in variants))
    tables = {name: summary(r) for name, r in results.items()}
    for scenario, label in SCENARIOS.items():
        cells = []
        for table in tables.values():
            rate, time = table[scenario]
            cells.append(f"{rate:.1%} / " + ("-" if time is None else f"{time:.2f}"))
        print(f"{scenario} {label:<26}" + "".join(f"{c:>14}" for c in cells))
    print(f"{'mean capture rate':<28}" + "".join(f"{score(t)[0]:>13.1%} " for t in tables.values()))

    print("\nchange from full, capture-rate points, paired 95% interval (negative = the part helps)")
    for name in list(variants)[1:]:
        print(f"\n{name}")
        for scenario, label in SCENARIOS.items():
            print(f"  {scenario} {label:<26}{difference(results['full'][scenario], results[name][scenario])}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report", action="store_true", help="do not tune, only print the ablation table")
    mode.add_argument("--off", nargs="+", choices=PARTS, help="run one variant with these parts off")
    args = parser.parse_args()
    with Pool() as pool:
        if args.off:
            table = summary(pool.apply(evaluate, [(json.loads(CONFIG.read_text())["params"], args.off, DEV_SEEDS)]))
            for scenario, label in SCENARIOS.items():
                print(f"{scenario} {label:<26}{table[scenario][0]:.1%}")
        else:
            if not args.report:
                search(pool)
            report(pool)


if __name__ == "__main__":
    main()
