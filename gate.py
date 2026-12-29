"""Direction gate: the LLM must turn the right way before it enters any comparison.

python gate.py              says what would be run; makes no model calls
python gate.py --practice   40 practice states, for trying prompts and models (real calls)
python gate.py --final      the 40 gate states (real calls); writes gate_result.json

--provider gemini or freellmapi uses a hosted model instead of Ollama. Its results go to
gate_practice_<provider>.json and gate_result_<provider>.json; --final needs a practice pass
and runs once.

Each state is one noiseless dot, 30 to 150 degrees left or right of the heading, so the right turn
direction is known. A reply that is zero, invalid or late counts as wrong. evaluate.py runs the
LLM only if gate_result.json shows a pass for the same model, options and prompt.
"""

import argparse
import hashlib
import json
import math
import statistics
import time
from pathlib import Path

import numpy as np

import llm
from arena import Observation

HERE = Path(__file__).parent
RESULT = HERE / "gate_result.json"
LOG = llm.LOG.with_name("llm_gate.jsonl")
PASS = 32  # of 40; always turning one way scores 20
SEEDS = {"practice": 1, "final": 2}  # fixed, so both sets never change


def states(name):
    """[(Observation, +1 left or -1 right)], half each."""
    rng = np.random.default_rng(SEEDS[name])
    answers = rng.permutation([1] * 20 + [-1] * 20)
    out = []
    for answer in answers:
        while True:
            x, y = rng.uniform(20, 80, 2)
            heading = rng.uniform(-math.pi, math.pi)
            angle = heading + answer * math.radians(rng.uniform(30, 150))
            distance = rng.uniform(10, 30)
            dot = (x + distance * math.cos(angle), y + distance * math.sin(angle))
            if all(0 <= v <= 100 for v in dot):
                break
        obs = Observation(float(x), float(y), float(heading), (tuple(map(float, dot)),))
        out.append((obs, int(answer)))
    return out


def score(provider, name, log_path=LOG, pace=0):
    agent = llm.LLMAgent(provider, log_path, max_calls=40, use_cache=False)
    correct = 0
    for i, (obs, answer) in enumerate(states(name)):
        if i:
            time.sleep(pace)  # rate limits; outside the timed call
        agent.reset(0)  # no history: each state stands alone
        correct += agent.act(obs) * answer > 0
    return {"correct": int(correct), "invalid": agent.invalid, "timeouts": agent.timeouts,
            "median_latency_s": statistics.median(r["latency_s"] for r in agent.records),
            "served": sorted({r["served"] for r in agent.records if r.get("served")})}


def fingerprint(info):
    """Changes with the model, its options or the way a state is written into the prompt."""
    parts = [info, llm.SYSTEM_PROMPT, llm._describe(states("final")[0][0])]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def passed(info, result=RESULT):
    if not result.exists():
        return False
    saved = json.loads(result.read_text())
    return saved["fingerprint"] == fingerprint(info) and saved["correct"] >= PASS


def run(provider, name, log_path=LOG, pace=None):
    """Score one set and record it. Hosted providers get their own files and one final run."""
    info = provider.info
    hosted = info["provider"] != "ollama"
    suffix = f"_{info['provider']}" if hosted else ""
    final = HERE / f"gate_result{suffix}.json"
    practice = HERE / f"gate_practice{suffix}.json"

    def record(path, result):
        path.write_text(json.dumps({"model": info, "fingerprint": fingerprint(info), **result,
                                    "of": 40, "pass_mark": PASS}, indent=1) + "\n")

    if hosted and name == "final":
        if final.exists():
            raise SystemExit(f"{final.name} exists: the final states were already used. Nothing run.")
        saved = json.loads(practice.read_text()) if practice.exists() else {}
        if saved.get("fingerprint") != fingerprint(info) or saved.get("correct", 0) < PASS:
            raise SystemExit("No practice pass for this model, options and prompt. Nothing run.")
        record(final, {"correct": 0, "passed": False, "stopped": True})  # used, even if it stops
    summary = score(provider, name, log_path, getattr(provider, "pace", 0) if pace is None else pace)
    result = {**summary, "passed": summary["correct"] >= PASS}
    if name == "final":
        record(final, result)
    elif hosted:
        record(practice, result)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--practice", action="store_true")
    mode.add_argument("--final", action="store_true")
    parser.add_argument("--provider", default="ollama", choices=["ollama", "gemini", "freellmapi"])
    parser.add_argument("--model", help="default: the provider's pinned model")
    parser.add_argument("--pace", type=float, help="seconds between calls to a hosted model")
    args = parser.parse_args()
    if not (args.practice or args.final):
        print(__doc__)
        print(f"Each run makes 40 calls to the chosen provider. Pass mark {PASS}/40. No calls made.")
        return
    name = "final" if args.final else "practice"
    cls = {"ollama": llm.OllamaProvider, "gemini": llm.GeminiProvider,
           "freellmapi": llm.FreeLLMProvider}[args.provider]
    provider = cls(args.model) if args.model else cls()
    provider.warmup()
    try:
        s = run(provider, name, pace=args.pace)
    except llm.ProviderError as error:
        raise SystemExit(f"run stopped: {error}")
    print(f"{name}: {s['correct']}/40 correct with {provider.info['model']} (pass mark {PASS}), "
          f"invalid {s['invalid']}, timeouts {s['timeouts']}, median latency {s['median_latency_s']:.2f} s, "
          f"served {', '.join(s['served']) or 'the local model'}")


if __name__ == "__main__":
    main()
