"""What splitting the Kalman hunter into four ROS 2 nodes costs. Needs a sourced ROS 2 (ROS2_SETUP.md).

python ros2_overhead.py correctness
python ros2_overhead.py resources --cpu "<name>" --power "<state>"

correctness: the simulator waits for every action; the nodes must act exactly like the in-process
Kalman controller. resources: one decision every 50 ms of wall time, for the nodes, the in-process
Kalman and the in-process dragonfly-inspired controller, each in fresh processes per run.

This process is the simulator and the meter. It is not measured. Development seeds 20000-29999 only.
"""

import argparse
import json
import os
import platform
import signal
import struct
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import psutil

import benchmark
import endurance
from arena import DT, SCENARIOS

ROOT = Path(__file__).parent
MIB = 2**20
NODES = ("bridge", "tracker", "prediction", "steering")
CONTROLLERS = {"kalman-ros": None, "kalman": "baselines:KalmanAgent", "dragonfly": "dragonfly:DragonflyAgent"}
# ROS2_SETUP.md: the defaults do not deliver messages on this machine.
ENV = {"ROS_AUTOMATIC_DISCOVERY_RANGE": "SYSTEM_DEFAULT", "FASTDDS_BUILTIN_TRANSPORTS": "SHM"}
SAMPLE_EVERY = 100  # decisions between memory samples


class Remote:
    """The controller living in other processes, used like a local one. None: the four ROS nodes."""

    def __init__(self, spec, pace=False):
        self.names = NODES if spec is None else ("host",)
        self.pace, self.new, self.latency, self.overruns = pace, False, [], 0
        self.memory, self.cpu, self.turns = [], None, []
        self.folder = tempfile.TemporaryDirectory()
        self.logs = [Path(self.folder.name) / f"{name}.log" for name in self.names]
        env = {**os.environ, **ENV}
        self.spawned, self.processes = [], []
        for name, log in zip(self.names, self.logs):
            args = [name] if spec is None else ["host", spec]
            pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE} if name in ("bridge", "host") else {}
            self.spawned.append(time.monotonic())
            with log.open("wb") as file:
                self.processes.append(subprocess.Popen([sys.executable, str(ROOT / "ros2_nodes.py"), *args],
                                                       cwd=ROOT, env=env, stderr=file, **pipes))
        deadline = time.monotonic() + 60
        while not all(self._lines(i, "@ready") for i in range(len(self.names))):
            for i, process in enumerate(self.processes):
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"{self.names[i]} did not start:\n{self.logs[i].read_text()}")
            time.sleep(0.005)
        ready = [self._lines(i, "@ready")[0].split() for i in range(len(self.names))]
        self.startup = {name: {"created_ms": 1000 * (float(c) - t), "connected_ms": 1000 * (float(r) - t)}
                        for name, t, (c, r) in zip(self.names, self.spawned, ready)}
        self.watched = [psutil.Process(p.pid) for p in self.processes]

    def _lines(self, i, mark):
        text = self.logs[i].read_text()
        return [line[len(mark):] for line in text[: text.rfind("\n") + 1].splitlines() if line.startswith(mark)]

    def reset(self, seed):
        self.new = True  # goes to the controller with the next observation

    def act(self, obs):
        n = len(self.latency)
        if self.pace:
            if n < 2:  # the clock starts after the first decision, which is part of startup
                self.due = time.monotonic()
            self.due += DT
            wait = self.due - time.monotonic()
            if wait < 0:
                self.overruns += 1
                self.due -= wait
            else:
                time.sleep(wait)
        values = [float(self.new), obs.x, obs.y, obs.heading, *(c for dot in obs.dots for c in dot)]
        frame = struct.pack(f"<I{len(values)}d", len(values), *values)
        self.new = False
        pipe = self.processes[0]
        start = time.perf_counter()
        pipe.stdin.write(frame)
        pipe.stdin.flush()
        reply = pipe.stdout.read(12)
        self.latency.append(time.perf_counter() - start)
        if len(reply) != 12:
            raise RuntimeError("no action:\n" + "".join(log.read_text() for log in self.logs))
        if n == 0:
            self.startup["first_action_ms"] = 1000 * (time.monotonic() - self.spawned[0])
            self.cpu, self.window = self._cpu_times(), time.monotonic()
        elif self.pace and n % SAMPLE_EVERY == 0:
            self._sample()
        turn = struct.unpack("<Id", reply)[1]
        self.turns.append(turn)
        return turn

    def _cpu_times(self):
        return [t.user + t.system for t in (p.cpu_times() for p in self.watched)]

    def _sample(self):
        infos = [p.memory_full_info() for p in self.watched]
        self.memory.append([[i.rss / MIB, i.uss / MIB, i.pss / MIB] for i in infos])

    def close(self):
        """Stop the processes. Returns what was measured."""
        cpu = [b - a for a, b in zip(self.cpu, self._cpu_times())]
        window = time.monotonic() - self.window
        self._sample()
        self.processes[0].stdin.close()  # the bridge or host leaves on end of input
        for process in self.processes[1:]:
            process.send_signal(signal.SIGINT)
        for process in self.processes:
            process.wait(timeout=20)
        compute = [json.loads(self._lines(i, "@compute")[0]) for i in range(len(self.names))]
        self.folder.cleanup()
        latency = np.array(self.latency)
        for name, times in zip(self.names, compute):
            assert len(times) == (0 if name == "bridge" else len(latency)), f"{name} missed messages"
        memory = np.array(self.memory).max(axis=0)  # [process][rss, uss, pss]
        return {
            "decisions": len(latency), "window_s": window, "overruns": self.overruns,
            "startup": self.startup,
            "latency_ms": (1000 * latency[1:]).tolist(),  # without the first decision
            "compute_ms": {name: (1000 * np.array(t[1:])).tolist() for name, t in zip(self.names, compute) if t},
            "cpu_s": dict(zip(self.names, cpu)),
            "memory_mib": {name: dict(zip(("rss", "uss", "pss"), row)) for name, row in zip(self.names, memory.tolist())},
        }

    def kill(self):
        for process in self.processes:
            if process.poll() is None:
                process.kill()


def run(spec, scenario, seed, steps, pace=False):
    """One run of the simulator against a Remote: (turns, catches and preys, measurements)."""
    agent = Remote(spec, pace)
    try:
        result = endurance.simulate(agent, 1, scenario, seed, steps)
        return agent.turns, result, agent.close()
    finally:
        agent.kill()


def compare(scenario, seed, steps):
    """((turns, result) in process, (turns, result) through the nodes), lockstep."""
    turns = []
    result = endurance.simulate(benchmark.build(CONTROLLERS["kalman"])[0], 1, scenario, seed, steps,
                                lambda item: item[0] == "act" and turns.append(item[2]))
    ros_turns, ros_result, _ = run(None, scenario, seed, steps)
    return (turns, result), (ros_turns, ros_result)


def machine(args):
    return {
        "created": datetime.now().isoformat(timespec="seconds"), "commit": benchmark.git("rev-parse", "HEAD"),
        "uncommitted_files": benchmark.git("status", "--porcelain", "--", ".", ":(exclude)results").split("\n"),
        "cpu": args.cpu, "power": args.power, "os": platform.platform(),
        "python": sys.version.split()[0], "numpy": np.__version__, "logical_cpus": psutil.cpu_count(),
        "ram_gib": round(psutil.virtual_memory().total / 2**30, 1),
        "ros_distro": os.environ.get("ROS_DISTRO"), "env": ENV,
        "minutes": args.minutes, "seeds": args.seed_list, "scenarios": list(SCENARIOS),
    }


def correctness(args, out, meta):
    steps, rows = args.minutes * endurance.MINUTE, []
    for scenario in SCENARIOS:
        for seed in args.seed_list:
            (turns, result), (ros_turns, ros_result) = compare(scenario, seed, steps)
            different = sum(a != b for a, b in zip(turns, ros_turns)) + abs(len(turns) - len(ros_turns))
            rows.append({"scenario": scenario, "seed": seed, "decisions": len(turns), "different": different,
                         "catches": result["catches"], "ros_catches": ros_result["catches"],
                         "misses": result["misses"], "ros_misses": ros_result["misses"],
                         "same": different == 0 and result == ros_result})
            print(rows[-1], flush=True)
    (out / "correctness.json").write_text(json.dumps({"meta": meta, "runs": rows}, indent=1) + "\n")
    total = {k: sum(r[k] for r in rows) for k in ("decisions", "different", "catches", "ros_catches",
                                                  "misses", "ros_misses")}
    print(f"{sum(r['same'] for r in rows)}/{len(rows)} runs identical; {total}")
    if not all(r["same"] for r in rows):
        raise SystemExit("the ROS version differs from the in-process controller")


def resources(args, out, meta):
    steps = args.minutes * endurance.MINUTE
    cells = []
    # Repeats on the outside, so a slow spell on the machine does not land on one controller.
    for repeat in range(args.repeats):
        for scenario in SCENARIOS:
            for seed in args.seed_list:
                for name, spec in CONTROLLERS.items():
                    print(f"{datetime.now():%H:%M:%S} repeat {repeat + 1} scenario {scenario} seed {seed} {name}",
                          flush=True)
                    _, result, measured = run(spec, scenario, seed, steps, pace=True)
                    cells.append({"controller": name, "repeat": repeat, "scenario": scenario, "seed": seed,
                                  "catches": result["catches"], "misses": result["misses"], **measured})
                    (out / "raw.json").write_text(json.dumps({"meta": meta, "cells": cells}) + "\n")
        summary(out, cells, meta)
    print(f"wrote {out}")


def summary(out, cells, meta):
    def table(header, lines):
        return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
                *("| " + " | ".join(map(str, line)) + " |" for line in lines), ""]

    repeats = sorted({c["repeat"] for c in cells})
    names = list(CONTROLLERS)

    def of(name, repeat=None):
        return [c for c in cells if c["controller"] == name and repeat in (None, c["repeat"])]

    def spread(values, form="{:.3f}"):
        """Median over repeats, then lowest and highest repeat."""
        return f"{form.format(np.median(values))} ({form.format(min(values))}-{form.format(max(values))})"

    def timing(name, pick):
        """Median and p95 over all decisions of a repeat, then over the repeats."""
        pooled = [np.concatenate([pick(c) for c in of(name, r)]) for r in repeats]
        return [spread([np.median(v) for v in pooled], "{:.4f}"),
                spread([np.percentile(v, 95) for v in pooled], "{:.4f}")]

    def end_to_end(c):
        return np.array(c["latency_ms"])

    def computing(c):
        return np.sum([c["compute_ms"][k] for k in c["compute_ms"]], axis=0)

    latency = [[name, *timing(name, end_to_end), *timing(name, computing),
                *timing(name, lambda c: end_to_end(c) - computing(c))] for name in names]
    stages = [[name, part, *timing(name, lambda c: np.array(c["compute_ms"][part]))]
              for name in names for part in of(name)[0]["compute_ms"]]

    usage, startup = [], []
    for name in names:
        parts = list(of(name)[0]["cpu_s"])
        for part in [*parts, *(["total"] if len(parts) > 1 else [])]:
            chosen = parts if part == "total" else [part]
            cpu = [1000 * sum(c["cpu_s"][p] for c in of(name, r) for p in chosen)
                   / sum(c["window_s"] for c in of(name, r)) for r in repeats]
            memory = {k: np.median([sum(c["memory_mib"][p][k] for p in chosen) for c in of(name)])
                      for k in ("rss", "uss", "pss")}
            usage.append([name, part, spread(cpu, "{:.2f}"), *(f"{memory[k]:.1f}" for k in ("rss", "uss", "pss"))])
        for part in parts:
            startup.append([name, part, *(f"{np.median([c['startup'][part][k] for c in of(name)]):.0f}"
                                           for k in ("created_ms", "connected_ms")), ""])
        first = [c["startup"]["first_action_ms"] for c in of(name)]
        all_up = [max(c["startup"][p]["connected_ms"] for p in parts) for c in of(name)]
        startup.append([name, "total", "", f"{np.median(all_up):.0f}",
                        f"{np.median(first):.0f} (max {max(first):.0f})"])

    keys = sorted({(c["scenario"], c["seed"]) for c in cells})
    catches = []
    for scenario, seed in keys:
        row = [scenario, seed]
        for name in names:
            found = sorted({(c["catches"], c["misses"]) for c in of(name)
                            if (c["scenario"], c["seed"]) == (scenario, seed)})
            row.append(", ".join(f"{a}/{b}" for a, b in found))
        catches.append(row)
    same = all(row[2] == row[3] for row in catches)
    overruns = sum(c["overruns"] for c in cells)

    text = [
        "# ROS 2 overhead of the four-node Kalman hunter, development seeds (not a test result)", "",
        f"{meta['created']}, commit `{meta['commit']}` with uncommitted files: "
        f"{', '.join(f.strip() for f in meta['uncommitted_files']) or 'none'}. "
        f"CPU (recorded by hand): {meta['cpu']}. Power (recorded by hand): {meta['power']}. "
        f"{meta['logical_cpus']} logical CPUs, {meta['ram_gib']} GiB visible to WSL, {meta['os']}, "
        f"Python {meta['python']}, numpy {meta['numpy']}, ROS 2 {meta['ros_distro']}, Fast DDS over shared memory.", "",
        f"{len(SCENARIOS)} scenarios x seeds {meta['seeds']} x {meta['minutes']} simulated minute(s) x "
        f"{len(repeats)} repeat(s), one decision every 50 ms of wall time. Each run in fresh processes. "
        f"Late decisions (the previous one ran past 50 ms): {overruns}. "
        f"In-process and ROS Kalman catches identical: {'yes' if same else '**NO**'}.", "",
        "## Latency per decision, ms", "",
        "Median over repeats (lowest-highest repeat). End to end: simulator writes the observation to a pipe "
        "until it has read the action. Computing: time inside the controller's own code, summed over the nodes. "
        "Transport: end to end minus computing, decision by decision. The first decision of a run is left out.", "",
        *table(["controller", "end to end median", "p95", "computing median", "p95", "transport median", "p95"],
               latency),
        "The in-process transport is the pipe alone. Every controller pays it, including kalman-ros, so the extra "
        "transport of ROS is the difference between the kalman-ros and kalman rows.", "",
        "## Computing time per node, ms", "",
        *table(["controller", "process", "median", "p95"], stages),
        "## CPU and memory", "",
        "CPU in ms per second of wall time (10 = 1% of one core), all threads, startup left out; median over "
        "repeats (lowest-highest). Memory in MiB: the largest sample of a run, then the median over runs. "
        "**The RSS total counts shared memory (libraries, Fast DDS segments) once per process that maps it.** "
        "Private (USS) leaves shared pages out altogether. PSS divides each shared page among its users, so its "
        "total counts it once.", "",
        *table(["controller", "process", "CPU ms/s", "RSS", "private (USS)", "PSS"], usage),
        "## Startup, ms from spawning the process", "",
        "Created: imports done, controller or node built. Connected: its ROS links are matched (same as created "
        "without ROS). Total: all connected, and first action read by the simulator, from the first spawn. "
        "Median over runs.", "",
        *table(["controller", "process", "created", "connected", "first action"], startup),
        "## Catches/misses per run", "",
        "All repeats merged; one value means every repeat agreed.", "",
        *table(["scenario", "seed", *names], catches),
        "## How to read it", "",
        "- The simulator and the meter are a separate process and are not counted.",
        "- Every node and the in-process host import numpy through arena.py. The host does not import rclpy.",
        "- Nodes are plain rclpy defaults (parameter services, rosout publisher), reliable QoS depth 10, "
        "single-threaded executor, Float64MultiArray messages.",
        "- WSL2 is a virtual machine on one laptop. Clock speed and other programs were not controlled. Do not "
        "compare with the Windows numbers.",
        "- Not measured: energy, power, kernel work not charged to these processes.",
    ]
    (out / "SUMMARY.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["correctness", "resources"])
    parser.add_argument("--cpu", default="not recorded")
    parser.add_argument("--power", default="not recorded")
    parser.add_argument("--minutes", type=int, default=1)
    parser.add_argument("--seeds", type=int, help="default: 10 for correctness, 2 for resources")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    count = args.seeds or (10 if args.mode == "correctness" else 2)
    args.seed_list = list(endurance.SEEDS[:count])
    if min(args.minutes, args.repeats, count) < 1 or count > len(endurance.SEEDS):
        parser.error("minutes, seeds and repeats must be positive, seeds within 20000-29999")
    out = args.out or ROOT / "results" / f"ros2-{args.mode}-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True)  # never into an existing run
    meta = machine(args)
    (correctness if args.mode == "correctness" else resources)(args, out, meta)


if __name__ == "__main__":
    main()
