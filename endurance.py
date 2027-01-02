"""Continuous mode: prey after prey for a fixed simulated time, to measure resource use over long runs.

python endurance.py --estimate     probe and print the expected run time, nothing else
python endurance.py                every classical controller, 5 scenarios, seeds 20000-20009, 3 repeats
python endurance.py --only kalman dragonfly --add mine=module:factory[@period]

The world keeps its hunter and obstacles for the whole run. A new prey appears after each catch, or
after the episode limit (a miss). Its start and motion come from (scenario, seed, prey number) only,
so it can appear anywhere, also near the hunter. A prey still alive at the end counts as neither.

reset(seed) is called once per run; at each new prey, new_target() if the controller has it, else
reset(seed) again.

Each cell (controller, scenario, repeat) uses two fresh processes: one runs the world and records
what the controller saw; the other holds the controller alone, is fed that recording and is measured.

Writes results/endurance-<timestamp>/: meta.json, raw.json and SUMMARY.md.
"""

import argparse
import json
import pickle
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import psutil

from arena import DT, SCENARIOS, Arena
from benchmark import BUILTIN, MIB, build, git, peak_rss
from run import agent_seed

ROOT = Path(__file__).parent
MINUTE = round(60 / DT)  # steps
SEEDS = range(20000, 30000)  # development; 30000 and above are reserved for final runs
CPU_BLOCK = 0.2  # seconds of CPU per run to time: Windows counts it in 15.6 ms ticks


class World(Arena):
    """An Arena whose prey is replaced in place."""

    def __init__(self, scenario, seed):
        super().__init__(scenario, seed)  # obstacles and the hunter's start
        self.number = 0
        self.new_prey()

    def new_prey(self):
        self.number += 1  # from 1: numpy treats a trailing 0 as absent
        layout, self._motion, self._noise, self._drop, self._jink = (
            np.random.default_rng([self.seed, self.scenario, stream, self.number]) for stream in range(10, 15)
        )
        n = len(self.pos)
        # 30 units from a drawn point, not from the hunter, which differs between controllers.
        anchor = self._free_point(layout)
        self.pos = np.array([self._free_point(layout, away_from=anchor) for _ in range(n)])
        self.dirs = layout.uniform(-np.pi, np.pi, n)
        self._rates, self._timers = np.zeros(n), np.zeros(n)
        self._hidden, self._offset = np.zeros(n, bool), 0.0
        self.t, self.captured = 0, False
        self.obs = self.observe()


def change_target(agent, seed):
    new_target = getattr(agent, "new_target", None)
    if new_target:
        new_target()
    else:
        agent.reset(seed)


def simulate(agent, period, scenario, seed, steps, record=None):
    """One run. record(item) receives every call made on the controller, for the replay."""
    record = record or (lambda item: None)
    world = World(scenario, seed)
    controller_seed = agent_seed(scenario, seed)
    agent.reset(controller_seed)
    record(("reset", controller_seed))
    catches, misses, turn = 0, 0, 0.0
    preys = [(tuple(world.pos[0].tolist()), float(world.dirs[0]))]
    for step in range(1, steps + 1):
        if world.t % period == 0:
            turn = agent.act(world.obs)
            record(("act", world.obs, turn))
        world.step(turn)
        if step % MINUTE == 0:
            record(("minute",))
        if world.done and step < steps:
            catches, misses = catches + world.captured, misses + (not world.captured)
            world.new_prey()
            preys.append((tuple(world.pos[0].tolist()), float(world.dirs[0])))
            change_target(agent, controller_seed)
            record(("new", controller_seed))
    if world.done:  # ended on the last step
        catches, misses = catches + world.captured, misses + (not world.captured)
    return {"catches": int(catches), "misses": int(misses), "preys": preys}


def record_cell(spec, scenario, seeds, steps, path):
    agent, period = build(spec)
    runs = []
    with path.open("wb") as file:
        for seed in seeds:
            result = simulate(agent, period, scenario, seed, steps, lambda item: pickle.dump(item, file))
            runs.append({"seed": seed, "catches": result["catches"], "misses": result["misses"]})
            pickle.dump(("end",), file)
    return runs


def read_runs(path):
    """The recording one run at a time, as a lazy iterator of calls."""
    with path.open("rb") as file:
        while file.peek(1):
            yield iter(lambda: pickle.load(file), ("end",))


def replay(agent, item):
    if item[0] == "act":
        return agent.act(item[1])
    if item[0] == "reset":
        agent.reset(item[1])
    elif item[0] == "new":
        change_target(agent, item[1])


def measure_cell(spec, path, n_runs, steps):
    """The controller alone. Must run in a process of its own."""
    process = psutil.Process()
    rss_before = process.memory_info().rss  # interpreter, numpy, the arena module
    start = time.perf_counter()
    agent, _ = build(spec)  # imports the controller and loads its parameters
    load = time.perf_counter() - start

    minutes = steps // MINUTE
    # Allocated and written up front, so the harness does not grow while memory is sampled.
    wall = np.full(n_runs * steps, np.nan)
    minute_of = np.full(n_runs * steps, -1, np.int32)
    rss = np.full((n_runs, minutes), np.nan)
    decisions = 0
    # Pass 1: one record in memory at a time, for latency and memory.
    for run, calls in enumerate(read_runs(path)):
        minute = 0
        for item in calls:
            if item[0] == "act":
                start = time.perf_counter()
                turn = agent.act(item[1])
                wall[decisions] = time.perf_counter() - start
                minute_of[decisions] = minute
                decisions += 1
                assert turn == item[2] or turn != turn, "controller is not deterministic"
            elif item[0] == "minute":
                rss[run, minute] = process.memory_info().rss / MIB
                minute += 1
            else:
                replay(agent, item)
    peak = peak_rss()  # before pass 2 holds whole runs in memory

    # Pass 2: CPU time of the controller calls alone, repeated until the clock can resolve it.
    cpu = 0.0
    for calls in read_runs(path):
        calls = [item for item in calls if item[0] != "minute"]
        passes, begin = 0, time.process_time()
        while passes == 0 or time.process_time() - begin < CPU_BLOCK:
            for item in calls:
                replay(agent, item)
            passes += 1
        cpu += (time.process_time() - begin) / passes

    wall, minute_of = 1000 * wall[:decisions], minute_of[:decisions]
    return {
        "decisions": decisions,
        "median_ms": float(np.median(wall)),
        "p95_ms": float(np.percentile(wall, 95)),
        "cpu_ms_per_sim_s": 1000 * cpu / (n_runs * steps * DT),
        "peak_mib": peak / MIB,
        "rss_before_mib": rss_before / MIB,
        "load_ms": 1000 * load,
        "minutes": [{"median_ms": float(np.median(wall[minute_of == m])),
                     "p95_ms": float(np.percentile(wall[minute_of == m], 95)),
                     "rss_mib": float(rss[:, m].max())} for m in range(minutes)],
        "rss_mib_samples": rss.tolist(),  # [run][minute], runs in order in one process
    }


def child(*args):
    done = subprocess.run([sys.executable, str(Path(__file__)), "--one", *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(done.stderr)
    return json.loads(done.stdout.splitlines()[-1])


def run_cell(spec, scenario, seeds, steps):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "recording.pickle"
        runs = child("record", spec, scenario, seeds[0], len(seeds), steps, path)
        measured = child("measure", spec, scenario, seeds[0], len(seeds), steps, path)
    catches = sum(r["catches"] for r in runs)
    return {"catches": catches, "misses": sum(r["misses"] for r in runs),
            "catches_per_min": catches / (len(seeds) * steps / MINUTE), **measured, "runs": runs}


def median_of(repeats):
    keys = ("catches", "misses", "catches_per_min", "decisions", "median_ms", "p95_ms", "cpu_ms_per_sim_s",
            "peak_mib", "rss_before_mib", "load_ms")
    out = {k: float(np.median([r[k] for r in repeats])) for k in keys}
    out["minutes"] = [{k: float(np.median([m[k] for m in same])) for k in same[0]}
                      for same in zip(*(r["minutes"] for r in repeats))]
    return out


def summary(out, cells, meta):
    def table(header, lines):
        return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
                *("| " + " | ".join(line) + " |" for line in lines), ""]

    same = all(len({json.dumps(r["runs"]) for r in c["repeats"]}) == 1 for c in cells)
    text = [
        "# Endurance run, development seeds (not a test result)", "",
        f"{meta['created']}, commit `{meta['commit']}`{' with uncommitted changes' if meta['dirty'] else ''}. "
        f"{meta['cpu']}, {meta['logical_cpus']} logical CPUs, {meta['ram_gib']} GiB RAM, {meta['os']}, "
        f"Python {meta['python']}, numpy {meta['numpy']}, on mains power: {meta['plugged_in']}.", "",
        f"{meta['minutes']} simulated minutes per run, seeds {meta['seeds'][0]}-{meta['seeds'][-1]}, "
        f"{meta['repeats']} repeats, median across repeats shown. Catches and misses are totals over the seeds. "
        f"Catches identical across repeats: {'yes' if same else '**NO**'}.", "",
    ]
    for scenario in meta["scenarios"]:
        text += [f"## {scenario} {SCENARIOS[scenario]}", ""]
        text += table(
            ["controller", "catches", "misses", "catches/min", "median ms", "p95 ms", "CPU ms/sim s",
             "peak MiB", "load ms"],
            [[c["controller"], f"{m['catches']:g}", f"{m['misses']:g}", f"{m['catches_per_min']:.2f}",
              f"{m['median_ms']:.4f}", f"{m['p95_ms']:.4f}", f"{m['cpu_ms_per_sim_s']:.3f}",
              f"{m['peak_mib']:.1f}", f"{m['load_ms']:.1f}"]
             for c in cells if c["scenario"] == scenario for m in [c["median"]]],
        )
    minutes = [f"min {m + 1}" for m in range(meta["minutes"])]
    for title, form in (
        ("Median ms per decision, by simulated minute", lambda m: f"{m['median_ms']:.4f}"),
        ("p95 ms per decision, by simulated minute", lambda m: f"{m['p95_ms']:.4f}"),
        ("Memory MiB at the end of each simulated minute, largest over the seeds", lambda m: f"{m['rss_mib']:.1f}"),
    ):
        text += [f"## {title}", ""]
        text += table(["controller", "scenario", *minutes],
                      [[c["controller"], str(c["scenario"]), *map(form, c["median"]["minutes"])] for c in cells])
    text += [
        "## How to read it", "",
        "- Only the controller is measured: its process is fed a recording of what it saw. The simulator "
        "runs in another process and nothing is drawn.",
        "- Time is the wall clock of one act() call. CPU time covers act(), reset() and new_target().",
        "- Memory is resident set (working set) of the whole process, including Python, numpy and the imported "
        "arena module; rss_before_mib in raw.json is that floor.",
        "- Load time is importing the controller's module and building it, after Python and numpy are loaded.",
        "- The seeds of a run share one process, one after another. raw.json has every memory sample in order.",
        "- A prey can appear anywhere relative to the hunter, unlike episode mode, so catches per prey are "
        "not comparable with its capture rates.",
        "- Not measured: energy, power, the operating system's own work. One laptop; other programs were "
        "not controlled.",
    ]
    (out / "SUMMARY.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--minutes", type=int, default=5, help="simulated minutes per run")
    parser.add_argument("--seeds", type=int, default=10, help="number of runs")
    parser.add_argument("--seed-start", type=int, default=SEEDS[0])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--scenarios", type=int, nargs="+", default=list(SCENARIOS), choices=list(SCENARIOS))
    parser.add_argument("--add", action="append", default=[], metavar="NAME=module:factory[@period]")
    parser.add_argument("--only", nargs="+", help="controller names to run")
    parser.add_argument("--estimate", action="store_true", help="print the expected run time and stop")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--one", nargs=7, help=argparse.SUPPRESS)  # internal: one child process
    args = parser.parse_args(argv)
    if args.one:
        kind, spec, scenario, start, count, steps, path = args.one
        seeds = range(int(start), int(start) + int(count))
        if kind == "record":
            result = record_cell(spec, int(scenario), seeds, int(steps), Path(path))
        else:
            result = measure_cell(spec, Path(path), len(seeds), int(steps))
        print(json.dumps(result))
        return
    seeds = range(args.seed_start, args.seed_start + args.seeds)
    if min(args.minutes, args.seeds, args.repeats) < 1 or seeds[0] not in SEEDS or seeds[-1] not in SEEDS:
        parser.error(f"minutes, seeds and repeats must be positive, seeds within {SEEDS[0]}-{SEEDS[-1]}")
    controllers = BUILTIN | dict(item.split("=", 1) for item in args.add)
    if args.only:
        controllers = {name: controllers[name] for name in args.only}
    steps = args.minutes * MINUTE

    if args.estimate:
        total = 0.0
        for name, spec in controllers.items():
            start = time.perf_counter()
            run_cell(spec, 4, seeds[:1], steps)
            total += (time.perf_counter() - start) * len(seeds) * len(args.scenarios) * args.repeats
            print(f"  {name}: probed", flush=True)
        print(f"estimated total: at most about {total / 60:.0f} min")
        return

    out = args.out or ROOT / "results" / f"endurance-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True)  # never into an existing run
    battery = psutil.sensors_battery()
    meta = {
        "created": datetime.now().isoformat(timespec="seconds"), "commit": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain", "--", ".", ":(exclude)results")),
        "cpu": platform.processor(), "logical_cpus": psutil.cpu_count(),
        "ram_gib": round(psutil.virtual_memory().total / 2**30, 1), "os": platform.platform(),
        "python": platform.python_version(), "numpy": np.__version__,
        "plugged_in": None if battery is None else battery.power_plugged,
        "minutes": args.minutes, "seeds": list(seeds), "repeats": args.repeats,
        "scenarios": args.scenarios, "controllers": controllers,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    cells = {}
    # Repeats on the outside, so a slow spell on the machine does not land on one controller's repeats.
    for repeat in range(args.repeats):
        for name, spec in controllers.items():
            for scenario in args.scenarios:
                print(f"{datetime.now():%H:%M:%S} repeat {repeat + 1} {name} scenario {scenario}", flush=True)
                cell = cells.setdefault((name, scenario),
                                        {"controller": name, "scenario": scenario, "repeats": []})
                cell["repeats"].append(run_cell(spec, scenario, seeds, steps))
                cell["median"] = median_of(cell["repeats"])
                (out / "raw.json").write_text(json.dumps(list(cells.values())) + "\n", encoding="utf-8")
        summary(out, list(cells.values()), meta)  # kept if a later repeat fails
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
