import json

import pytest

import benchmark


def test_plugged_in_controller_end_to_end(tmp_path):
    out = tmp_path / "bench"
    benchmark.main(["--seeds", "1", "--llm-seeds", "1", "--no-llm", "--out", str(out),
                    "--add", "fly_extra=controllers:RandomAgent", "--only", "fly_extra", "pursuit@2hz"])
    extra = json.loads((out / "raw_fly_extra.json").read_text())
    slow = json.loads((out / "raw_pursuit@2hz.json").read_text())
    assert extra["parameters"] is None and slow["parameters"] == 0 and slow["period_steps"] == 10
    assert "fly_extra" in (out / "SUMMARY.md").read_text()


def test_two_hz_counts_decisions_only():
    rows = list(benchmark.episodes(*benchmark.build(benchmark.BUILTIN["kalman@2hz"]), range(1)))
    assert all(r["decisions"] == (r["steps"] + 9) // 10 for r in rows)


def test_refuses_test_seeds():
    with pytest.raises(SystemExit):
        benchmark.main(["--seeds", "201"])
