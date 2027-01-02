import json

import pytest

import benchmark
import endurance


class Spy:
    def __init__(self, turn=0.0):
        self.turn, self.calls = turn, []

    def reset(self, seed):
        self.calls.append("reset")

    def act(self, observation):
        return self.turn


class Keeper(Spy):
    def new_target(self):
        self.calls.append("new_target")


def test_different_controllers_meet_the_same_preys():
    a = endurance.simulate(Spy(1.0), 1, 3, 20000, 2400)
    b = endurance.simulate(benchmark.build(benchmark.BUILTIN["kalman"])[0], 1, 3, 20000, 2400)
    shared = min(len(a["preys"]), len(b["preys"]))
    assert shared > 3 and len(b["preys"]) > len(a["preys"])  # one gets further through it
    assert a["preys"][:shared] == b["preys"][:shared]
    assert a["preys"][0] != a["preys"][1]


def test_same_seed_gives_same_catches():
    spec = benchmark.BUILTIN["dragonfly"]
    a, b = (endurance.simulate(benchmark.build(spec)[0], 1, 5, 20001, 2400) for _ in range(2))
    assert a == b


def test_new_target_if_the_controller_has_it_else_reset():
    keeper, plain = Keeper(), Spy()
    for agent in (keeper, plain):
        result = endurance.simulate(agent, 1, 2, 20000, 1000)
    changes = len(result["preys"]) - 1
    assert changes >= 1
    assert keeper.calls == ["reset"] + ["new_target"] * changes
    assert plain.calls == ["reset"] * (changes + 1)


def test_time_limit_is_a_miss_and_the_unfinished_prey_is_neither():
    result = endurance.simulate(Spy(1.0), 1, 1, 20000, 1000)  # circles: 400-step preys
    assert result["catches"] + result["misses"] == len(result["preys"]) - 1
    assert result["misses"] >= 1


def test_end_to_end(tmp_path):
    out = tmp_path / "run"
    endurance.main(["--minutes", "1", "--seeds", "1", "--repeats", "2", "--only", "pursuit@2hz",
                    "--scenarios", "2", "--out", str(out)])
    (cell,) = json.loads((out / "raw.json").read_text())
    first, second = cell["repeats"]
    assert (first["catches"], first["misses"]) == (second["catches"], second["misses"])
    assert first["decisions"] >= 120 and first["cpu_ms_per_sim_s"] > 0 and first["load_ms"] > 0
    assert len(first["minutes"]) == 1 and first["minutes"][0]["rss_mib"] > 0
    assert cell["median"]["catches_per_min"] == first["catches"]
    assert "pursuit@2hz" in (out / "SUMMARY.md").read_text()


@pytest.mark.parametrize("start", ["0", "10000", "29991", "30000"])
def test_refuses_seeds_outside_the_endurance_range(start):
    with pytest.raises(SystemExit):
        endurance.main(["--seed-start", start])
