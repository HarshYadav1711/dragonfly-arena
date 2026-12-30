"""Three classical baselines: simple chase, proportional navigation, Kalman intercept.

They see only the Observation plus the known constants (arena size, speeds, turn rate).
Parameters come from baselines_v2r2.json (retune_v2.py); use("v1") selects baselines.json (tune.py).
"""

import json
import math
from pathlib import Path

from arena import DT, HUNTER_SPEED, HUNTER_TURN, PREY_SPEED, SIZE

def paths(version):
    """(20 Hz, 2 Hz) parameter files of "v1" or "v2r2"."""
    suffix = "" if version == "v1" else f"_{version}"
    here = Path(__file__).parent
    return here / f"baselines{suffix}.json", here / f"baselines{suffix}_2hz.json"


def use(version):
    """Which files the controllers built from now on load their parameters from."""
    global VERSION, CONFIG, CONFIG_2HZ
    VERSION, (CONFIG, CONFIG_2HZ) = version, paths(version)


use("v2r2")  # the final tuning round; v1 is still selectable

TRACKER_DEFAULTS = dict(
    q=20.0, r=1.0, gate=9.0, confirm=3, max_coast=20, speed_snap=0.5,
    visit=1.5, flee_radius=18.0, flee_weight=20.0, stick=5.0,
)


def _params(name, defaults, given, period):
    if given is None:
        config = CONFIG if period == 1 else CONFIG_2HZ
        given = json.loads(config.read_text())["params"][name] if config.exists() else {}
    return {**defaults, **given}


def _fold(value, velocity):
    """Reflect a coordinate off the arena walls."""
    value %= 2 * SIZE
    return (2 * SIZE - value, -velocity) if value > SIZE else (value, velocity)


class Track:
    """Constant-velocity Kalman filter. x and y share one 2x2 covariance (isotropic noise)."""

    def __init__(self, x, y, r, period=1):
        self.dt = DT * period  # time between observations
        self.x, self.y, self.vx, self.vy = x, y, 0.0, 0.0
        self.pp, self.pv, self.vv = r * r, 0.0, PREY_SPEED**2
        self.hits, self.misses, self.confirmed = 1, 0, False
        self.fleeing, self.visited = 0.0, False

    def predict(self, q):
        dt = self.dt
        self.x, self.vx = _fold(self.x + self.vx * dt, self.vx)
        self.y, self.vy = _fold(self.y + self.vy * dt, self.vy)
        self.pp += dt * (2 * self.pv + dt * self.vv) + q * dt**3 / 3
        self.pv += dt * self.vv + q * dt**2 / 2
        self.vv += q * dt

    def update(self, dot, r, speed_snap):
        s = self.pp + r * r
        kp, kv = self.pp / s, self.pv / s
        ex, ey = dot[0] - self.x, dot[1] - self.y
        self.x, self.y = self.x + kp * ex, self.y + kp * ey
        self.vx, self.vy = self.vx + kv * ex, self.vy + kv * ey
        self.vv -= kv * self.pv
        self.pv *= 1 - kp
        self.pp *= 1 - kp
        self.hits += 1
        self.misses = 0
        speed = math.hypot(self.vx, self.vy)
        if self.confirmed and speed > 1:  # pull toward the known prey speed
            scale = 1 + speed_snap * (PREY_SPEED / speed - 1)
            self.vx, self.vy = self.vx * scale, self.vy * scale


class Tracker:
    """Gated nearest-neighbour multi-target tracking, plus a choice of which track is the prey."""

    def __init__(self, params, period=1):
        self.p, self.period = params, period
        self.tracks, self.current = [], None

    def update(self, dots, hunter):
        p = self.p
        for track in self.tracks:
            track.predict(p["q"])

        pairs = []
        for i, track in enumerate(self.tracks):
            s = track.pp + p["r"] ** 2
            for j, (x, y) in enumerate(dots):
                d2 = ((x - track.x) ** 2 + (y - track.y) ** 2) / s
                if d2 <= p["gate"]:
                    # Confirmed tracks claim first; log(s) stops vague tracks looking "near".
                    pairs.append((not track.confirmed, d2 + 2 * math.log(s), i, j))
        pairs.sort()
        used_tracks, used_dots = set(), set()
        for _, _, i, j in pairs:
            if i not in used_tracks and j not in used_dots:
                used_tracks.add(i)
                used_dots.add(j)
                track = self.tracks[i]
                track.update(dots[j], p["r"], p["speed_snap"])
                track.confirmed = track.confirmed or track.hits >= p["confirm"]

        for i, track in enumerate(self.tracks):
            if i not in used_tracks:
                track.misses += 1
        self.tracks = [t for t in self.tracks if t.misses <= (p["max_coast"] if t.confirmed else 1)]
        self.tracks += [Track(x, y, p["r"], self.period) for j, (x, y) in enumerate(dots) if j not in used_dots]

        for track in self.tracks:
            if not track.confirmed:
                continue
            away_x, away_y = track.x - hunter[0], track.y - hunter[1]
            distance = math.hypot(away_x, away_y)
            if distance < p["visit"]:
                track.visited = True  # reached it and the episode goes on: not the prey
            speed = math.hypot(track.vx, track.vy)
            if distance < p["flee_radius"] and distance > 0 and speed > 1:
                heading_away = (track.vx * away_x + track.vy * away_y) / (speed * distance)
                track.fleeing += min(1.0, 0.05 * self.period) * (heading_away - track.fleeing)

    def target(self, hunter):
        """The track most likely to be the prey, or None."""
        p = self.p

        def cost(t):
            return (
                math.hypot(t.x - hunter[0], t.y - hunter[1])
                - p["flee_weight"] * t.fleeing
                - p["stick"] * (t is self.current)
                + 0.5 * t.misses * self.period
                + 1000 * t.visited
            )

        pool = [t for t in self.tracks if t.confirmed]
        if not pool and self.tracks:
            most = max(t.hits for t in self.tracks)
            pool = [t for t in self.tracks if t.hits == most]
        self.current = min(pool, key=cost) if pool else None
        return self.current


def intercept_point(hunter, position, velocity, lead):
    """Where a constant-velocity target (bouncing off walls) is when the hunter can get there."""
    t = 0.0
    for _ in range(15):
        x, _ = _fold(position[0] + velocity[0] * t * lead, 0)
        y, _ = _fold(position[1] + velocity[1] * t * lead, 0)
        t = math.hypot(x - hunter[0], y - hunter[1]) / HUNTER_SPEED
    return x, y


def _bearing_error(obs, point):
    return math.remainder(math.atan2(point[1] - obs.y, point[0] - obs.x) - obs.heading, math.tau)


def _clip(value):
    return max(-1.0, min(1.0, value))


def _search(obs, period=1):
    """Nothing to chase: go to the middle, then circle. Holding 0 can pin the hunter to a wall."""
    centre = (SIZE / 2, SIZE / 2)
    if math.dist((obs.x, obs.y), centre) < 15:
        return 0.5
    return _clip(min(3, 1 / (HUNTER_TURN * DT * period)) * _bearing_error(obs, centre))


class ChaseAgent:
    """Turn toward the dot nearest to the last tracked position."""

    DEFAULTS = dict(gate=5.0, grow=0.5, max_coast=10, gain=4.0)

    def __init__(self, params=None, period=1):
        self.period = period
        self.p = _params("chase", self.DEFAULTS, params, period)
        self.reset(0)

    def reset(self, seed):
        self.last, self.misses = None, 0

    def act(self, obs):
        ref = self.last or (obs.x, obs.y)
        dot = min(obs.dots, key=lambda d: math.dist(d, ref), default=None)
        reach = self.p["gate"] + self.p["grow"] * self.misses
        if dot and (self.last is None or math.dist(dot, ref) <= reach):
            self.last, self.misses = dot, 0
        else:
            self.misses += 1
            if self.misses > self.p["max_coast"]:
                self.last = None
        if self.last is None:
            return _search(obs, self.period)
        return _clip(self.p["gain"] * _bearing_error(obs, self.last))


class PursuitAgent:
    """SPEC.md pure pursuit: turn toward the nearest dot, hold 0 without one. No parameters."""

    def __init__(self, period=1):
        self.period = period

    def reset(self, seed):
        pass

    def act(self, obs):
        dot = min(obs.dots, key=lambda d: math.dist(d, (obs.x, obs.y)), default=None)
        # Full turn until the bearing is within one step's reach, so it never overshoots.
        return 0.0 if dot is None else _clip(_bearing_error(obs, dot) / (HUNTER_TURN * DT * self.period))


class _TrackingAgent:
    def __init__(self, params=None, period=1):
        self.period = period
        self.p = _params(self.name, {**TRACKER_DEFAULTS, **self.DEFAULTS}, params, period)
        self.reset(0)

    def reset(self, seed):
        self.tracker = Tracker(self.p, self.period)

    def act(self, obs):
        self.tracker.update(obs.dots, (obs.x, obs.y))
        target = self.tracker.target((obs.x, obs.y))
        return _search(obs, self.period) if target is None else _clip(self.steer(obs, target))


class PNAgent(_TrackingAgent):
    """Turn rate = N x line-of-sight rate, plus a pursuit term so it also works off-course."""

    name = "pn"
    DEFAULTS = dict(n=3.0, gain=2.0)

    def steer(self, obs, target):
        rx, ry = target.x - obs.x, target.y - obs.y
        vx = target.vx - HUNTER_SPEED * math.cos(obs.heading)
        vy = target.vy - HUNTER_SPEED * math.sin(obs.heading)
        los_rate = (rx * vy - ry * vx) / max(rx * rx + ry * ry, 1.0)
        error = _bearing_error(obs, (target.x, target.y))
        return (self.p["n"] * los_rate + self.p["gain"] * error) / HUNTER_TURN


class KalmanAgent(_TrackingAgent):
    """Steer to the predicted intercept point."""

    name = "kalman"
    DEFAULTS = dict(lead=0.7, gain=4.0)

    def steer(self, obs, target):
        aim = intercept_point((obs.x, obs.y), (target.x, target.y), (target.vx, target.vy), self.p["lead"])
        return self.p["gain"] * _bearing_error(obs, aim)


CONTROLLERS = {"chase": ChaseAgent, "pn": PNAgent, "kalman": KalmanAgent}
