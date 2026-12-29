"""LLM controller behind a small provider interface.

python llm.py [--scenario N] [--seed S] [--realtime]   one episode with real calls to local Ollama

gate.py can also use two hosted providers, whose keys come from .env.

Every request and reply goes to runs/llm_log.jsonl, which is also the cache.
"""

import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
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
DOTENV = Path(__file__).with_name(".env")
MAX_REPLY = 4096  # hosted models, thinking included

SYSTEM_PROMPT = """\
You steer a hunter in a 2D game. Catch the one true prey: get within 2 units of it before 20 s are over.
The arena is 100 x 100 units, origin bottom-left, y up, with solid walls.
Heading is in radians, 0 along +x, counterclockwise positive.
Your speed is 15 units/s and your maximum turn rate is 4 rad/s. The prey's speed is 10.5 units/s and its maximum turn rate is 3 rad/s. The prey turns away from you, unevenly, when you are close.
You see dots with position noise, in random order, without labels. Some dots may not be the prey, and the prey may be missing.
Your answer is one number from -1 to 1: the fraction of your maximum turn rate to hold until your next reply. Positive turns counterclockwise (left), negative clockwise (right), 0 goes straight.

Always reply with exactly these three lines and nothing before them. Only the ANSWER line is read, but write the two lines above it first.
direction = atan2(dot_y - my_y, dot_x - my_x) = <radians>
difference = direction - heading = <radians, brought into -3.14 to 3.14>
ANSWER: <number>

A positive difference means the dot is to your left, so the answer is positive. A negative difference means it is to your right, so the answer is negative.

Example: me 50.0 50.0 heading 0.00 dots (60.0,65.0)
direction = atan2(15.0, 10.0) = 0.98
difference = 0.98 - 0.00 = 0.98
ANSWER: 0.8

Example: me 30.0 70.0 heading 1.57 dots (50.0,72.0)
direction = atan2(2.0, 20.0) = 0.10
difference = 0.10 - 1.57 = -1.47
ANSWER: -1"""

ANSWER = re.compile(r"ANSWER:\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))")


class CallCapReached(RuntimeError):
    pass


class Provider(Protocol):
    info: dict  # everything besides the messages that can change the reply

    def complete(self, messages: list) -> str:
        """Return the reply text. Raise TimeoutError if none arrives in time."""


class OllamaProvider:
    HOST = "http://127.0.0.1:11434"
    OPTIONS = {"temperature": 0, "seed": 0, "num_predict": 200}

    def __init__(self, model=MODEL, timeout=60.0):
        self.model, self.timeout = model, timeout
        with urllib.request.urlopen(f"{self.HOST}/api/tags", timeout=10) as response:
            digests = {m["name"]: m["digest"] for m in json.load(response)["models"]}
        if model not in digests:
            raise ValueError(f"model {model} is not installed in Ollama")
        self.info = {"provider": "ollama", "model": model, "digest": digests[model],
                     "options": self.OPTIONS}
        # qwen3 would otherwise spend the whole reply limit on hidden reasoning
        self.extra = {"think": False} if model.startswith("qwen3") else {}
        self.info.update(self.extra)

    def _chat(self, messages, timeout):
        body = {"model": self.model, "messages": messages, "stream": False,
                "options": self.OPTIONS, "keep_alive": "10m", **getattr(self, "extra", {})}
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


class ProviderError(RuntimeError):
    """A hosted call that failed, or whose serving model is not provably the pinned one. Stops the run."""


def env(name):
    """One NAME=value from .env."""
    for line in DOTENV.read_text(encoding="utf-8-sig").splitlines():
        key, equals, value = line.partition("=")
        if equals and key.strip() == name:
            return value.strip().strip("\"'")
    raise ValueError(f"{name} is not set in .env")


class HostedProvider:
    served = None  # what the last reply says served it
    timeout = 120.0

    def warmup(self):
        pass  # nothing to load, and no call to spend

    def _post(self, url, headers, body):
        self.served = None
        request = urllib.request.Request(url, json.dumps(body).encode(),
                                         {"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.load(response), response.headers
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")
            raise ProviderError(self._scrub(f"HTTP {error.code}: {detail[:500]}")) from None
        except (OSError, ValueError) as error:  # timeout, refused, not JSON
            raise ProviderError(self._scrub(f"no usable reply: {error}")) from None

    def _scrub(self, text):
        return text.replace(self._key, "<key>")


class GeminiProvider(HostedProvider):
    """Gemini through the Interactions API."""

    URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
    pace = 15.0  # seconds between gate calls; its free limits are only shown in AI Studio

    def __init__(self, model="gemini-helium"):
        self.model, self._key = model, env("GEMINI_API_KEY")
        self.info = {"provider": "gemini", "model": model, "thinking_level": "medium",
                     "max_output_tokens": MAX_REPLY}

    def complete(self, messages):
        system, user = (m["content"] for m in messages)
        data, _ = self._post(self.URL, {"x-goog-api-key": self._key}, {
            "model": self.model, "system_instruction": system, "input": user, "store": False,
            "generation_config": {k: self.info[k] for k in ("thinking_level", "max_output_tokens")}})
        self.served = data.get("model")
        if self.served != self.model:
            raise ProviderError(f"pinned {self.model}, served {self.served or 'unknown'}")
        if data.get("status") not in ("completed", "incomplete"):
            raise ProviderError(f"reply status {data.get('status')}")
        usage = data.get("usage", {})
        self.usage = (usage.get("total_input_tokens", 0),
                      usage.get("total_output_tokens", 0) + usage.get("total_thought_tokens", 0))
        return "".join(part.get("text", "") for step in data.get("steps", [])
                       if step.get("type") == "model_output" for part in step.get("content", []))


class FreeLLMProvider(HostedProvider):
    """One pinned platform:model through a local FreeLLMAPI, which must not fall back."""

    pace = 36.0  # 8000 tokens/min on Groq, if the whole reply limit counts against it

    def __init__(self, model="groq:openai/gpt-oss-120b"):
        base = env("FREELLMAPI_BASE_URL").rstrip("/")
        if urllib.parse.urlsplit(base).hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("FREELLMAPI_BASE_URL must point to this machine")
        self.url = base.removesuffix("/v1") + "/v1/chat/completions"
        self.model, self._key = model, env("FREELLMAPI_KEY")
        self.info = {"provider": "freellmapi", "model": model, "reasoning_effort": "medium",
                     "max_tokens": MAX_REPLY}

    def complete(self, messages):
        data, headers = self._post(self.url, {"Authorization": f"Bearer {self._key}"}, {
            "model": self.model, "messages": messages, "stream": False,
            "reasoning_effort": self.info["reasoning_effort"], "max_tokens": self.info["max_tokens"]})
        platform, _, model = self.model.partition(":")
        self.served = headers.get("X-Routed-Via")
        if self.served != f"{platform}/{model}" or data.get("model") != model:
            raise ProviderError(f"pinned {self.model}, served {self.served or 'unknown'} "
                                f"(model field: {data.get('model')})")
        if headers.get("X-Fallback-Attempts"):
            raise ProviderError(f"the proxy fell back {headers.get('X-Fallback-Attempts')} time(s)")
        if headers.get("X-FreeLLM-Cache") not in (None, "OFF", "MISS"):
            raise ProviderError("the proxy answered from its cache")
        usage = data.get("usage", {})
        self.usage = (usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        return data["choices"][0]["message"].get("content") or ""


def parse(reply):
    """The number in [-1, 1] on a closing "ANSWER: <number>" line, else None."""
    match = ANSWER.fullmatch(reply.strip().rpartition("\n")[2].strip())
    if not match:
        return None
    value = float(match[1])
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
                if record["reply"] is not None:
                    self.cache[record["key"]] = record["reply"]
        self.reset(0)

    def _log(self, record):
        self.records.append(record)
        self.log_path.parent.mkdir(exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(record) + "\n")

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
            except ProviderError as error:
                self._log({"key": key, "t": self.step * DT, "request": request, "reply": None,
                           "status": "error", "error": str(error),
                           "served": getattr(self.provider, "served", None)})
                raise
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
        if not cached and hasattr(self.provider, "served"):
            record["served"] = self.provider.served
        self._log(record)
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
