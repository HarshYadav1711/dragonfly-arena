"""Demo logic tests. Fake provider only: no window, no network."""

import threading
import time

import pygame
import pytest

from demo import Demo, benefit_lines, latest_report
from run import run_episode
from dragonfly import DragonflyAgent


class Fake:
    info = {"provider": "fake", "model": "m"}

    def __init__(self):
        self.go = threading.Event()
        self.go.set()

    def complete(self, messages):
        self.go.wait(5)
        return "ANSWER: 0.5"


def play(demo, ticks=500):
    for _ in range(ticks):
        demo.tick()
        for panel in demo.panels:
            if panel.thread and demo.provider.go.is_set():
                panel.thread.join()


def llm_panel(demo):
    return demo.panels[1]


def test_turn_based_waits_and_real_time_does_not(tmp_path):
    demo = Demo(provider=Fake(), log_path=tmp_path / "log.jsonl")
    demo.provider.go.clear()
    for _ in range(3):
        demo.tick()
    assert [p.arena.t for p in demo.panels] == [0, 0, 0]
    demo.key(pygame.K_t)
    for _ in range(3):
        demo.tick()
    assert [p.arena.t for p in demo.panels] == [3, 3, 3]
    assert llm_panel(demo).held == 0.0
    demo.provider.go.set()
    llm_panel(demo).thread.join()
    demo.tick()
    assert llm_panel(demo).held == 0.5 and llm_panel(demo).agent.step == 4


@pytest.mark.parametrize("seconds, late", [(0.0, 0), (0.12, 2)])
def test_real_time_lateness_is_whole_steps_as_in_run(tmp_path, seconds, late):
    class Slow(Fake):
        def complete(self, messages):
            time.sleep(seconds)
            return "ANSWER: 0.5"

    demo = Demo(provider=Slow(), log_path=tmp_path / "log.jsonl")
    demo.key(pygame.K_t)
    held = []
    for _ in range(late + 1):
        demo.tick()
        held.append(llm_panel(demo).held)
    assert held == [0.0] * late + [0.5]


def test_dragonfly_matches_the_headless_run_and_is_scored(tmp_path):
    demo = Demo(seed=1, provider=Fake(), log_path=tmp_path / "log.jsonl")
    play(demo)
    captured, steps, _ = run_episode(DragonflyAgent(), 1, 1)
    arena = demo.panels[0].arena
    assert (arena.captured, arena.t) == (captured, steps)
    assert demo.board["dragonfly", 1, 1][0] == captured


def test_replay_is_marked(tmp_path):
    demo = Demo(provider=Fake(), log_path=tmp_path / "log.jsonl")
    play(demo)
    assert not llm_panel(demo).replayed
    demo.key(pygame.K_l)
    play(demo)
    assert llm_panel(demo).replayed
    llm_panel(demo).agent.records[-1]["cached"] = False  # a live call after replayed ones
    assert llm_panel(demo).replayed
    assert ("llm, turn-based, replay", 1, 0) in demo.board


def test_keys(tmp_path):
    demo = Demo(provider=Fake(), log_path=tmp_path / "log.jsonl")
    demo.key(pygame.K_LEFTBRACKET)
    assert demo.seed == 199
    assert [p.kind for p in demo.panels] == ["dragonfly", "llm", "kalman"]
    demo.key(pygame.K_k)
    assert [p.kind for p in demo.panels] == ["dragonfly", "llm"]
    demo.key(pygame.K_a)
    assert not demo.panels[0].agent.map.enabled
    demo.key(pygame.K_m)
    demo.tick(1.0)
    assert [p.kind for p in demo.panels] == ["you"] and demo.panels[0].held == 1.0


def test_report_is_read(tmp_path):
    folder = tmp_path / "20260101-000000"
    folder.mkdir()
    (folder / "REPORT.md").write_text(
        "# DEVELOPMENT-SEED evaluation\n\n## Verdict: x\n\n| scenario | d | verdict |\n|---|---|---|\n"
        "| 5 Similar | -54.5 [-61, -47] | FAIL (worse) |\n\n## Ablations\n\n"
        "| no gain | +0.0 [+0.0, +0.0] | +1.5 [-4.5, +7.5] |\n| no wta | +0.0 [+0.0, +0.0] | +17.0 [+12.0, +22.5] |\n\n## Where we lose\n\n- one\n\n"
        "## Capture rate, all seeds (0-199)\n\n| agent | 1 |\n|---|---|\n| dragonfly | 35.5% |\n",
        encoding="utf-8")
    report = latest_report(tmp_path)
    assert report["groups"]["all seeds"] == (200, {"dragonfly": ["35.5%"]})
    assert report["verdicts"][5] == ("-54.5 [-61, -47]", "FAIL (worse)")
    assert report["losses"] == 1 and not report["test"]
    assert report["helps"] == {"gain": [], "wta": [2]}
    assert benefit_lines(report) == ["No measured capture benefit: gain map.",
                                     "Benefit on v1 development seeds: winner-takes-all only in S2."]
    assert latest_report(tmp_path / "none") is None
    hurt = report | {"hurts": {"units": [(3, "3.2")]}}
    assert benefit_lines(hurt)[-1] == "Reduced capture on v1 development seeds: direction units in S3 by 3.2 points."
    later = tmp_path / "v9-dev"  # a dev folder that sorts after the dated test run
    later.mkdir()
    (later / "REPORT.md").write_text("# DEVELOPMENT-SEED evaluation\n", encoding="utf-8")
    (folder / "REPORT.md").write_text("# TEST-SEED evaluation\n", encoding="utf-8")
    assert latest_report(tmp_path)["folder"] == folder.name
