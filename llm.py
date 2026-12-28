"""LLM controller behind a small provider interface.

python llm.py [--scenario N] [--seed S] [--realtime]   one episode with real calls to local Ollama

Every request and reply goes to runs/llm_log.jsonl, which is also the cache.
"""

import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from typing import Protocol

from arena import DT, SCENARIOS
from run import run_episode

LOG = Path(__file__).with_name("runs") / "llm_log.jsonl"
MODEL = "llama3.2:3b"
PERIOD = 10  # steps between queries (2 Hz), per SPEC.md
HISTORY = 3  # earlier queries shown in the prompt

SYSTEM_PROMPT = """\
You steer a hunter in a 2D game. Catch the one true prey: get within 2 units of it before 20 s are over.
The arena is 100 x 100 units, origin bottom-left, y up, with solid walls.
Heading is in radians, 0 along +x, counterclockwise positive.
Your speed is 15 units/s and your maximum turn rate is 4 rad/s. The prey's speed is 10.5 units/s and its maximum turn rate is 3 rad/s. The prey turns away from you when you are close.
You see dots with position noise of about 1 unit, in random order, without labels. Some dots may not be the prey, and the prey may be missing.
Reply with one number from -1 to 1 and nothing else: the fraction of your maximum turn rate to hold until your next reply. Positive turns counterclockwise (left), negative clockwise (right), 0 goes straight."""

NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)")


class CallCapReached(RuntimeError):
    pass


class Provider(Protocol):
    info: dict  # everything besides the messages that can change the reply

    def complete(self, messages: list) -> str:
        """Return the reply text. Raise TimeoutError if none arrives in time."""


class OllamaProvider:
    HOST = "http://127.0.0.1:11434"
    OPTIONS = {"temperature": 0, "seed": 0, "num_predict": 16}

    def __init__(self, model=MODEL, timeout=60.0):
        self.model, self.timeout = model, timeout
        with urllib.request.urlopen(f"{self.HOST}/api/tags", timeout=10) as response:
            digests = {m["name"]: m["digest"] for m in json.load(response)["models"]}
        if model not in digests:
            raise ValueError(f"model {model} is not installed in Ollama")
        self.info = {"provider": "ollama", "model": model, "digest": digests[model],
                     "options": self.OPTIONS}

    def _chat(self, messages, timeout):
        body = {"model": self.model, "messages": messages, "stream": False,
                "options": self.OPTIONS, "keep_alive": "10m"}
        request = urllib.request.Request(
            f"{self.HOST}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.URLError as error:  # connect timeouts arrive wrapped
            if isinstance(error.reason, TimeoutError):
                raise TimeoutError from error
            raise

    def warmup(self):
        """Load the model into memory so the first timed call does not include loading."""
        self._chat([], 300)

    def complete(self, messages):
        response = self._chat(messages, self.timeout)
        self.usage = (response.get("prompt_eval_count", 0), response.get("eval_count", 0))
        return response["message"]["content"]


def parse(reply):
    """A bare number in [-1, 1], else None. Only surrounding whitespace is ignored."""
    text = reply.strip()
    if not NUMBER.fullmatch(text):
        return None
    value = float(text)
    return value if -1 <= value <= 1 else None


def _describe(obs):
    dots = " ".join(f"({x:.1f},{y:.1f})" for x, y in obs.dots) or "none"
    return f"me {obs.x:.1f} {obs.y:.1f} heading {obs.heading:.2f} dots {dots}"


class LLMAgent:
    """Queries the provider every PERIOD steps and holds the turn in between.

    max_calls and the counters cover the whole run, not one episode.
    """

    def __init__(self, provider, log_path=LOG, *, max_calls, use_cache=True):
        self.provider, self.log_path = provider, Path(log_path)
        self.max_calls, self.use_cache = max_calls, use_cache
        self.calls = self.cache_hits = self.invalid = self.timeouts = 0
        self.records = []
        self.cache = {}
        if self.log_path.exists():
            for line in self.log_path.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                if record["status"] != "timeout":
                    self.cache[record["key"]] = record["reply"]
        self.reset(0)

    def reset(self, seed):
        self.step = self.next_query = 0
        self.turn = 0.0
        self.history = deque(maxlen=HISTORY)

    def skip(self, ticks):
        """Steps that passed without act() while a reply was late (real-time mode)."""
        self.step += ticks

    def act(self, observation):
        if self.step >= self.next_query:
            self._query(observation)
            self.next_query = self.step + PERIOD
        self.step += 1
        return self.turn

    def _query(self, observation):
        now = f"t={self.step * DT:.2f}"
        lines = ["past:", *self.history] if self.history else []
        lines += [f"now {now}: {_describe(observation)}", "turn?"]
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "\n".join(lines)},
        ]
        request = {**self.provider.info, "messages": messages}
        key = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()

        cached = self.use_cache and key in self.cache
        status, latency, tokens = "ok", 0.0, (0, 0)
        if cached:
            reply = self.cache[key]
            self.cache_hits += 1
        else:
            if self.calls >= self.max_calls:
                raise CallCapReached(f"call cap of {self.max_calls} reached")
            self.calls += 1
            start = time.perf_counter()
            try:
                reply = self.provider.complete(messages)
                tokens = getattr(self.provider, "usage", tokens)
            except TimeoutError:
                reply = None
            latency = time.perf_counter() - start

        value = None if reply is None else parse(reply)
        if reply is None:
            status = "timeout"
            self.timeouts += 1
        elif value is None:
            status = "invalid"
            self.invalid += 1
        else:
            self.turn = value
        if reply is not None:
            self.cache[key] = reply

        record = {"key": key, "t": self.step * DT, "request": request, "reply": reply, "status": status,
                  "cached": cached, "latency_s": round(latency, 3), "turn": self.turn,
                  "tokens": tokens}
        self.records.append(record)
        self.log_path.parent.mkdir(exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(record) + "\n")
        self.history.append(f"{now}: {_describe(observation)} -> turned {self.turn:.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=int, default=1, choices=list(SCENARIOS))
    parser.add_argument("--seed", type=int, default=0, help="development seeds are 0-199")
    parser.add_argument("--realtime", action="store_true", help="the world keeps moving while the model answers")
    parser.add_argument("--max-calls", type=int, default=40, help="hard cap; a full turn-based episode needs 40")
    parser.add_argument("--timeout", type=float, default=60.0, help="seconds per call")
    args = parser.parse_args()
    if not 0 <= args.seed <= 199:
        parser.error("seed must be in the development range 0-199")

    provider = OllamaProvider(timeout=args.timeout)
    print(f"model {provider.model} digest {provider.info['digest'][:12]}, loading...", flush=True)
    provider.warmup()
    agent = LLMAgent(provider, max_calls=args.max_calls)
    captured, steps, _ = run_episode(agent, args.scenario, args.seed, realtime=args.realtime)

    print(f"{'t':>6} {'status':<8}{'latency':>8} {'turn':>6}  reply")
    for r in agent.records:
        latency = "cached" if r["cached"] else f"{r['latency_s']:.2f} s"
        print(f"{r['t']:>6.2f} {r['status']:<8}{latency:>8} {r['turn']:>6.2f}  {r['reply']!r}")
    mode = "real-time" if args.realtime else "turn-based"
    print(f"{mode}, scenario {args.scenario}, seed {args.seed}: "
          f"{'captured' if captured else 'missed'} at {steps * DT:.2f} s")
    print(f"calls {agent.calls}, cache hits {agent.cache_hits}, invalid {agent.invalid}, timeouts {agent.timeouts}")
    live = sorted(r["latency_s"] for r in agent.records if not r["cached"])
    if live:
        print(f"latency min {live[0]:.2f} s, median {live[len(live) // 2]:.2f} s, max {live[-1]:.2f} s")


if __name__ == "__main__":
    main()
