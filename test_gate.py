"""Gate tests. Fake providers only: no network."""

import math

import pytest

import gate


def test_states_are_fixed_balanced_and_unambiguous():
    for name in gate.SEEDS:
        states = gate.states(name)
        assert states == gate.states(name)
        assert sorted(a for _, a in states) == [-1] * 20 + [1] * 20
        for obs, answer in states:
            (x, y), = obs.dots
            error = math.remainder(math.atan2(y - obs.y, x - obs.x) - obs.heading, math.tau)
            assert 30 - 1e-6 <= math.degrees(error) * answer <= 150 + 1e-6
    assert gate.states("practice") != gate.states("final")


class Answers:
    info = {"provider": "fake"}

    def __init__(self, replies):
        self.replies = iter(replies)

    def complete(self, messages):
        return next(self.replies)


def test_scoring_and_one_sided_replies_fail(tmp_path):
    truth = [a for _, a in gate.states("final")]
    assert gate.score(Answers("ANSWER: 0.5" if a > 0 else "ANSWER: -0.5" for a in truth), "final", tmp_path / "a")["correct"] == 40
    assert gate.score(Answers(["ANSWER: 0.2"] * 40), "final", tmp_path / "b")["correct"] == 20
    assert gate.score(Answers(["ANSWER: 0"] * 20 + ["left"] * 20), "final", tmp_path / "c")["correct"] == 0


def test_a_pass_counts_only_for_the_same_model_and_prompt(tmp_path, monkeypatch):
    info, result = {"provider": "fake"}, tmp_path / "gate_result.json"
    assert not gate.passed(info, result)
    result.write_text('{"fingerprint": "%s", "correct": 32}' % gate.fingerprint(info))
    assert gate.passed(info, result)
    assert not gate.passed({"provider": "other"}, result)
    monkeypatch.setattr(gate.llm, "SYSTEM_PROMPT", "changed")
    assert not gate.passed(info, result)


class Hosted(Answers):
    info = {"provider": "gemini", "model": "g"}
    served = "g"
    pace = 0


def right(name):
    return ["ANSWER: 0.5" if a > 0 else "ANSWER: -0.5" for _, a in gate.states(name)]


def test_hosted_final_needs_a_practice_pass_and_runs_once(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "HERE", tmp_path)
    log = tmp_path / "log"
    with pytest.raises(SystemExit):  # no practice pass yet, so no call is made
        gate.run(Hosted([]), "final", log)
    assert gate.run(Hosted(["left"] * 40), "practice", log)["invalid"] == 40
    with pytest.raises(SystemExit):
        gate.run(Hosted([]), "final", log)
    summary = gate.run(Hosted(right("practice")), "practice", log)
    assert (summary["correct"], summary["served"]) == (40, ["g"])
    assert gate.run(Hosted(right("final")), "final", log)["correct"] == 40
    assert gate.passed(Hosted.info, tmp_path / "gate_result_gemini.json")
    with pytest.raises(SystemExit):
        gate.run(Hosted(right("final")), "final", log)


def test_a_stopped_final_run_still_counts_as_used(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "HERE", tmp_path)
    gate.run(Hosted(right("practice")), "practice", tmp_path / "log")
    with pytest.raises(StopIteration):
        gate.run(Hosted([]), "final", tmp_path / "log")
    with pytest.raises(SystemExit):
        gate.run(Hosted(right("final")), "final", tmp_path / "log")
