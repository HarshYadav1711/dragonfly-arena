import numpy as np
import pytest

pytest.importorskip("scipy")
import fit_flies as ff


def test_rates_on_known_motion():
    t = np.arange(400) * ff.DT
    fly = 100 * np.c_[np.cos(3 * t), np.sin(3 * t), 0 * t]      # turns at 3 rad/s
    bead = fly + 50 * np.c_[np.cos(5 * t), np.sin(5 * t), 0 * t]  # sight line turns at 5 rad/s
    turn, los, rng, speed = ff.rates(fly, bead)
    assert np.allclose(turn[30:-30], [0, 0, 3], atol=1e-3)
    assert np.allclose(los[30:-30], [0, 0, 5], atol=1e-3)
    assert np.allclose(rng, 50)
    assert np.allclose(speed[30:-30], 300, atol=0.1)


def test_fit_recovers_gain_and_delay():
    g = np.random.default_rng(0)
    S = []
    for _ in range(6):
        los = np.cumsum(g.normal(size=(300, 3)), axis=0)
        turn = 2.5 * np.roll(los, 20, axis=0)
        speed = np.full(300, 500.0)
        speed[100:110], turn[100:110] = 1.0, 1e6  # near-still samples must be ignored
        S.append(ff.stats(turn, los, np.full(300, 100.0), speed))
    delay, gain, r2 = ff.evaluate_point(S)
    assert delay == 20 and gain == pytest.approx(2.5) and r2 == pytest.approx(1)
    held = ff.evaluate(S)[4]
    assert np.allclose(held, 0, atol=1e-6 * sum(s[2] for s in S))
