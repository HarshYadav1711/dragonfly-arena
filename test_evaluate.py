import math

import pytest

import evaluate
from arena import Observation
from baselines import PursuitAgent
from llm import LLMAgent


def test_pursuit_turns_to_nearest_dot_and_holds_zero_without_one():
    agent = PursuitAgent()
    obs = Observation(50.0, 50.0, 0.0, ((50.0, 90.0), (50.0, 45.0)))
    assert agent.act(obs) == -1.0
    assert agent.act(Observation(50.0, 50.0, 0.0, ())) == 0.0
    small = agent.act(Observation(50.0, 50.0, 0.0, ((60.0, 50.5),)))
    assert small == pytest.approx(math.atan2(0.5, 10) / 0.2)  # no overshoot in one step


def test_wrong_target_counts_each_entry_into_a_decoys_capture_radius():
    prey, far, near = (90.0, 90.0), (20.0, 20.0), (1.0, 0.0)
    states = [((0.0, 0.0), 0.0, (prey, decoy), None) for decoy in (far, near, near, far, near)]
    assert evaluate.wrong_targets(states) == 2


def test_recovery_needs_capture_within_five_seconds_of_reappearing():
    hidden = [False] + [True] * 10 + [False] * 50
    assert evaluate.recoveries(hidden, captured=True) == (1, 1)
    assert evaluate.recoveries(hidden, captured=False) == (1, 0)
    assert evaluate.recoveries(hidden + [False] * 200, captured=True) == (1, 0)
    assert evaluate.recoveries([True] * 9 + [False], captured=True) == (0, 0)  # under 0.5 s
    assert evaluate.recoveries([False] + [True] * 30, captured=False) == (1, 0)  # never reappears


def test_interval_matches_the_spec_bootstrap():
    mean, low, high = evaluate.interval([1.0] * 100)
    assert (mean, low, high) == (1.0, 1.0, 1.0)
    mean, low, high = evaluate.interval([-1.0, 1.0] * 500)
    assert mean == 0.0 and -0.1 < low < 0 < high < 0.1


def test_verdict():
    assert evaluate.verdict(0.1, 0.3) == "PASS (better)"
    assert evaluate.verdict(0.0, 0.3) == "FAIL (not shown better)"
    assert evaluate.verdict(-0.3, -0.1) == "FAIL (worse)"


def test_paired_uses_only_seeds_where_both_have_a_value():
    def row(agent, seed, time):
        return {"agent": agent, "scenario": 1, "seed": seed, "time_s": time}

    rows = [row("a", 0, 3.0), row("a", 1, None), row("b", 0, 1.0), row("b", 1, 9.0)]
    assert evaluate.paired(evaluate.index(rows), "a", "b", 1, range(2), "time_s")[0] == 2.0


class Echo:
    info = {"provider": "fake"}

    def complete(self, messages):
        self.usage = (100, 2)
        return "nonsense"


def test_llm_episode_row_counts_calls_tokens_and_invalid_replies(tmp_path):
    agent = LLMAgent(Echo(), tmp_path / "log.jsonl", max_calls=80, use_cache=False)
    row = evaluate.episode("llm", agent, 1, 0)
    calls = row["llm_calls"]
    assert calls >= 1 and row["invalid"] == calls
    assert (row["prompt_tokens"], row["reply_tokens"]) == (100 * calls, 2 * calls)
    second = evaluate.episode("llm", agent, 1, 1)
    assert second["llm_calls"] == agent.calls - calls  # per episode, not the running total


def test_rows_survive_a_round_trip_and_a_cut_off_last_line(tmp_path):
    path = tmp_path / "episodes.csv"
    row = evaluate.episode("kalman", evaluate.make_agent("kalman"), 1, 0)
    evaluate.save(path, [row])
    with path.open("a") as file:
        file.write("kalman,1,1,Tr")
    assert evaluate.load(path) == [row]


def test_dev_run_writes_config_csv_and_report(tmp_path):
    out = evaluate.run(tmp_path / "run", seeds=range(2), llm_seeds=range(0), workers=1)
    rows = evaluate.load(out / "episodes.csv")
    assert len(rows) == len(evaluate.AGENTS) * 5 * 2
    report = (out / "REPORT.md").read_text(encoding="utf-8")
    assert "Where we lose" in report and "DEVELOPMENT" in report and "Ablations" in report
    assert "Paired difference" in (out / "DETAILS.md").read_text(encoding="utf-8")
    assert "Paired difference" not in report  # the long tables stay out of the short report

    # An interrupted run finishes only what is missing, and gets the same outcomes.
    path = out / "episodes.csv"
    text = path.read_text(encoding="utf-8")
    path.write_text("".join(text.splitlines(True)[:-3]) + "kalman,1,1,Tr", encoding="utf-8")
    evaluate.run(out, seeds=range(2), llm_seeds=range(0), workers=1)
    again = evaluate.load(path)
    outcome = lambda rs: sorted((r["agent"], r["scenario"], r["seed"], r["steps"]) for r in rs)
    assert outcome(again) == outcome(rows)
    assert (out / "config.json").exists()


def test_test_seeds_need_a_clean_tree_and_no_earlier_test_run(tmp_path):
    with pytest.raises(SystemExit, match="uncommitted"):
        evaluate.check_test_run(tmp_path, dirty=" M arena.py")
    old = tmp_path / "20260101-000000"
    old.mkdir()
    (old / "config.json").write_text('{"seeds": "test"}')
    with pytest.raises(SystemExit, match="already"):
        evaluate.check_test_run(tmp_path, dirty="")
