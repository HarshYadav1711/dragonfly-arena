import dataclasses
import math
import os

import numpy as np
import pytest

import arena as world
from controllers import RandomAgent
from arena import Arena, Observation
from run import run_episode

SCENARIOS = (1, 2, 3, 4, 5)


@pytest.fixture(autouse=True)
def base_world(monkeypatch):
    """The mechanics below are tested at level 0; the v2 levels have their own tests."""
    monkeypatch.setattr(world, "V2", dict.fromkeys(SCENARIOS, 0))


def place(arena, hunter, heading, prey, prey_heading=0.0):
    arena.hunter[:] = hunter
    arena.heading = heading
    arena.pos[0] = prey
    arena.dirs[0] = prey_heading


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_same_seed_gives_identical_trajectory(scenario):
    a = run_episode(RandomAgent(), scenario, seed=7)
    b = run_episode(RandomAgent(), scenario, seed=7)
    c = run_episode(RandomAgent(), scenario, seed=8)
    assert a == b
    assert a != c


def test_draws_do_not_depend_on_the_hunter():
    a, b = Arena(5, seed=3), Arena(5, seed=3)
    for _ in range(100):
        a.step(1.0)
        b.step(-1.0)
        np.testing.assert_array_equal(a.pos[1:], b.pos[1:])  # decoys never flee


def test_start_layout():
    for seed in range(50):
        for scenario in SCENARIOS:
            arena = Arena(scenario, seed)
            for p in arena.pos:
                assert math.dist(p, arena.hunter) >= 30  # decoys too, or distance marks them
            for x, y, r in arena.obstacles:
                assert 4 <= r <= 8
                for p in (arena.hunter, *arena.pos):
                    assert math.dist(p, (x, y)) >= r
            for i, (x, y, r) in enumerate(arena.obstacles):
                for x2, y2, r2 in arena.obstacles[i + 1:]:
                    assert math.dist((x, y), (x2, y2)) >= r + r2
            assert len(arena.obstacles) == (5 if scenario == 3 else 0)
            assert len(arena.pos) == (5 if scenario == 5 else 1)
            assert len(arena.obs.dots) == {4: 11, 5: 5}.get(scenario, len(arena.obs.dots))


def test_capture():
    arena = Arena(1, seed=0)
    place(arena, hunter=(50, 50), heading=0.0, prey=(52.2, 50))
    arena.step(0.0)
    assert arena.captured and arena.done and arena.t == 1
    with pytest.raises(RuntimeError):
        arena.step(0.0)


def test_timeout():
    arena = Arena(1, seed=0)
    while not arena.done:
        place(arena, hunter=(20, 20), heading=0.0, prey=(80, 80))
        arena.step(0.0)
    assert arena.t == 400 and not arena.captured


def test_occluded_prey_is_absent():
    arena = Arena(3, seed=0)
    arena.obstacles = [(50.0, 50.0, 8.0)]
    place(arena, hunter=(20, 50), heading=0.0, prey=(80, 50))
    assert arena.observe().dots == ()
    place(arena, hunter=(20, 50), heading=0.0, prey=(20, 80))
    assert len(arena.observe().dots) == 1


@pytest.mark.parametrize("scenario,n", [(4, 11), (5, 5)])
def test_observation_carries_no_identity_or_order_clue(scenario, n):
    assert [f.name for f in dataclasses.fields(Observation)] == ["x", "y", "heading", "dots"]
    arena = Arena(scenario, seed=1)
    index_of_prey = []
    for _ in range(3000):
        place(arena, hunter=(5, 5), heading=0.0, prey=(80, 80))
        obs = arena.observe()
        assert type(obs.dots) is tuple and len(obs.dots) == n
        assert all(type(d) is tuple and [type(v) for v in d] == [float, float] for d in obs.dots)
        arena.pos[1:] = 30.0  # keep decoys away from the prey so it can be picked out
        obs = arena.observe()
        index_of_prey.append(min(range(n), key=lambda i: math.dist(obs.dots[i], (80, 80))))
    share = np.bincount(index_of_prey, minlength=n) / len(index_of_prey)
    assert np.all(np.abs(share - 1 / n) < 0.03)
    with pytest.raises(dataclasses.FrozenInstanceError):
        obs.x = 0.0


def test_agent_gets_only_the_observation():
    seen = []

    class Spy:
        def reset(self, seed):
            seen.append(seed)

        def act(self, observation):
            assert type(observation) is Observation
            return 0.0

    run_episode(Spy(), 1, seed=11)
    assert seen != [11]  # the episode seed would let an agent rebuild the world


def test_bad_actions_are_clipped_or_zeroed():
    for turn, expected in [(5.0, 0.2), (-5.0, -0.2), (math.nan, 0.0), (math.inf, 0.0)]:
        arena = Arena(1, seed=0)
        place(arena, hunter=(50, 50), heading=1.0, prey=(90, 90))
        arena.step(turn)
        assert arena.heading == pytest.approx(1.0 + expected)


def test_hunter_slides_and_prey_bounces():
    arena = Arena(1, seed=0)
    place(arena, hunter=(99.9, 50), heading=math.pi / 4, prey=(0.1, 90), prey_heading=math.pi)
    arena.step(0.0)
    assert arena.hunter[0] == 100 and arena.hunter[1] > 50
    assert arena.heading == pytest.approx(math.pi / 4)
    assert arena.pos[0][0] >= 0 and math.cos(arena.dirs[0]) > 0

    arena = Arena(3, seed=0)
    arena.obstacles = [(50.0, 50.0, 8.0)]
    place(arena, hunter=(41.9, 49), heading=0.0, prey=(58.1, 50), prey_heading=math.pi)
    arena.step(0.0)
    assert math.dist(arena.hunter, (50, 50)) == pytest.approx(8) and arena.heading == 0.0
    assert math.dist(arena.pos[0], (50, 50)) >= 8 - 1e-9 and math.cos(arena.dirs[0]) > 0


def test_prey_flees_and_decoys_do_not():
    arena = Arena(5, seed=0)
    place(arena, hunter=(40, 50), heading=math.pi, prey=(50, 50), prey_heading=math.pi / 2)
    arena.step(0.0)
    assert arena.dirs[0] == pytest.approx(math.pi / 2 - 0.15)  # 3 rad/s toward heading 0


def test_renderer_only_reads(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    import pygame
    import render

    pygame.init()
    screen = pygame.display.set_mode((render.SIZE, render.SIZE))
    drawn, plain = Arena(3, seed=2), Arena(3, seed=2)
    for _ in range(20):
        render.draw(screen, drawn, paused=False)
        assert drawn.step(0.5) == plain.step(0.5)
    pygame.quit()


def test_renderer_keys():
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame
    import render

    view = render.View(seed=4)
    view.key(pygame.K_SPACE)
    view.tick()
    assert view.paused and view.arena.t == 0
    view.key(pygame.K_SPACE)
    view.tick()
    assert view.arena.t == 1
    view.key(pygame.K_3)
    assert view.arena.scenario == 3 and view.arena.t == 0
    view.tick()
    view.key(pygame.K_r)
    assert view.arena.scenario == 3 and view.arena.t == 0


def test_false_dots_get_the_same_noise_as_the_prey():
    # Without it only the real prey could ever be seen outside the walls.
    arena = Arena(4, seed=0)
    place(arena, hunter=(50, 50), heading=0.0, prey=(50, 80))
    assert any(not 0 <= v <= 100 for _ in range(500) for dot in arena.observe().dots for v in dot)


def test_hard_levels_draw_the_same_numbers_whatever_the_hunter_does():
    a, b = Arena(5, seed=3, level=10), Arena(5, seed=3, level=10)
    for _ in range(100):
        a.step(1.0)
        b.step(-1.0)
        np.testing.assert_array_equal(a.pos[1:], b.pos[1:])
        np.testing.assert_array_equal(a._hidden, b._hidden)
        assert a._offset == b._offset


def test_dropouts_hide_dots_for_whole_blocks():
    arena = Arena(1, seed=0, level=10)  # 70% dropout
    seen = []
    for _ in range(400):
        place(arena, hunter=(5, 5), heading=0.0, prey=(80, 80))
        arena.step(0.0)
        seen.append(len(arena.obs.dots))
    blocks = [set(seen[i:i + 10]) for i in range(9, 390, 10)]  # seen[9] is the state at t=10
    assert all(len(b) == 1 for b in blocks) and 0.55 < 1 - np.mean(seen) < 0.85


def test_a_fleeing_prey_jinks_only_above_level_0():
    for level, straight in ((0, True), (10, False)):
        arena = Arena(1, seed=0, level=level)
        place(arena, hunter=(40, 50), heading=math.pi, prey=(50, 50), prey_heading=0.0)
        arena.step(0.0)
        assert bool(arena.dirs[0] == 0.0) is straight


def test_level_0_reproduces_the_committed_v1_episodes():
    import evaluate

    rows = evaluate.load(evaluate.ROOT / "results/20261228-083511/episodes.csv")
    sample = [r for r in rows if r["agent"] != "llm" and r["seed"] == 0]
    evaluate.use_params("v1")
    try:
        for r in sample:
            row = evaluate.episode(r["agent"], evaluate.make_agent(r["agent"]), r["scenario"], r["seed"])
            assert (row["captured"], row["steps"]) == (r["captured"], r["steps"]), r
    finally:
        evaluate.use_params("v2r2")


def test_v2_levels_match_calibration():
    import json
    from pathlib import Path

    saved = json.loads(Path(__file__).with_name("calibration.json").read_text())
    source = Path(__file__).with_name("arena.py").read_text()
    assert "V2 = {%s}" % ", ".join(f"{s}: {k}" for s, k in saved["levels"].items()) in source
