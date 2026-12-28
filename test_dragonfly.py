import ast
import math
from pathlib import Path

import pytest

from arena import DT, PREY_SPEED, Observation
from dragonfly import DEFAULTS, PARTS, DragonflyAgent
from dragonfly.direction import DirectionUnits
from dragonfly.gain import GainMap
from dragonfly.select import Selector
from dragonfly.steer import Steering

P = DEFAULTS
STEP = PREY_SPEED * DT


def test_gain_is_raised_ahead_and_suppressed_far_away():
    gain = GainMap(P)
    assert gain.value((10, 10)) == 1
    gain.follow((50, 50), (1.0, 0.0))
    assert gain.value((50 + P["offset"], 50)) == pytest.approx(1.5)
    assert gain.value((52, 50)) > gain.value((48, 50))  # ahead beats behind
    assert gain.value((0, 0)) == pytest.approx(0.5)


def test_gain_coasts_forward_for_300_ms_then_expires():
    gain = GainMap(P)
    gain.follow((50, 50), (1.0, 0.0))
    for k in range(1, 7):  # 6 steps = 0.3 s
        assert gain.coast() == pytest.approx((50 + k * STEP, 50))
    assert gain.coast() is None and gain.value((0, 0)) == 1


def test_disabled_gain_is_flat_and_does_not_coast():
    gain = GainMap(P, enabled=False)
    gain.follow((50, 50), (1.0, 0.0))
    assert gain.value((0, 0)) == 1 and gain.coast() is None


def test_winner_survives_a_nearer_dot_that_appears_once():
    selector = Selector(P)
    for _ in range(30):
        winner = selector.update([(60.0, 50.0)], (50, 50), lambda _: 1.0)
    assert selector.update([(60.0, 50.0), (51.0, 50.0)], (50, 50), lambda _: 1.0) is winner


def test_resistance_to_switching():
    dots = [(60.0, 50.0), (40.0, 50.0)]
    for resist, switches in ((0.0, True), (1.0, False)):
        selector = Selector({**P, "resist": resist})
        for _ in range(30):
            selector.update(dots[:1], (50, 50), lambda _: 1.0)
        for _ in range(60):  # an equal, slightly stronger challenger
            winner = selector.update(dots, (49.5, 50), lambda _: 1.0)
        assert (winner.x == pytest.approx(40)) is switches


@pytest.mark.parametrize("angle", [0.0, 1.0, 2.5, -2.0])
def test_population_vector_points_along_the_motion(angle):
    units = DirectionUnits(P)
    for k in range(40):
        units.update((50 + STEP * k * math.cos(angle), 50 + STEP * k * math.sin(angle)))
    x, y = units.vector()
    assert math.atan2(y, x) == pytest.approx(angle, abs=0.05) and math.hypot(x, y) > 0.9


def test_forward_model_shifts_gaze_against_own_turn():
    steering = Steering(P)
    steering.gaze, steering.last_turn = 0.5, 1.0
    assert steering.predict() == pytest.approx(0.5 - 4 * DT)


@pytest.mark.parametrize("off", [(), *[(part,) for part in PARTS], PARTS])
def test_every_variant_steers_toward_a_dot(off):
    agent = DragonflyAgent({}, **{part: False for part in off})
    for k in range(20):
        turn = agent.act(Observation(50.0, 50.0, 0.0, ((60.0, 70.0),) if k % 7 else ()))
        assert -1 <= turn <= 1
    assert turn > 0


def test_reset_drops_memory():
    agent = DragonflyAgent({})
    empty = Observation(10.0, 50.0, math.pi / 2, ())
    fresh = agent.act(empty)
    for _ in range(10):
        agent.act(Observation(50.0, 50.0, 0.0, ((60.0, 70.0),)))
    agent.reset(0)
    assert agent.act(empty) == fresh


def test_uses_no_baseline_code():
    for path in Path(__file__).with_name("dragonfly").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [getattr(node, "module", None) or "", *(a.name for a in node.names)]
                assert not any(n.split(".")[0] in ("baselines", "tune") for n in names), path
