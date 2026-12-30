"""Dragonfly-inspired controller. See MODEL.md for what is published and what is ours.

Four parts, each switchable off: DragonflyAgent(gain=False) etc. It uses only the
Observation and the known constants, and nothing from baselines.py.
"""

import json
import math
from pathlib import Path

from arena import DT, HUNTER_TURN, SIZE

from .direction import DirectionUnits
from .gain import GainMap
from .select import Selector
from .steer import Steering

def paths(version):
    """(20 Hz, 2 Hz) parameter files of "v1" or "v2r2"."""
    suffix = "" if version == "v1" else f"_{version}"
    here = Path(__file__).parent
    return here / f"params{suffix}.json", here / f"params{suffix}_2hz.json"


def use(version):
    """Which files the controllers built from now on load their parameters from."""
    global VERSION, CONFIG, CONFIG_2HZ
    VERSION, (CONFIG, CONFIG_2HZ) = version, paths(version)


use("v2r2")  # the final tuning round; v1 is still selectable
PARTS = ("gain", "wta", "units", "gaze")
DEFAULTS = dict(
    boost=0.5, suppression=0.5, sigma=5.0, offset=1.0, coast_steps=6,  # gain map
    range=30.0, match_radius=4.0, decay=0.9, priming=0.5, resist=0.3, window=8, max_miss=20,  # selection
    prime_sd=1.5,  # selection: how close to the path a dot must be to be primed, units
    lag=6, unit_decay=0.8,  # direction units
    gain=4.0, lead=0.7, gaze_alpha=0.6,  # steering
    dt=DT,  # time between observations; not tuned
)


class DragonflyAgent:
    def __init__(self, params=None, period=1, **parts):
        unknown = set(parts) - set(PARTS)
        if unknown:
            raise TypeError(f"unknown part {unknown}")
        if params is None:
            config = CONFIG if period == 1 else CONFIG_2HZ
            params = json.loads(config.read_text())["params"] if config.exists() else {}
        self.p = {**DEFAULTS, **params, "dt": DT * period}
        on = {part: parts.get(part, True) for part in PARTS}
        self.map = GainMap(self.p, on["gain"])
        self.selector = Selector(self.p, on["wta"])
        self.units = DirectionUnits(self.p, on["units"])
        self.steering = Steering(self.p, on["gaze"])
        self.reset(0)

    def reset(self, seed):
        for part in (self.selector, self.units, self.steering):
            part.reset()
        self.map.clear()
        self.target, self.position, self.unseen = None, None, 0

    def act(self, obs):
        target = self.selector.update(obs.dots, (obs.x, obs.y), self.map.value)
        if target is not None and target.misses == 0:
            self._see(target)
        else:
            self._lose(target)
        if self.position is None:
            return self._search(obs)
        return self.steering.turn(obs, self.position, self.units.vector())

    def _see(self, target):
        position = (target.x, target.y)
        if self.selector.enabled:
            switched = target is not self.target
        else:  # no identity without selection: a jump counts as a new target
            switched = self.position is None or math.dist(position, self.position) > self.p["match_radius"]
        if switched:
            self.units.reset()
            self.steering.gaze = None
        self.target, self.position, self.unseen = target, position, 0
        self.units.update(position)
        self.map.follow(position, self.units.vector())

    def _lose(self, target):
        """No sighting this step: follow the coasting map, else hold the last position."""
        self.unseen += 1
        if target is not self.target and target is not None:
            self.target, self.position = target, (target.x, target.y)
            self.units.reset()
            self.steering.gaze = None
            self.map.clear()
            return
        ahead = self.map.coast()
        if ahead is not None:
            self.position = ahead
            if self.target is not None:
                self.target.x, self.target.y = ahead  # so selection looks for it there
        elif self.unseen > self.p["max_miss"]:
            self.position = None

    def _search(self, obs):
        """Nothing to chase: go to the middle, then circle."""
        self.units.reset()
        self.steering.gaze = None
        turn = 0.5
        if math.dist((obs.x, obs.y), (SIZE / 2, SIZE / 2)) >= 15:
            angle = math.atan2(SIZE / 2 - obs.y, SIZE / 2 - obs.x) - obs.heading
            gain = min(3, 1 / (HUNTER_TURN * self.p["dt"]))
            turn = max(-1.0, min(1.0, gain * math.remainder(angle, math.tau)))
        self.steering.last_turn = turn
        return turn
