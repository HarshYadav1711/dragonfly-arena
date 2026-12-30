"""The evaluation command of SPEC.md.

python evaluate.py --seeds 5            development seeds, safe to repeat
python evaluate.py --test --no-llm      the one test-seed run; needs a committed tree
python evaluate.py --resume results/X   finish an interrupted run

Parameters are the final v2r2 files; --params v1 selects version 1.
Writes results/<timestamp>/ with config.json, episodes.csv, llm_log.jsonl, REPORT.md and DETAILS.md.
"""

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import time
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import baselines
import dragonfly
import gate
from arena import DT, SCENARIOS, V2, Arena
from baselines import ChaseAgent, KalmanAgent, PNAgent, PursuitAgent
from dragonfly import PARTS, DragonflyAgent
from llm import PERIOD, SYSTEM_PROMPT, LLMAgent, OllamaProvider
from run import Held, run_episode

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
RECORD = ROOT / "TEST_RUNS.txt"  # tracked, so deleting results/ does not allow a second test run
TEST_SEEDS = range(10000, 11000)  # SPEC.md
LLM_TEST_SEEDS = range(10000, 10200)  # SPEC.md
MAX_CALLS = 400 // PERIOD  # per episode

OCCLUSION_STEPS = 10  # 0.5 s
RECOVERY_STEPS = 100  # 5 s

CLASSES = {
    "dragonfly": DragonflyAgent,
    "kalman": KalmanAgent,
    "pursuit": PursuitAgent,
    "chase": ChaseAgent,
    "pn": PNAgent,
    **{f"no {part}": (lambda part=part, **kw: DragonflyAgent(**{part: False}, **kw)) for part in PARTS},
    "all off": lambda **kw: DragonflyAgent(**{part: False for part in PARTS}, **kw),
}
AGENTS = dict(CLASSES)  # 20 Hz: a decision every step
# The same controllers held to 2 Hz, the LLM's rate, with parameters tuned for it.
AGENTS_2HZ = {f"{name}@2hz": (lambda make=make: Held(make(period=PERIOD), PERIOD)) for name, make in CLASSES.items()}
ABLATIONS = [name for name in AGENTS if name.startswith("no ") or name == "all off"]

COLUMNS = {  # name: type when read back from the CSV
    "agent": str, "scenario": int, "seed": int, "captured": int, "time_s": float, "steps": int,
    "wrong_target": int, "occlusions": int, "recovered": int, "actions": int, "compute_s": float,
    "llm_calls": int, "llm_s": float, "prompt_tokens": int, "reply_tokens": int,
    "invalid": int, "timeouts": int,
}

DEFINITIONS = {
    "capture rate": "captured episodes / episodes",
    "median capture time": "seconds, over captured episodes only",
    "wrong-target locks": "times per episode the hunter entered a decoy's capture radius (scenario 5; "
                          "false dots are redrawn every step, so there is nothing to lock on to in 4)",
    "recovery after occlusion": f"occlusion = prey hidden for at least {OCCLUSION_STEPS * DT} s; recovered = "
                                f"captured within {RECOVERY_STEPS * DT:.0f} s of the prey reappearing (scenario 3)",
    "compute time per action": "wall-clock of act(), averaged over all steps; LLM holds its turn between calls",
}


def use_params(version):
    baselines.use(version)
    dragonfly.use(version)


def parameter_files():
    """The files the controllers load, relative to the project."""
    paths = (baselines.CONFIG, dragonfly.CONFIG, baselines.CONFIG_2HZ, dragonfly.CONFIG_2HZ)
    return [path.relative_to(ROOT).as_posix() for path in paths if path.exists()]


def make_agent(name):
    return (AGENTS | AGENTS_2HZ)[name]()


def two_hz():
    """The 2 Hz controllers, once both of their parameter files exist."""
    return AGENTS_2HZ if baselines.CONFIG_2HZ.exists() and dragonfly.CONFIG_2HZ.exists() else {}


def wrong_targets(trajectory):
    """Entries into a decoy's capture radius."""
    count, inside = 0, None
    for hunter, _, positions, _ in trajectory:
        now = np.hypot(*(np.array(positions[1:]).reshape(-1, 2) - hunter).T) <= 2.0
        if inside is not None:
            count += int((now & ~inside).sum())
        inside = now
    return count


def recoveries(hidden, captured):
    """(occlusions, recovered) from one flag per state; the last state is the capture if captured."""
    total = recovered = run = 0
    for i, flag in enumerate([*hidden, False]):
        if flag:
            run += 1
            continue
        if run >= OCCLUSION_STEPS:
            total += 1
            # i == len(hidden) means it never reappeared.
            recovered += bool(captured and i < len(hidden) and len(hidden) - 1 - i <= RECOVERY_STEPS)
        run = 0
    return total, recovered


class _Timed:
    def __init__(self, agent):
        self.agent, self.actions, self.seconds = agent, 0, 0.0

    def reset(self, seed):
        self.agent.reset(seed)

    def act(self, observation):
        start = time.perf_counter()
        turn = self.agent.act(observation)
        self.seconds += time.perf_counter() - start
        self.actions += 1
        return turn


def episode(name, agent, scenario, seed):
    llm = isinstance(agent, LLMAgent)
    if llm:
        first_record = len(agent.records)
        before = (agent.calls, agent.invalid, agent.timeouts)
    timed = _Timed(agent)
    captured, steps, trajectory = run_episode(timed, scenario, seed)

    occlusions = recovered = 0
    if scenario == 3:
        world, hidden = Arena(scenario, seed), []
        for hunter, _, positions, _ in trajectory:
            world.hunter = np.array(hunter)
            hidden.append(world._occluded(np.array(positions[0])))
        occlusions, recovered = recoveries(hidden, captured)

    row = dict.fromkeys(COLUMNS, 0) | {
        "agent": name, "scenario": scenario, "seed": seed, "captured": int(captured),
        "time_s": round(steps * DT, 2) if captured else None, "steps": steps,
        "wrong_target": wrong_targets(trajectory), "occlusions": occlusions, "recovered": recovered,
        "actions": timed.actions, "compute_s": round(timed.seconds, 6),
    }
    if llm:
        records = agent.records[first_record:]
        row |= {
            "llm_calls": agent.calls - before[0], "invalid": agent.invalid - before[1],
            "timeouts": agent.timeouts - before[2],
            "llm_s": round(sum(r["latency_s"] for r in records), 3),
            "prompt_tokens": sum(r["tokens"][0] for r in records),
            "reply_tokens": sum(r["tokens"][1] for r in records),
        }
    return row


def save(path, rows):
    """Append rows, writing the header first if the file is new."""
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, COLUMNS)
        if new:
            writer.writeheader()
        writer.writerows(rows)


def load(path):
    """Complete rows only: a line cut off by an interrupted run is dropped."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    lines = text[: text.rfind("\n") + 1].splitlines()
    return [{k: None if row[k] == "" else kind(row[k]) for k, kind in COLUMNS.items()}
            for row in csv.DictReader(lines)]


def index(rows):
    return {(r["agent"], r["scenario"], r["seed"]): r for r in rows}


def interval(values):
    """Mean and 95% percentile bootstrap over seeds: 10,000 resamples, seed 0 (SPEC.md)."""
    d = np.asarray(values, float)
    rng = np.random.default_rng(0)
    means = d[rng.integers(len(d), size=(10_000, len(d)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(d.mean()), float(low), float(high)


def verdict(low, high):
    if low > 0:
        return "PASS (better)"
    return "FAIL (worse)" if high < 0 else "FAIL (not shown better)"


def _value(row, metric):
    if metric == "recovery":
        return row["recovered"] / row["occlusions"] if row["occlusions"] else None
    if metric == "compute_ms":
        return 1000 * row["compute_s"] / row["actions"]
    return row[metric]


def paired(rows, a, b, scenario, seeds, metric):
    """(mean, low, high, n) of a - b over the seeds where both have a value, or None."""
    d = []
    for seed in seeds:
        x, y = _value(rows[a, scenario, seed], metric), _value(rows[b, scenario, seed], metric)
        if x is not None and y is not None:
            d.append(x - y)
    return (*interval(d), len(d)) if d else None


# metric: (label, +1 if higher is better, format of a difference, scale)
METRICS = {
    "captured": ("capture rate (points)", 1, "{:+.1f}", 100),
    "time_s": ("capture time (s, both captured)", -1, "{:+.2f}", 1),
    "wrong_target": ("wrong-target locks", -1, "{:+.2f}", 1),
    "recovery": ("recovery (points)", 1, "{:+.1f}", 100),
    "compute_ms": ("compute per action (ms)", -1, "{:+.3f}", 1),
}
ONLY_IN = {"wrong_target": 5, "recovery": 3}


def _show(result, metric):
    if result is None:
        return "-"
    _, _, form, scale = METRICS[metric]
    mean, low, high = (form.format(v * scale) for v in result[:3])
    return f"{mean} [{low}, {high}]"


def _table(header, lines):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *("| " + " | ".join(map(str, line)) + " |" for line in lines), ""]


def _summary(rows, names, scenario, seeds):
    lines = []
    for name in names:
        eps = [rows[name, scenario, s] for s in seeds]
        times = [r["time_s"] for r in eps if r["captured"]]
        total = {k: sum(r[k] for r in eps) for k in COLUMNS if k not in ("agent", "time_s")}
        calls = total["llm_calls"]
        lines.append([
            name,
            f"{total['captured'] / len(eps):.1%}",
            f"{np.median(times):.2f}" if times else "-",
            f"{total['wrong_target'] / len(eps):.2f}" if scenario == 5 else "-",
            f"{total['recovered']}/{total['occlusions']}" if scenario == 3 else "-",
            f"{1000 * total['compute_s'] / total['actions']:.3f}",
            calls,
            f"{total['prompt_tokens']} + {total['reply_tokens']}",
            f"{total['invalid']} ({total['invalid'] / calls:.0%})" if calls else 0,
            total["timeouts"],
            f"{total['llm_s'] / calls:.2f}" if calls else "-",
        ])
    return _table(["agent", "capture rate", "median time (s)", "wrong-target", "recovered", "ms/action",
                   "LLM calls", "tokens (in + out)", "invalid", "timeouts", "s/LLM call"], lines)


def _losses(rows, groups):
    """One line per loss that matters; compute time and ties are summed up per opponent."""
    lines, slower, unshown = [], {}, {}
    for group, seeds, names in groups:
        others = [n for n in names if n != "dragonfly" and n not in ABLATIONS]
        if group == "LLM subset":
            others = ["llm"]
        for other in others:
            for scenario, label in SCENARIOS.items():
                for metric, (text, better, _, _) in METRICS.items():
                    if ONLY_IN.get(metric, scenario) != scenario:
                        continue
                    result = paired(rows, "dragonfly", other, scenario, seeds, metric)
                    if result is None:
                        continue
                    mean, low, high, _ = result
                    if high < 0 if better > 0 else low > 0:
                        if metric == "compute_ms":
                            slower.setdefault(f"{other} ({group})", []).append(str(scenario))
                        else:
                            lines.append(f"- {scenario} {label}, vs {other} ({group}): {text} {_show(result, metric)}")
                    elif metric == "captured" and low <= 0 <= high:
                        unshown.setdefault(f"{other} ({group})", []).append(str(scenario))
    lines += [f"- Capture rate not shown better than {who} in scenarios {', '.join(s)}." for who, s in unshown.items()]
    lines += [f"- Slower per action than {who} in scenarios {', '.join(s)}." for who, s in slower.items()]
    return lines or ["- No loss found."]


def _two_hz(rows, names, seeds, llm_seeds):
    header = [f"{s} {label}" for s, label in SCENARIOS.items()]
    subset = f"llm ({llm_seeds[0]}-{llm_seeds[-1]})" if llm_seeds else None
    entries = [(n, n, seeds) for n in names] + ([(subset, "llm", llm_seeds)] if subset else [])
    out = ["## 2 Hz: every controller observes and acts every 10 steps", "",
           "Capture rate. Secondary to the verdict above, which is at 20 Hz.", ""]
    out += _table(["agent", *header], [
        [label, *(f"{np.mean([rows[name, s, seed]['captured'] for seed in group]):.1%}" for s in SCENARIOS)]
        for label, name, group in entries
    ])
    out += ["Capture-rate points, dragonfly@2hz minus the row, paired 95% interval. Below zero: a loss.", ""]
    out += _table(["agent", *header], [
        [label, *(_show(paired(rows, "dragonfly@2hz", name, s, group, "captured"), "captured") for s in SCENARIOS)]
        for label, name, group in entries if name != "dragonfly@2hz"
    ])
    return out


def report(rows, seeds, llm_seeds, config):
    """Return (REPORT.md, DETAILS.md)."""
    rows = index(rows)
    names = list(AGENTS)
    slow = [n for n in AGENTS_2HZ if (n, 1, seeds[0]) in rows]
    test = config["seeds"] == "test"
    groups = [("all seeds", seeds, names)]
    if llm_seeds:
        groups.append(("LLM subset", llm_seeds, ["llm", *names]))

    title = "TEST-SEED" if test else "DEVELOPMENT-SEED (not a result: these seeds were used for tuning)"
    head = [
        "SPEC v2 world, scenario levels " + ", ".join(f"{s}:{k}" for s, k in config["levels"].items()) + ".",
        "",
        f"Commit `{config['commit']}`{' with uncommitted changes' if config['dirty'] else ''}. "
        f"Seeds {seeds[0]}-{seeds[-1]}"
        + (f"; LLM and its comparisons on {llm_seeds[0]}-{llm_seeds[-1]}." if llm_seeds else "; LLM not run."),
        "",
    ]

    out = [f"# {title} evaluation", "", *head,
           "## Verdict: dragonfly-inspired controller vs Kalman baseline (SPEC.md)", ""]
    lines = []
    for scenario, label in SCENARIOS.items():
        result = paired(rows, "dragonfly", "kalman", scenario, seeds, "captured")
        lines.append([f"{scenario} {label}", _show(result, "captured"), verdict(*result[1:3])])
    out += _table(["scenario", "capture-rate difference, points [95% CI]", "verdict"], lines)

    out += ["## Where we lose", "",
            "Dragonfly-inspired controller against the others; 95% interval entirely on the bad side.", "",
            *_losses(rows, groups), ""]

    for group, group_seeds, group_names in groups:
        out += [f"## Capture rate, {group} ({group_seeds[0]}-{group_seeds[-1]})", ""]
        out += _table(["agent", *(f"{s} {label}" for s, label in SCENARIOS.items())], [
            [name, *(f"{np.mean([rows[name, s, seed]['captured'] for seed in group_seeds]):.1%}" for s in SCENARIOS)]
            for name in group_names
        ])

    out += ["## Ablations", "",
            "Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.", ""]
    out += _table(["variant", *(f"{s} {label}" for s, label in SCENARIOS.items())], [
        [name, *(_show(paired(rows, "dragonfly", name, s, seeds, "captured"), "captured") for s in SCENARIOS)]
        for name in ABLATIONS
    ])

    if slow:
        out += _two_hz(rows, slow, seeds, llm_seeds)

    if llm_seeds:
        eps = [rows["llm", s, seed] for s in SCENARIOS for seed in llm_seeds]
        calls, invalid, timeouts, prompt, reply, seconds = (
            sum(r[k] for r in eps)
            for k in ("llm_calls", "invalid", "timeouts", "prompt_tokens", "reply_tokens", "llm_s"))
        out += ["## LLM", "",
                f"{config['llm']['model']}: {calls} calls, {prompt} prompt and {reply} reply tokens, "
                f"{invalid} invalid replies, {timeouts} timeouts, {seconds / calls:.2f} s per call. "
                "Its prompt and settings were not tuned, unlike the parameters of the other controllers "
                "(Pure pursuit has none).", ""]

    out += ["## Notes", "",
            "- All metrics per scenario, with paired intervals, are in DETAILS.md.",
            *(f"- {name}: {text}." for name, text in DEFINITIONS.items()),
            "- Intervals: percentile bootstrap over seeds, 10,000 resamples, seed 0. They are not corrected "
            "for multiple comparisons.",
            "- Ablations reuse the full controller's tuned parameters without retuning.",
            "- The simulation pauses while the LLM answers, so latency does not count against it.",
            "- The wrong-target and recovery definitions are this evaluation's own; SPEC.md names the "
            "metrics without defining them.",
            "- Occlusions depend on where each hunter went, so agents do not face the same number of them.",
            f"- Compute time was measured with {config['workers']} worker processes on {config['machine']}.", ""]

    details = [f"# {title} details", "", *head]
    if slow:
        groups.append(("2 Hz", seeds, slow))
    for group, group_seeds, group_names in groups:
        details += [f"## Metrics, {group} ({group_seeds[0]}-{group_seeds[-1]})", ""]
        for scenario, label in SCENARIOS.items():
            details += [f"### {scenario} {label}", "", *_summary(rows, group_names, scenario, group_seeds)]
            metrics = [m for m in METRICS if ONLY_IN.get(m, scenario) == scenario]
            base = "dragonfly@2hz" if group == "2 Hz" else "dragonfly"
            details += [f"Paired difference, {base} minus the agent in the row, with 95% interval:", ""]
            details += _table(["agent", *(METRICS[m][0] for m in metrics)], [
                [other, *(_show(paired(rows, base, other, scenario, group_seeds, m), m) for m in metrics)]
                for other in group_names if other != base
            ])
    return "\n".join(out), "\n".join(details)


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.rstrip()


def dirty_files():
    return _git("status", "--porcelain", "--", ".", ":(exclude)results")


def record_test_run(record, out, config):
    with record.open("a", encoding="utf-8") as file:
        file.write(f"{config['created']} {out.name} commit {config['commit']}\n")


def check_test_run(results, dirty, record=RECORD):
    if not record.exists():
        sys.exit(f"{record.name} is missing. Restore it from git: it records whether a test run happened.")
    runs = [line for line in record.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
    if runs:
        sys.exit(f"A test run already exists ({record.name}): {runs[0]}")
    if dirty:
        sys.exit(f"Commit first: a test run needs no uncommitted changes.\n{dirty}")
    for config in results.glob("*/config.json"):
        if json.loads(config.read_text())["seeds"] == "test":
            sys.exit(f"A test run already exists: {config.parent}. Finish it with --resume.")


def make_config(seeds, llm_seeds, workers, provider):
    files = sorted([*ROOT.glob("*.py"), *ROOT.glob("*.json"), *ROOT.glob("dragonfly/*")])
    return {
        "seeds": "test" if seeds[0] >= TEST_SEEDS[0] else "dev",
        "seed_range": [seeds.start, seeds.stop],
        "llm_seed_range": [llm_seeds.start, llm_seeds.stop],
        "commit": _git("rev-parse", "HEAD"),
        "dirty": bool(dirty_files()),
        "created": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "machine": platform.processor(),
        "workers": workers,
        "params_version": baselines.VERSION,
        "parameter_files": parameter_files(),
        "parameters": {
            "kalman, pn, chase": json.loads(baselines.CONFIG.read_text())["params"],
            "dragonfly": json.loads(dragonfly.CONFIG.read_text())["params"],
        } | ({
            "kalman, pn, chase at 2 Hz": json.loads(baselines.CONFIG_2HZ.read_text())["params"],
            "dragonfly at 2 Hz": json.loads(dragonfly.CONFIG_2HZ.read_text())["params"],
        } if two_hz() else {}),
        "levels": {str(s): k for s, k in V2.items()},
        "llm": provider and {**provider.info, "system_prompt": SYSTEM_PROMPT, "period_steps": PERIOD},
        "definitions": DEFINITIONS,
        "sha256": {f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in files if f.is_file()},
    }


_worker_agents = {}


def _job(job):
    name, scenario, seed = job
    if name not in _worker_agents:
        _worker_agents[name] = make_agent(name)
    return episode(name, _worker_agents[name], scenario, seed)


def run(out, seeds, llm_seeds, workers, params="v2r2"):
    """Run every missing episode into out/, then write the report. Returns out."""
    use_params(params)
    print(f"parameters {params}: {', '.join(parameter_files())}", flush=True)
    provider = OllamaProvider() if llm_seeds else None
    if llm_seeds and not gate.passed(provider.info):
        sys.exit("The LLM has not passed the direction gate with this model and prompt: run gate.py --final.")
    config = make_config(seeds, llm_seeds, workers, provider)
    out.mkdir(parents=True, exist_ok=True)
    path, config_path = out / "episodes.csv", out / "config.json"
    if config_path.exists():
        old = json.loads(config_path.read_text())
        for key in ("seed_range", "llm_seed_range", "sha256", "llm"):
            if old[key] != config[key]:
                sys.exit(f"cannot resume: {key} differs from the interrupted run")
        config = old
    else:
        config_path.write_text(json.dumps(config, indent=1) + "\n")
        if config["seeds"] == "test":  # before any episode, so an interrupted run counts too
            record_test_run(RECORD, out, config)

    rows = load(path)
    if path.exists():  # rewrite without a cut-off line
        path.unlink()
        save(path, rows)
    done = index(rows)

    jobs = [(a, s, seed) for a in [*AGENTS, *two_hz()] for s in SCENARIOS for seed in seeds if (a, s, seed) not in done]
    print(f"{len(jobs)} episodes without the LLM", flush=True)
    if jobs:
        with Pool(workers, initializer=use_params, initargs=(params,)) as pool:
            for row in pool.imap(_job, jobs, chunksize=10):
                save(path, [row])

    jobs = [(s, seed) for s in SCENARIOS for seed in llm_seeds if ("llm", s, seed) not in done]
    if jobs:
        print(f"{len(jobs)} LLM episodes, at most {len(jobs) * MAX_CALLS} calls", flush=True)
        provider.warmup()
        agent = LLMAgent(provider, out / "llm_log.jsonl", max_calls=len(jobs) * MAX_CALLS, use_cache=False)
        start = time.perf_counter()
        for n, (scenario, seed) in enumerate(jobs, 1):
            save(path, [episode("llm", agent, scenario, seed)])
            if n % 10 == 0 or n == len(jobs):
                elapsed = time.perf_counter() - start
                print(f"LLM {n}/{len(jobs)} episodes, {agent.calls} calls, {elapsed / 60:.0f} min, "
                      f"about {elapsed / n * (len(jobs) - n) / 60:.0f} min left", flush=True)

    for name, text in zip(("REPORT.md", "DETAILS.md"), report(load(path), seeds, llm_seeds, config)):
        (out / name).write_text(text, encoding="utf-8")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true", help="the SPEC.md test seeds; run once")
    mode.add_argument("--resume", type=Path, help="finish an interrupted run")
    parser.add_argument("--seeds", type=int, default=200, help="development seeds to use, from 0")
    parser.add_argument("--llm-seeds", type=int, default=0, help="development seeds for the LLM, from 0")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--params", default="v2r2", choices=["v2r2", "v1"], help="parameter files to load")
    parser.add_argument("--no-llm", action="store_true", help="leave the LLM out, also of a test run")
    args = parser.parse_args()
    if not (1 <= args.seeds <= 200 and 0 <= args.llm_seeds <= args.seeds):
        parser.error("need 1 <= seeds <= 200 and 0 <= llm-seeds <= seeds")

    seeds, llm_seeds = range(args.seeds), range(args.llm_seeds)
    out = RESULTS / datetime.now().strftime("%Y%m%d-%H%M%S")
    if args.test:
        check_test_run(RESULTS, dirty_files())
        seeds, llm_seeds = TEST_SEEDS, range(0) if args.no_llm else LLM_TEST_SEEDS
    elif args.resume:
        out = args.resume
        config = json.loads((out / "config.json").read_text())
        seeds, llm_seeds = range(*config["seed_range"]), range(*config["llm_seed_range"])
        args.params = config.get("params_version", "v1")
    print(f"writing {out}", flush=True)
    run(out, seeds, llm_seeds, args.workers, args.params)
    print((out / "REPORT.md").read_text(encoding="utf-8").split("## Notes")[0])


if __name__ == "__main__":
    main()
