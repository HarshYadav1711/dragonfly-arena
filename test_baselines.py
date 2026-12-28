import math

import pytest

from arena import DT, PREY_SPEED, Observation
from baselines import CONTROLLERS, Tracker, intercept_point

PARAMS = dict(
    q=20.0, r=1.0, gate=9.0, confirm=3, max_coast=20, speed_snap=0.5,
    visit=1.5, flee_radius=18.0, flee_weight=20.0, stick=5.0,
)
FAR = (0.0, 0.0)  # a hunter too far away to affect track choice


def fly(tracker, start, velocity, steps, extra=()):
    """Feed noiseless dots of one straight mover; return its final position."""
    for k in range(steps):
        p = (start[0] + velocity[0] * DT * k, start[1] + velocity[1] * DT * k)
        tracker.update([p, *extra], FAR)
    return p


def test_track_is_confirmed_and_learns_velocity():
    tracker = Tracker(PARAMS)
    p = fly(tracker, (30, 50), (PREY_SPEED, 0), 30)
    track = tracker.target(FAR)
    assert math.dist((track.x, track.y), p) < 0.2
    assert track.vx == pytest.approx(PREY_SPEED, abs=0.5) and track.vy == pytest.approx(0, abs=0.5)


def test_association_takes_the_nearest_dot_inside_the_gate():
    tracker = Tracker(PARAMS)
    fly(tracker, (50, 50), (0, 0), 30)
    track = tracker.target(FAR)
    tracker.update([(52.0, 50.0), (50.3, 50.0)], FAR)
    assert tracker.target(FAR) is track
    assert 50.0 < track.x < 50.3 and track.misses == 0


def test_dot_outside_the_gate_is_not_associated():
    tracker = Tracker(PARAMS)
    fly(tracker, (50, 50), (0, 0), 30)
    track = tracker.target(FAR)
    tracker.update([(70.0, 70.0)], FAR)
    assert (track.x, track.y) == pytest.approx((50, 50)) and track.misses == 1
    assert tracker.target(FAR) is track  # a lone false dot does not take over


def test_two_crossing_tracks_keep_one_dot_each():
    tracker = Tracker(PARAMS)
    for k in range(40):
        tracker.update([(30 + 0.5 * k, 50.0), (30 + 0.5 * k, 56.0)], FAR)
    confirmed = sorted(t.y for t in tracker.tracks if t.confirmed)
    assert confirmed == pytest.approx([50, 56], abs=0.1)


def test_coasting_follows_constant_velocity():
    tracker = Tracker(PARAMS)
    p = fly(tracker, (30, 50), (PREY_SPEED, 0), 30)
    track = tracker.target(FAR)
    for _ in range(10):
        tracker.update([], FAR)
    assert tracker.target(FAR) is track and track.misses == 10
    assert track.x == pytest.approx(p[0] + 10 * PREY_SPEED * DT, abs=0.5)
    assert track.y == pytest.approx(50, abs=0.5)


def test_reacquires_the_same_track_after_a_gap():
    tracker = Tracker(PARAMS)
    p = fly(tracker, (30, 50), (PREY_SPEED, 0), 30)
    track = tracker.target(FAR)
    for _ in range(10):
        tracker.update([], FAR)
    tracker.update([(p[0] + 11 * PREY_SPEED * DT, 50.0)], FAR)
    assert tracker.target(FAR) is track and track.misses == 0


def test_coasting_bounces_off_walls():
    tracker = Tracker(PARAMS)
    fly(tracker, (85, 50), (PREY_SPEED, 0), 20)
    track = tracker.target(FAR)
    for _ in range(15):
        tracker.update([], FAR)
    assert track.x <= 100 and track.vx < 0


def test_track_is_dropped_after_max_coast():
    tracker = Tracker(PARAMS)
    fly(tracker, (50, 50), (0, 0), 30)
    for _ in range(PARAMS["max_coast"] + 1):
        tracker.update([], FAR)
    assert tracker.tracks == [] and tracker.target(FAR) is None


def test_a_track_the_hunter_reached_without_capture_is_abandoned():
    tracker = Tracker(PARAMS)
    for _ in range(30):
        tracker.update([(50.0, 50.0), (80.0, 80.0)], FAR)
    tracker.update([(50.0, 50.0), (80.0, 80.0)], (50.5, 50.0))
    assert tracker.target((50.5, 50.0)).x == pytest.approx(80)


def test_intercept_point_leads_the_target():
    x, y = intercept_point((0, 50), (30, 50), (0, PREY_SPEED), lead=1.0)
    t = (y - 50) / PREY_SPEED
    assert x == pytest.approx(30) and math.dist((0, 50), (x, y)) == pytest.approx(15 * t, abs=0.1)


@pytest.mark.parametrize("name", CONTROLLERS)
def test_controller_steers_toward_a_dot_and_stays_in_range(name):
    agent = CONTROLLERS[name]()
    agent.reset(0)
    for _ in range(10):
        turn = agent.act(Observation(50.0, 50.0, 0.0, ((60.0, 70.0),)))
        assert -1 <= turn <= 1
    assert turn > 0


@pytest.mark.parametrize("name", CONTROLLERS)
def test_reset_drops_memory(name):
    agent = CONTROLLERS[name]()
    seen = Observation(50.0, 50.0, 0.0, ((60.0, 70.0),))
    empty = Observation(10.0, 50.0, math.pi / 2, ())
    agent.reset(0)
    fresh = agent.act(empty)
    for _ in range(10):
        agent.act(seen)
    agent.reset(0)
    assert agent.act(empty) == fresh
