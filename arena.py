"""Headless simulation of the world in SPEC.md. Deterministic from (scenario, seed)."""

import math
from dataclasses import dataclass

import numpy as np

SIZE = 100.0
DT = 0.05
MAX_STEPS = 400
HUNTER_SPEED, HUNTER_TURN = 15.0, 4.0
PREY_SPEED, PREY_TURN = 10.5, 3.0
CAPTURE_RADIUS, FLEE_RADIUS = 2.0, 15.0
START_DISTANCE = 30.0
NOISE_SD = 1.0
BLOCK = 10  # steps: how long one dropout or jink lasts

# SPEC v2 difficulty ladder, fixed before any calibration run. Level 0 is the SPEC v1 world.
LEVELS = tuple(
    dict(noise_sd=NOISE_SD + 0.5 * k, dropout=round(0.07 * k, 2), jink=0.25 * k) for k in range(11)
)
V2 = {1: 7, 2: 6, 3: 6, 4: 1, 5: 1}  # scenario -> level, from calibration.json
SCENARIOS = {
    1: "Straight prey",
    2: "Turning prey",
    3: "Hidden behind obstacles",
    4: "False dots",
    5: "Similar moving dots",
}


@dataclass(frozen=True)
class Observation:
    """Everything a controller is given."""

    x: float
    y: float
    heading: float
    dots: tuple  # ((x, y), ...), noisy, shuffled every step


class Arena:
    """pos[0] / dirs[0] is the true prey; any further rows are decoys."""

    def __init__(self, scenario, seed, level=None):
        if scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario {scenario}")
        self.scenario, self.seed = scenario, seed
        layout, self._motion, self._noise = (
            np.random.default_rng([seed, scenario, stream]) for stream in range(3)
        )
        # Streams of their own, so level 0 reproduces v1. 3 is taken by run.agent_seed.
        self._drop, self._jink = (np.random.default_rng([seed, scenario, stream]) for stream in (4, 5))
        self.level = V2[scenario] if level is None else level
        self.world = LEVELS[self.level]

        self.obstacles = []
        while scenario == 3 and len(self.obstacles) < 5:
            r = layout.uniform(4, 8)
            x, y = layout.uniform(r, SIZE - r, 2)
            if all(math.dist((x, y), (x2, y2)) >= r + r2 for x2, y2, r2 in self.obstacles):
                self.obstacles.append((float(x), float(y), float(r)))

        self.hunter = self._free_point(layout)
        self.heading = float(layout.uniform(-math.pi, math.pi))
        # Decoys start like the prey, so start distance cannot tell them apart.
        n = 5 if scenario == 5 else 1
        self.pos = np.array([self._free_point(layout, away_from=self.hunter) for _ in range(n)])
        self.dirs = layout.uniform(-math.pi, math.pi, n)
        self._rates = np.zeros(n)
        self._timers = np.zeros(n)  # steps until the next turn-rate redraw

        self._hidden = np.zeros(n, bool)
        self._offset = 0.0

        self.t = 0
        self.captured = False
        self.obs = self.observe()

    @property
    def done(self):
        return self.captured or self.t >= MAX_STEPS

    def _free_point(self, rng, away_from=None):
        while True:
            p = rng.uniform(0, SIZE, 2)
            if any(math.dist(p, (x, y)) < r for x, y, r in self.obstacles):
                continue
            if away_from is None or math.dist(p, away_from) >= START_DISTANCE:
                return p

    def step(self, turn):
        if self.done:
            raise RuntimeError("episode is over")
        turn = float(turn)
        turn = max(-1.0, min(1.0, turn)) if math.isfinite(turn) else 0.0
        away = self.pos[0] - self.hunter  # prey reacts to where the hunter is before it moves

        # Drawn every step for every mover, so the draw count never depends on the hunter.
        rates = self._motion.uniform(-1.5, 1.5, len(self.dirs))
        durations = self._motion.uniform(1.0, 3.0, len(self.dirs))
        if self.scenario != 1:
            redraw = self._timers <= 0
            self._rates[redraw] = rates[redraw]
            self._timers[redraw] = durations[redraw] / DT
            self._timers -= 1
        turns = self._rates * DT
        jink = self._jink.uniform(-1, 1)
        if self.t % BLOCK == 0:
            self._offset = jink * self.world["jink"]
        if math.hypot(*away) <= FLEE_RADIUS:
            error = math.remainder(math.atan2(away[1], away[0]) + self._offset - self.dirs[0], math.tau)
            turns[0] = max(-PREY_TURN * DT, min(PREY_TURN * DT, error))
        self.dirs += turns

        self.heading = math.remainder(self.heading + turn * HUNTER_TURN * DT, math.tau)
        self.hunter += HUNTER_SPEED * DT * np.array([math.cos(self.heading), math.sin(self.heading)])
        np.clip(self.hunter, 0, SIZE, out=self.hunter)  # slide: drop the part into the wall
        for x, y, r in self.obstacles:
            normal = self.hunter - (x, y)
            d = math.hypot(*normal)
            if d < r:
                self.hunter[:] = (x, y) + normal * (r / d)

        for i in range(len(self.pos)):
            self._move_bouncing(i)

        self.t += 1
        self.captured = math.dist(self.hunter, self.pos[0]) <= CAPTURE_RADIUS
        self.obs = self.observe()
        return self.obs

    def _move_bouncing(self, i):
        p = self.pos[i]
        v = np.array([math.cos(self.dirs[i]), math.sin(self.dirs[i])])
        p += PREY_SPEED * DT * v
        for axis in (0, 1):
            if not 0 <= p[axis] <= SIZE:
                p[axis] = -p[axis] if p[axis] < 0 else 2 * SIZE - p[axis]
                v[axis] = -v[axis]
        for x, y, r in self.obstacles:
            normal = p - (x, y)
            d = math.hypot(*normal)
            if d < r:
                normal /= d
                p[:] = (x, y) + normal * r
                v -= 2 * min(0.0, v @ normal) * normal
        self.dirs[i] = math.atan2(v[1], v[0])

    def _occluded(self, p):
        a, b = self.hunter, p - self.hunter
        for x, y, r in self.obstacles:
            c = np.array([x, y]) - a
            along = max(0.0, min(1.0, float(c @ b) / max(float(b @ b), 1e-12)))
            if math.hypot(*(c - along * b)) < r - 1e-9:
                return True
        return False

    def observe(self):
        """Draw a fresh noisy observation. Advances the noise stream."""
        n = len(self.pos)
        n_false = 10 if self.scenario == 4 else 0
        sd = self.world["noise_sd"]
        noisy = self.pos + self._noise.normal(0, sd, (n, 2))
        false = self._noise.uniform(0, SIZE, (n_false, 2)) + self._noise.normal(0, sd, (n_false, 2))
        drop = self._drop.random(n)  # prey and decoys alike
        if self.t % BLOCK == 0:
            self._hidden = drop < self.world["dropout"]
        keys = self._noise.random(n + n_false)  # fixed count, even when dots are hidden
        dots = [(keys[i], noisy[i]) for i in range(n)
                if not (self._hidden[i] or self._occluded(self.pos[i]))]
        dots += list(zip(keys[n:], false))
        dots.sort(key=lambda kv: kv[0])
        return Observation(
            float(self.hunter[0]),
            float(self.hunter[1]),
            self.heading,
            tuple((float(d[0]), float(d[1])) for _, d in dots),
        )
