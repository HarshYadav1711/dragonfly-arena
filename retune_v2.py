"""Second and final SPEC v2 tuning round, then the report. Development seeds only.

python retune_v2.py --prepare  rebuild the calibration Kalman, score the earlier settings
python retune_v2.py --sample   time a short sample and estimate the full run
python retune_v2.py            tune at 20 Hz and 2 Hz, then the report; finished controllers are skipped

Writes *_v2r2*.json parameter files and results/v2r2-dev-<timestamp>/. Earlier files are only read.
The first round (300 trials, *_v2*.json) is at commit 6f26f01.
"""

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import baselines
import dragonfly
import evaluate
import tune
import tune_dragonfly

ROOT = Path(__file__).parent
FILES = {  # rate: (baselines, dragonfly)
    20: (ROOT / "baselines_v2r2.json", ROOT / "dragonfly" / "params_v2r2.json"),
    2: (ROOT / "baselines_v2r2_2hz.json", ROOT / "dragonfly" / "params_v2r2_2hz.json"),
}
CALIBRATION = ROOT / "calibration_kalman.json"
TRIALS = 900  # per controller and rate
EDGE = 0.05  # of the range (log scale for "log"); ints must sit on the bound

# At import, so that spawned worker processes load the v2 files too.
baselines.CONFIG = tune.CONFIG = FILES[20][0]
baselines.CONFIG_2HZ = tune.CONFIG_2HZ = FILES[2][0]
dragonfly.CONFIG = tune_dragonfly.CONFIG = FILES[20][1]
dragonfly.CONFIG_2HZ = tune_dragonfly.CONFIG_2HZ = FILES[2][1]
evaluate.CONFIG_2HZ, evaluate.DRAGONFLY_2HZ = FILES[2]
tune.TRIALS = tune_dragonfly.TRIALS = TRIALS
NAMES = [*baselines.CONTROLLERS, "dragonfly"]


def params_in(path, name=None):
    data = json.loads(path.read_text())["params"]
    return data if name is None else data[name]


def extras(hz, name):
    """Earlier best settings, added to the search as they are."""
    suffix = "" if hz == 20 else "_2hz"
    found = {}
    if hz == 20:  # version 1 never tuned at 2 Hz
        found["version 1"] = ({**dragonfly.DEFAULTS, **params_in(ROOT / "dragonfly" / "params.json")}
                              if name == "dragonfly" else params_in(ROOT / "baselines.json", name))
        found["version 1"].pop("dt", None)
    found["v2 round 1"] = (params_in(ROOT / "dragonfly" / f"params_v2{suffix}.json") if name == "dragonfly"
                           else params_in(ROOT / f"baselines_v2{suffix}.json", name))
    if hz == 20 and name == "kalman" and CALIBRATION.exists():
        found["calibration"] = json.loads(CALIBRATION.read_text())["params"]
    return found


def per_scenario(pool, hz, name, params):
    period = tune.PERIODS[hz]
    if name == "dragonfly":
        results = tune_dragonfly.summary(pool.apply(tune_dragonfly.evaluate, [(params, (), tune.DEV_SEEDS, period)]))
    else:
        results = pool.apply(tune.evaluate, [(name, params, tune.DEV_SEEDS, period)])
    return {str(s): rate for s, (rate, _) in results.items()}


def rebuild_calibration(pool):
    """Calibration's last Kalman retune: 300 trials with the ranges of its day. Kept only if it matches."""
    space, trials = tune.SPACES["kalman"], tune.TRIALS
    tune.SPACES["kalman"] = {**space, "r": (0.5, 2.0, "float"), "confirm": (2, 6, "int")}
    tune.TRIALS = 300
    try:
        params, _ = tune.search(pool, "kalman")
    finally:
        tune.SPACES["kalman"], tune.TRIALS = space, trials
    got = per_scenario(pool, 20, "kalman", params)
    record = json.loads((ROOT / "calibration.json").read_text())["retune_rounds"][-1]["kalman_capture"]
    if got != record:
        sys.exit(f"calibration Kalman not recreated exactly: got {got}, recorded {record}")
    CALIBRATION.write_text(json.dumps({"params": params, "capture_rate": got}, indent=1) + "\n")


def prepare():
    with Pool() as pool:
        if not CALIBRATION.exists():
            rebuild_calibration(pool)
        for hz in FILES:
            for name in NAMES:
                for label, params in extras(hz, name).items():
                    rates = per_scenario(pool, hz, name, params)
                    print(f"{hz:>2} Hz {name:<10}{label:<12}" + " ".join(f"{r:6.1%}" for r in rates.values())
                          + f"  mean {np.mean(list(rates.values())):.1%}", flush=True)


def tune_all(pool, hz, period):
    base, fly = FILES[hz]
    for name in baselines.CONTROLLERS:
        data = json.loads(base.read_text()) if base.exists() else {"params": {}, "search": {
            "trials_per_controller": TRIALS, "screen_seeds": [0, 49], "finalists": tune.FINALISTS,
            "final_seeds": [0, 199], "search_seed": tune.SEARCH_SEED, "spaces": {}, "results": {}}}
        if name in data["params"]:
            continue
        data["params"][name], data["search"]["results"][name] = tune.search(pool, name, period, extras(hz, name))
        data["search"]["spaces"][name] = tune.space_for(name, period)
        base.write_text(json.dumps(data, indent=1) + "\n")  # after each, so a stopped run resumes
    if not fly.exists():
        tune_dragonfly.search(pool, period, extras(hz, "dragonfly"))


def chosen_from():
    """Which candidate each controller ended on, and what the earlier settings got."""
    lines = ["## Earlier settings as candidates", "",
             "Mean capture rate over the 5 scenarios, seeds 0-199.", "",
             "| rate | controller | chosen | chosen mean | earlier settings |", "|---|---|---|---|---|"]
    for hz, (base, fly) in FILES.items():
        for name in NAMES:
            log = (json.loads(fly.read_text())["search"] if name == "dragonfly"
                   else json.loads(base.read_text())["search"]["results"][name])
            best = log["best_trial"]
            label = next((k for k, v in log["extra"].items() if v["trial"] == best), f"random trial {best}")
            rate = next(f["dev_capture_rate"] for f in log["finalists"] if f["trial"] == best)
            earlier = ", ".join(f"{k} {v['dev_capture_rate']:.1%}" for k, v in log["extra"].items())
            lines.append(f"| {hz} Hz | {name} | {label} | {rate:.1%} | {earlier} |")
    return lines



def at_edge(value, low, high, kind):
    """"low", "high" or None."""
    if kind == "int":
        return "low" if value <= low else "high" if value >= high else None
    f = math.log if kind == "log" else float
    where = (f(value) - f(low)) / (f(high) - f(low))
    return "low" if where <= EDGE else "high" if where >= 1 - EDGE else None


def edges():
    lines = []
    for hz, (base, fly) in FILES.items():
        period = tune.PERIODS[hz]
        chosen = {name: (p, tune.space_for(name, period))
                  for name, p in json.loads(base.read_text())["params"].items()}
        chosen["dragonfly"] = (json.loads(fly.read_text())["params"], tune_dragonfly.space_for(period))
        for name, (params, space) in chosen.items():
            for key, (low, high, kind) in space.items():
                side = at_edge(params[key], low, high, kind)
                if side:
                    lines.append(f"- {hz} Hz {name} `{key}` = {params[key]} ({side} edge of {low} to {high}, {kind})")
    return lines


def sample():
    """Time a few random trials of each search on the real pool and scale to the full budget."""
    episodes = 5 * (tune.TRIALS * len(tune.SCREEN_SEEDS) + tune.FINALISTS * len(tune.DEV_SEEDS))
    seeds, trials = range(4), 48
    total = 0.0
    with Pool() as pool:
        pool.map(math.sqrt, range(1000), chunksize=1)  # start the workers before timing
        pool.map(tune.evaluate, [("kalman", {}, range(1), 1)] * 16)
        for hz, period in tune.PERIODS.items():
            for name in [*baselines.CONTROLLERS, "dragonfly"]:
                rng = np.random.default_rng(1)
                fly = name == "dragonfly"
                space = tune_dragonfly.space_for(period) if fly else tune.space_for(name, period)
                params = [tune.sample(rng, space) for _ in range(trials)]
                start = time.perf_counter()
                if fly:
                    pool.map(tune_dragonfly.evaluate, [(p, (), seeds, period) for p in params])
                else:
                    pool.map(tune.evaluate, [(name, p, seeds, period) for p in params])
                seconds = (time.perf_counter() - start) / (trials * 5 * len(seeds)) * episodes
                total += seconds
                print(f"{hz:>2} Hz {name:<10} about {seconds / 60:.1f} min", flush=True)
    print(f"search total about {total / 60:.0f} min on {os.cpu_count()} processes")


def against(out):
    """Dragonfly-inspired minus Kalman and minus PN, every scenario and rate, in one table."""
    rows = evaluate.index(evaluate.load(out / "episodes.csv"))
    lines = ["## Dragonfly-inspired minus Kalman and proportional navigation", "",
             "Capture-rate points, paired 95% interval, development seeds. Below zero: a loss.", "",
             "| rate | scenario | dragonfly | kalman | pn | minus kalman | minus pn |", "|---|---|---|---|---|---|---|"]
    for hz, suffix in ((20, ""), (2, "@2hz")):
        for s, label in evaluate.SCENARIOS.items():
            names = [n + suffix for n in ("dragonfly", "kalman", "pn")]
            rates = [np.mean([rows[n, s, seed]["captured"] for seed in tune.DEV_SEEDS]) for n in names]
            diffs = [evaluate._show(evaluate.paired(rows, names[0], n, s, tune.DEV_SEEDS, "captured"), "captured")
                     for n in names[1:]]
            lines.append(f"| {hz} Hz | {s} {label} | " + " | ".join([f"{r:.1%}" for r in rates] + diffs) + " |")
    lines += ["", "## Ablations at 2 Hz", "",
              "Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.", "",
              "| variant | " + " | ".join(evaluate.SCENARIOS.values()) + " |", "|" + "---|" * 6]
    for name in evaluate.ABLATIONS:
        lines.append(f"| {name} | " + " | ".join(
            evaluate._show(evaluate.paired(rows, "dragonfly@2hz", name + "@2hz", s, tune.DEV_SEEDS, "captured"), "captured")
            for s in evaluate.SCENARIOS) + " |")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true", help="only rebuild and score the earlier settings")
    mode.add_argument("--sample", action="store_true", help="only time a short sample")
    args = parser.parse_args()
    if args.sample:
        return sample()
    if args.prepare:
        return prepare()
    if not CALIBRATION.exists():
        sys.exit("run --prepare first")

    start = time.perf_counter()
    with Pool() as pool:
        for hz, period in tune.PERIODS.items():
            print(f"== {hz} Hz ({(time.perf_counter() - start) / 60:.0f} min so far)", flush=True)
            tune_all(pool, hz, period)

    out = evaluate.RESULTS / f"v2r2-dev-{datetime.now():%Y%m%d-%H%M%S}"
    evaluate.run(out, tune.DEV_SEEDS, range(0), os.cpu_count())
    found = edges()
    text = "\n".join([f"## Chosen values at the edge of the search range (within {EDGE:.0%})", "",
                      *(found or ["- None."]), "", *chosen_from(), "", *against(out)])
    (out / "SUMMARY.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"done in {(time.perf_counter() - start) / 60:.0f} min: {out}")


if __name__ == "__main__":
    assert at_edge(5, 5, 80, "int") == "low" and at_edge(40, 5, 80, "int") is None
    assert at_edge(1.95, 0.5, 2.0, "float") == "high" and at_edge(1, 1, 200, "log") == "low"
    main()
