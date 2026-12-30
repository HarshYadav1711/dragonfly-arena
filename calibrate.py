"""Choose each scenario's SPEC v2 level with the Kalman baseline only. Development seeds only.

python calibrate.py   writes calibration.json; copy its "levels" into arena.V2

The rule, fixed before the first run: a scenario takes the first ladder level (arena.LEVELS) at which
Kalman captures at most 80% of seeds 0-199, screened with its v1 parameters. Kalman is then retuned on
the chosen levels; any scenario still above 80% moves up one level and the retune repeats. A level
below 40% is reported, not adjusted. The retuned parameters are thrown away.

This script must not import the dragonfly-inspired controller.
"""

import json
from multiprocessing import Pool
from pathlib import Path

import arena
import tune
from baselines import KalmanAgent, paths
from run import run_episode

LOW, HIGH = 0.40, 0.80
OUT = Path(__file__).with_name("calibration.json")


def use(levels):
    arena.V2.update(levels)


def cell(job):
    scenario, level = job
    agent = KalmanAgent(json.loads(paths("v1")[0].read_text())["params"]["kalman"])
    return sum(run_episode_at(agent, scenario, seed, level) for seed in tune.DEV_SEEDS) / len(tune.DEV_SEEDS)


def run_episode_at(agent, scenario, seed, level):
    arena.V2[scenario] = level
    return run_episode(agent, scenario, seed)[0]


def main():
    jobs = [(s, k) for s in arena.SCENARIOS for k in range(len(arena.LEVELS))]
    with Pool() as pool:
        rates = dict(zip(jobs, pool.map(cell, jobs)))
    screen = {s: [rates[s, k] for k in range(len(arena.LEVELS))] for s in arena.SCENARIOS}
    levels = {s: next((k for k, r in enumerate(screen[s]) if r <= HIGH), len(arena.LEVELS) - 1)
              for s in arena.SCENARIOS}

    rounds = []
    while True:
        print("retuning Kalman on levels", levels, flush=True)
        with Pool(initializer=use, initargs=(levels,)) as pool:
            params, _ = tune.search(pool, "kalman")
            results = pool.apply(tune.evaluate, [("kalman", params, tune.DEV_SEEDS, 1)])
        retuned = {s: results[s][0] for s in arena.SCENARIOS}
        rounds.append({"levels": dict(levels), "kalman_capture": retuned})
        print("retuned capture rates", retuned, flush=True)
        higher = [s for s in arena.SCENARIOS if retuned[s] > HIGH and levels[s] + 1 < len(arena.LEVELS)]
        if not higher:
            break
        for s in higher:
            levels[s] += 1

    OUT.write_text(json.dumps({
        "rule": __doc__.split("\n\n")[2].replace("\n", " "),
        "seeds": [tune.DEV_SEEDS[0], tune.DEV_SEEDS[-1]],
        "ladder": arena.LEVELS,
        "screen_capture_v1_params": screen,
        "retune_rounds": rounds,
        "levels": levels,
    }, indent=1) + "\n")
    print("screen", screen, "\nlevels", levels)


if __name__ == "__main__":
    main()
