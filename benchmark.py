"""Speed, CPU, memory, size and capture rate of each controller, on development seeds only.

python benchmark.py --estimate          probe and print the expected run time, nothing else
python benchmark.py                     every controller, one at a time, then the local LLM
python benchmark.py --add fly_extra=fly_extra:FlyExtraAgent --no-llm

A controller is any "module:factory" whose product has reset(seed) and act(observation) -> turn
(controllers.Agent). "@10" after it means one decision every 10 steps; the factory is then called
with period=10. It may define model_size() -> (parameter count, bytes), else its dict `p` is counted.

Writes results/bench-<timestamp>/: meta.json, runs.csv (per episode), raw_<controller>.json,
decisions_<controller>.npz (seconds per decision), llm_log.jsonl and SUMMARY.md.
"""

import argparse
import csv
import importlib
import json
import platform
import subprocess
import sys
import threading
import time
import urllib.request
from array import array
from datetime import datetime
from pathlib import Path

import numpy as np
import psutil

from arena import DT, SCENARIOS
from run import Held, agent_seed, run_episode

ROOT = Path(__file__).parent
MIB = 2**20
BUILTIN = {
    "dragonfly": "dragonfly:DragonflyAgent",
    "kalman": "baselines:KalmanAgent",
    "pn": "baselines:PNAgent",
    "chase": "baselines:ChaseAgent",
    "pursuit": "baselines:PursuitAgent",
}
# The same controllers at the LLM's rate, with the parameters tuned for it.
BUILTIN |= {f"{name}@2hz": f"{spec}@10" for name, spec in BUILTIN.items()}
LLM = "llm"
# README.md "LLM direction gate", from gate.py --practice. The 40 final states were never run.
GATE = {"model": "llama3.2:3b", "digest": "a80c4f17acd5", "practice_correct": 20, "of": 40, "pass_mark": 32,
        "note": "FAILED: 20/40 on the practice states (pass mark 32), turned left in 38; final states never run; "
        "recorded before this benchmark and not rerun on its Ollama version"}
FIELDS = ["controller", "scenario", "seed", "captured", "steps", "decisions", "wall_s"]


class Timed:
    """Times every act() of the wrapped controller."""

    def __init__(self, agent, cpu=False):
        self.agent, self.cpu = agent, cpu
        self.wall, self.cpu_s = array("d"), 0.0

    def reset(self, seed):
        self.agent.reset(seed)

    def act(self, observation):
        cpu = time.process_time() if self.cpu else 0.0
        start = time.perf_counter()
        turn = self.agent.act(observation)
        self.wall.append(time.perf_counter() - start)
        if self.cpu:
            self.cpu_s += time.process_time() - cpu
        return turn


def build(spec):
    """(controller, steps per decision) from "module:factory[@period]"."""
    spec, _, period = spec.partition("@")
    period = int(period or 1)
    module, _, factory = spec.partition(":")
    make = getattr(importlib.import_module(module), factory)
    return make(period=period) if period > 1 else make(), period


def model_size(agent):
    if hasattr(agent, "model_size"):
        return agent.model_size()
    params = getattr(agent, "p", None)
    if params is None:
        # Pure pursuit has none (SPEC.md); anything else that declares nothing is unknown.
        return (0, 0) if type(agent).__name__ == "PursuitAgent" else (None, None)
    params = {k: v for k, v in params.items() if k != "dt"}  # dt is set by the rate, not tuned
    return len(params), len(json.dumps(params).encode())


def peak_rss(process=None):
    info = (process or psutil.Process()).memory_info()
    if hasattr(info, "peak_wset"):  # Windows
        return info.peak_wset
    import resource  # ru_maxrss: KiB on Linux, bytes on macOS

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def episodes(agent, period, seeds, seen=None):
    """Run every scenario and seed; one row per episode. seen collects (seed, observations)."""
    timed = agent if isinstance(agent, Timed) else Timed(agent)
    held = Held(timed, period)
    for scenario in SCENARIOS:
        for seed in seeds:
            before = len(timed.wall)
            captured, steps, trajectory = run_episode(held, scenario, seed)
            if seen is not None:
                seen.append((agent_seed(scenario, seed), [state[3] for state in trajectory[:-1:period]]))
            yield {"scenario": scenario, "seed": seed, "captured": int(captured), "steps": steps,
                   "decisions": len(timed.wall) - before, "wall_s": round(sum(timed.wall[before:]), 6)}


def measure(spec, seeds):
    """One classical or plugged-in controller. Must run in a process of its own."""
    start_rss = psutil.Process().memory_info().rss  # interpreter, numpy, the arena
    agent, period = build(spec)
    timed = Timed(agent)
    rows = list(episodes(timed, period, seeds))
    peak = peak_rss()  # read before the replay below stores every observation

    # Windows counts CPU time in 15.6 ms ticks, too coarse per decision: replay the same
    # observations through the controller alone and time the whole block.
    seen = []
    replay = list(episodes(build(spec)[0], period, seeds, seen))
    fresh = build(spec)[0]
    decisions = 0
    cpu, wall = time.process_time(), time.perf_counter()
    for seed, observations in seen:
        fresh.reset(seed)
        for observation in observations:
            fresh.act(observation)
        decisions += len(observations)
    cpu, wall = time.process_time() - cpu, time.perf_counter() - wall

    assert [r["captured"] for r in replay] == [r["captured"] for r in rows], "controller is not deterministic"
    assert decisions == len(timed.wall)
    count, size = model_size(agent)
    return rows, timed.wall, {
        "period_steps": period, "cpu_s": cpu, "replay_wall_s": wall, "peak_rss": peak,
        "rss_before_controller": start_rss, "parameters": count, "parameter_bytes": size,
    }


def api(path, body=None):
    import llm

    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(llm.OllamaProvider.HOST + path, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def server_processes():
    """The Ollama server and its model runners, not the tray app."""
    found = {}
    for process in psutil.process_iter(["name"]):
        name = (process.info["name"] or "").lower()
        if name in ("ollama.exe", "ollama") or name.startswith(("llama-server", "ollama_llama", "ollama-runner")):
            for p in [process, *process.children(recursive=True)]:
                found[p.pid] = p
    return found


def snapshot(processes):
    out = {}
    for pid, p in processes.items():
        try:
            times = p.cpu_times()
            out[pid] = {"name": p.name(), "cpu_s": times.user + times.system,
                        "rss": p.memory_info().rss, "peak_rss": peak_rss(p)}
        except psutil.NoSuchProcess:
            pass
    return out


class Sampler(threading.Thread):
    """Peak of the server processes' summed RSS, polled."""

    def __init__(self, interval=0.2):
        super().__init__(daemon=True)
        self.interval, self.peak, self.stopped = interval, 0, threading.Event()

    def run(self):
        while not self.stopped.is_set():
            self.peak = max(self.peak, sum(p["rss"] for p in snapshot(server_processes()).values()))
            self.stopped.wait(self.interval)


class EveryPeriod:
    """LLMAgent counts steps itself; tell it about the ones Held does not pass on."""

    def __init__(self, agent, period):
        self.agent, self.period = agent, period

    def reset(self, seed):
        self.agent.reset(seed)

    def act(self, observation):
        turn = self.agent.act(observation)
        self.agent.skip(self.period - 1)
        return turn


def measure_llm(seeds, out):
    import llm

    start_rss = psutil.Process().memory_info().rss
    provider = llm.OllamaProvider()
    # Unload first, so the runner's memory peak belongs to this run.
    api("/api/generate", {"model": provider.model, "keep_alive": 0})
    time.sleep(3)
    sampler = Sampler()
    sampler.start()
    provider.warmup()
    loaded = next((m for m in api("/api/ps")["models"] if m["name"] == provider.model), {})

    agent = llm.LLMAgent(provider, out / "llm_log.jsonl", max_calls=len(seeds) * len(SCENARIOS) * 40,
                         use_cache=False)
    timed = Timed(EveryPeriod(agent, llm.PERIOD), cpu=True)
    before = snapshot(server_processes())
    rows = []
    for row in episodes(timed, llm.PERIOD, seeds):
        rows.append(row)
        print(f"llm {len(rows)}/{len(seeds) * len(SCENARIOS)} episodes, {agent.calls} calls", flush=True)
    after = snapshot(server_processes())
    sampler.stopped.set()
    sampler.join()

    show = api("/api/show", {"model": provider.model})
    tags = next(m for m in api("/api/tags")["models"] if m["name"] == provider.model)
    gate = GATE if provider.info["digest"].startswith(GATE["digest"]) else {"note": "not run for this model digest"}
    return rows, timed.wall, {
        "period_steps": llm.PERIOD, "cpu_s": timed.cpu_s, "peak_rss": peak_rss(),
        "rss_before_controller": start_rss,
        "parameters": show.get("model_info", {}).get("general.parameter_count"),
        "parameter_bytes": tags["size"],
        "llm": {**provider.info, "ollama_version": api("/api/version")["version"],
                "details": show.get("details"), "gate": gate,
                "loaded_bytes": loaded.get("size"), "loaded_vram_bytes": loaded.get("size_vram"),
                "calls": agent.calls, "invalid": agent.invalid, "timeouts": agent.timeouts},
        "server": {
            "processes_before": before, "processes_after": after,
            # A process that started or stopped mid-run makes the CPU difference incomplete.
            "same_processes": before.keys() == after.keys(),
            "cpu_s": sum(p["cpu_s"] - before.get(pid, {}).get("cpu_s", 0) for pid, p in after.items()),
            "peak_rss_sampled_sum": sampler.peak,
        },
    }


def child(name, spec, seeds, out):
    psutil.cpu_percent()
    time.sleep(1)
    load = psutil.cpu_percent()  # other work on the machine just before this controller
    rows, wall, result = measure_llm(seeds, out) if name == LLM else measure(spec, seeds)
    result |= {"controller": name, "spec": spec, "system_cpu_percent_before": load, "seeds": [0, len(seeds)]}
    np.savez_compressed(out / f"decisions_{name}.npz", wall_s=np.asarray(wall, dtype=np.float32))
    new = not (out / "runs.csv").exists()
    with (out / "runs.csv").open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, FIELDS)
        if new:
            writer.writeheader()
        writer.writerows({"controller": name, **row} for row in rows)
    (out / f"raw_{name}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


def summary(out, names, meta):
    rows = list(csv.DictReader((out / "runs.csv").open(encoding="utf-8")))
    shared = range(meta["llm_seeds"])

    def rate(name, scenario=None, seeds=None):
        hits = [int(r["captured"]) for r in rows if r["controller"] == name
                and (scenario is None or int(r["scenario"]) == scenario)
                and (seeds is None or int(r["seed"]) in seeds)]
        return f"{np.mean(hits):.1%} ({sum(hits)}/{len(hits)})" if hits else "-"

    def table(header, lines):
        return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
                *("| " + " | ".join(map(str, line)) + " |" for line in lines), ""]

    main, raw = [], {}
    for name in names:
        r = raw[name] = json.loads((out / f"raw_{name}.json").read_text(encoding="utf-8"))
        wall = 1000 * np.load(out / f"decisions_{name}.npz")["wall_s"]
        cpu = 1000 * r["cpu_s"] / len(wall)
        memory = f"{r['peak_rss'] / MIB:.0f}"
        label = name
        if name == LLM:
            server = r["server"]
            cpu_text = f"client {cpu:.2f} + server {1000 * server['cpu_s'] / len(wall):.0f}"
            memory = f"client {memory} + server {server['peak_rss_sampled_sum'] / MIB:.0f}"
            label = f"llm ({r['llm']['model']}), direction gate FAILED*"
        else:
            cpu_text = f"{cpu:.4f}"
        count = r["parameters"]
        main.append([
            label, f"{1 / (DT * r['period_steps']):g}", len(wall),
            f"{np.median(wall):.4g}", f"{np.percentile(wall, 95):.4g}", cpu_text, memory,
            "unknown" if count is None else f"{count:,}",
            "unknown" if r["parameter_bytes"] is None else f"{r['parameter_bytes']:,}",
            rate(name), rate(name, seeds=shared) if shared else "-",
        ])

    text = [
        "# Controller benchmark, development seeds (not a test result: these seeds were used for tuning)", "",
        f"{meta['created']}, commit `{meta['commit']}`{' with uncommitted changes' if meta['dirty'] else ''}. "
        f"{meta['cpu']}, {meta['logical_cpus']} logical CPUs, {meta['ram_gib']} GiB RAM, {meta['os']}, "
        f"Python {meta['python']}, numpy {meta['numpy']}, on mains power: {meta['plugged_in']}. "
        f"Parameters v2r2. Controllers ran one at a time, each in a fresh process.", "",
        f"Seeds 0-{meta['seeds'] - 1}, all 5 scenarios"
        + (f"; the LLM ran on seeds 0-{meta['llm_seeds'] - 1} only. Compare it in the last column." if shared else "."),
        "",
        *table(["controller", "decisions/s", "decisions", "median ms", "p95 ms", "CPU ms/decision",
                "peak memory MiB", "parameters", "size bytes", "capture, all its seeds",
                "capture, LLM's seeds"], main),
    ]
    if LLM in raw:
        info, server = raw[LLM]["llm"], raw[LLM]["server"]
        vram = info["loaded_vram_bytes"]
        text += [
            f"\\* **Direction gate: {info['gate']['note']}.** The model is not a qualified opponent; "
            "its capture rate says nothing good or bad about language models in general.", "",
            f"LLM: Ollama {info['ollama_version']}, digest `{info['digest'][:12]}`, "
            f"{info['details']['parameter_size']} {info['details']['quantization_level']}. "
            f"{info['calls']} calls, {info['invalid']} invalid, {info['timeouts']} timeouts. "
            f"Loaded model {(info['loaded_bytes'] or 0) / MIB:.0f} MiB, of which "
            f"{'unknown' if vram is None else f'{vram / MIB:.0f}'} MiB in GPU memory. "
            f"Sum of each server process's own peak: "
            f"{sum(p['peak_rss'] for p in server['processes_after'].values()) / MIB:.0f} MiB. "
            + ("" if server["same_processes"] else "**Server processes changed during the run: server CPU is "
               "incomplete.** "), "",
        ]
    text += ["## Capture rate per scenario", ""]
    text += table(["controller", *(f"{s} {label}" for s, label in SCENARIOS.items())],
                  [[name, *(rate(name, s) for s in SCENARIOS)] for name in names])
    text += [
        "## How to read it", "",
        "- Time is the wall clock of one act() call that makes a decision; held steps are not counted.",
        "- CPU time, classical controllers: the recorded observations replayed through the controller alone. "
        "LLM client: process CPU around each call, in 15.6 ms ticks, so rough. LLM server: CPU time of the "
        "Ollama server and runner processes over the episodes (all cores summed, model loading excluded).",
        "- Peak memory is peak resident set (working set) of a whole process, including the interpreter, numpy "
        "and the simulator, so differences between classical controllers are small next to that floor. "
        "rss_before_controller in raw_*.json gives the floor. The server figure is the largest sum seen when "
        "polling every 0.2 s, from loading the model to the last episode; shared pages may count twice.",
        "- Size is the tuned parameters as JSON for classical controllers (code not included) and the model "
        "files on disk for the LLM.",
        "",
        "## Not measured", "",
        "- **Energy and power:** not measured. No calibrated meter, and Windows gives no per-process energy "
        "figure here. CPU time is not a substitute for it.",
        "- **GPU time and utilisation:** not measured. Only the model bytes Ollama reports as held in GPU memory "
        "are shown; GPU memory is not in the RSS figures.",
        "- The Ollama tray app, and CPU spent by the operating system on the model's behalf outside these "
        "processes, are not counted.",
        "- One run on one laptop: no repeats, so no spread between runs. Clock speed and other programs were "
        "not controlled (system_cpu_percent_before in raw_*.json).",
    ]
    (out / "SUMMARY.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def estimate(controllers, seeds, llm_seeds):
    """Seconds, from one episode per controller and scenario and two model calls."""
    total = 0.0
    for name, spec in controllers.items():
        agent, period = build(spec)
        start = time.perf_counter()
        list(episodes(agent, period, range(1)))
        # measure() runs the episodes twice and then replays them: about 2.5 passes.
        total += (time.perf_counter() - start) * seeds * 2.5 + 2
        print(f"  {name}: probed", flush=True)
    print(f"classical controllers: about {total / 60:.1f} min")
    if llm_seeds:
        import llm

        provider = llm.OllamaProvider(timeout=120)
        provider.warmup()
        messages = [{"role": "system", "content": llm.SYSTEM_PROMPT},
                    {"role": "user", "content": "now t=0.00: me 50.0 50.0 heading 0.00 dots (60.0,65.0)\nturn?"}]
        provider.complete(messages)
        start = time.perf_counter()
        provider.complete([messages[0], {"role": "user", "content": messages[1]["content"].replace("65.0", "35.0")}])
        call = time.perf_counter() - start
        calls = llm_seeds * len(SCENARIOS) * 40
        print(f"LLM: at most {calls} calls at about {call:.1f} s each, at most {calls * call / 60:.0f} min "
              "(longer prompts after the first call can add to this)")
        total += calls * call
    print(f"estimated total: about {total / 60:.0f} min", flush=True)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=200, help="development seeds from 0, classical controllers")
    parser.add_argument("--llm-seeds", type=int, default=2, help="development seeds from 0, LLM")
    parser.add_argument("--add", action="append", default=[], metavar="NAME=module:factory[@period]")
    parser.add_argument("--only", nargs="+", help="controller names to run (llm is controlled by --no-llm)")
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--estimate", action="store_true", help="print the expected run time and stop")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--one", nargs=2, help=argparse.SUPPRESS)  # internal: run one controller here
    args = parser.parse_args(argv)
    if not (1 <= args.seeds <= 200 and 1 <= args.llm_seeds <= args.seeds):  # never test seeds (SPEC.md)
        parser.error("need 1 <= llm-seeds <= seeds <= 200")
    if args.one:
        name, spec = args.one
        return child(name, spec, range(args.llm_seeds if name == LLM else args.seeds), args.out)

    controllers = BUILTIN | dict(item.split("=", 1) for item in args.add)
    if args.only:
        controllers = {name: controllers[name] for name in args.only}
    llm_seeds = 0 if args.no_llm else args.llm_seeds
    estimate(controllers, args.seeds, llm_seeds)
    if args.estimate:
        return

    out = args.out or ROOT / "results" / f"bench-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True)  # never into an existing run
    battery = psutil.sensors_battery()
    meta = {
        "created": datetime.now().isoformat(timespec="seconds"), "commit": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain", "--", ".", ":(exclude)results")),
        "cpu": platform.processor(), "logical_cpus": psutil.cpu_count(),
        "ram_gib": round(psutil.virtual_memory().total / 2**30, 1), "os": platform.platform(),
        "python": platform.python_version(), "numpy": np.__version__,
        "plugged_in": None if battery is None else battery.power_plugged,
        "seeds": args.seeds, "llm_seeds": llm_seeds, "controllers": controllers,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    names = [*controllers, *([LLM] if llm_seeds else [])]
    for name in names:
        print(f"{datetime.now():%H:%M:%S} {name}", flush=True)
        subprocess.run([sys.executable, str(Path(__file__)), "--one", name, controllers.get(name, LLM),
                        "--seeds", str(args.seeds), "--llm-seeds", str(args.llm_seeds), "--out", str(out)],
                       cwd=ROOT, check=True)
        summary(out, names[: names.index(name) + 1], meta)  # kept if a later controller fails
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
