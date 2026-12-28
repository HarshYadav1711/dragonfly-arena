"""LLM agent tests. Fake provider and fake clock only: no network."""

import io
import json
import urllib.error

import pytest

import llm
from arena import DT, Observation
from run import run_episode

OBS = Observation(12.34, 56.78, 0.5, ((1.0, 2.0), (3.04, 4.06)))


class Fake:
    info = {"provider": "fake", "model": "m"}

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def complete(self, messages):
        self.seen.append(messages)
        reply = self.replies.pop(0) if self.replies else "0.5"
        if isinstance(reply, Exception):
            raise reply
        return reply


def make(tmp_path, *replies, **kwargs):
    fake = Fake(*replies)
    return llm.LLMAgent(fake, tmp_path / "log.jsonl", **{"max_calls": 100, **kwargs}), fake


def log(tmp_path):
    return [json.loads(line) for line in (tmp_path / "log.jsonl").read_text().splitlines()]


@pytest.mark.parametrize("reply, value", [("0.5", 0.5), ("-1", -1.0), (" .25\n", 0.25), ("+1.0", 1.0)])
def test_numeric_reply_is_accepted(reply, value):
    assert llm.parse(reply) == value


@pytest.mark.parametrize("reply", ["", "turn 0.5", "0.5.", "0,5", "2", "-1.01", "1e-1", "nan", "0.1 0.2", "<think></think>0.5"])
def test_anything_else_is_invalid(reply):
    assert llm.parse(reply) is None


def test_queries_every_10_steps_and_holds(tmp_path):
    agent, fake = make(tmp_path, "0.1", "0.2")
    assert [agent.act(OBS) for _ in range(20)] == [0.1] * 10 + [0.2] * 10
    assert len(fake.seen) == 2


def test_invalid_and_timeout_keep_previous_value_and_are_counted(tmp_path):
    agent, _ = make(tmp_path, "left", "0.4", "2.0", TimeoutError())
    turns = [agent.act(OBS) for _ in range(40)]
    assert turns[::10] == [0.0, 0.4, 0.4, 0.4]
    assert (agent.calls, agent.invalid, agent.timeouts) == (4, 2, 1)
    assert [r["status"] for r in log(tmp_path)] == ["invalid", "ok", "invalid", "timeout"]
    assert log(tmp_path)[0]["reply"] == "left"


def test_prompt_has_observation_and_short_history(tmp_path):
    agent, fake = make(tmp_path)
    for _ in range(60):
        agent.act(OBS)
    user = fake.seen[-1][1]["content"]
    assert "me 12.3 56.8 heading 0.50 dots (1.0,2.0) (3.0,4.1)" in user
    assert [line.split(":")[0] for line in user.splitlines()[1:-2]] == ["t=1.00", "t=1.50", "t=2.00"]
    assert "turned 0.50" in user


def test_call_cap_stops_the_run_across_episodes(tmp_path):
    agent, fake = make(tmp_path, max_calls=1)
    agent.act(OBS)
    agent.reset(1)
    fake_obs = Observation(1.0, 1.0, 0.0, ())  # different request, so not a cache hit
    with pytest.raises(llm.CallCapReached):
        agent.act(fake_obs)
    assert len(fake.seen) == 1


def test_cache_replays_without_calling_and_says_so(tmp_path):
    make(tmp_path, "0.3")[0].act(OBS)
    agent, fake = make(tmp_path)
    assert agent.act(OBS) == 0.3
    assert (fake.seen, agent.calls, agent.cache_hits) == ([], 0, 1)
    assert log(tmp_path)[-1]["cached"] is True


class Timed:
    """Takes `delay` seconds of fake time per act; turns 1.0."""

    def __init__(self, delay):
        self.delay, self.now, self.acts, self.skipped = delay, 0.0, 0, 0

    def reset(self, seed):
        pass

    def act(self, observation):
        self.acts += 1
        self.now += self.delay
        return 1.0

    def skip(self, ticks):
        self.skipped += ticks


def test_realtime_delay_becomes_ticks_with_the_last_action():
    agent = Timed(3.5 * DT)
    _, steps, traj = run_episode(agent, 1, 0, realtime=True, clock=lambda: agent.now)
    headings = [t[1] for t in traj]
    assert headings[1:4] == [headings[0]] * 3  # still the initial action, 0
    assert headings[4] != headings[3]  # reply arrives: 1.0 applied
    assert agent.skipped == 3 * agent.acts
    assert steps <= agent.acts * 4


def test_turn_based_and_sub_tick_delay_lose_no_ticks():
    for delay, realtime in ((3.5 * DT, False), (0.9 * DT, True)):
        agent = Timed(delay)
        _, steps, _ = run_episode(agent, 1, 0, realtime=realtime, clock=lambda: agent.now)
        assert agent.acts == steps


def test_query_period_counts_ticks_missed_while_waiting(tmp_path):
    agent, fake = make(tmp_path)
    agent.act(OBS)
    agent.skip(12)
    agent.act(OBS)
    assert len(fake.seen) == 2
    assert "t=0.65" in fake.seen[-1][1]["content"]


def test_realtime_never_replays_the_cache(tmp_path):
    agent, _ = make(tmp_path)
    run_episode(agent, 1, 0, realtime=True, clock=lambda: 0.0)
    again, fake = make(tmp_path)
    run_episode(again, 1, 0, realtime=True, clock=lambda: 0.0)
    assert again.cache_hits == 0 and fake.seen


@pytest.mark.parametrize("error", [TimeoutError(), urllib.error.URLError(TimeoutError())])
def test_ollama_timeouts_surface_as_timeout_error(monkeypatch, error):
    def urlopen(*args, **kwargs):
        raise error

    monkeypatch.setattr(llm.urllib.request, "urlopen", urlopen)
    provider = llm.OllamaProvider.__new__(llm.OllamaProvider)  # skip the version lookup
    provider.model, provider.timeout = "m", 1.0
    with pytest.raises(TimeoutError):
        provider.complete([])


def test_ollama_sends_the_messages_to_the_chat_call(monkeypatch):
    sent = []

    def urlopen(request, timeout):
        if isinstance(request, str):  # the /api/tags lookup
            return io.BytesIO(b'{"models": [{"name": "llama3.2:3b", "digest": "abc"}]}')
        sent.append((request.full_url, json.loads(request.data)))
        return io.BytesIO(b'{"message": {"content": "0.5"}}')

    monkeypatch.setattr(llm.urllib.request, "urlopen", urlopen)
    provider = llm.OllamaProvider()
    messages = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]
    assert provider.complete(messages) == "0.5"
    url, body = sent[0]
    assert url.endswith("/api/chat") and body["messages"] == messages
    assert body["model"] == provider.info["model"] == "llama3.2:3b"
