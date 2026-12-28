"""Part 2: winner-takes-all selection of one target.

Every recurring dot location holds an activity that builds up over time. Dots that
continue the location's recent path are primed. The current winner is kept unless
a challenger beats it by a margin. Switched off: the strongest dot of this step wins.
"""

import math

PRIME_SD = 1.5  # units; about the size of the observation noise
MIN_PATH = 4  # points before a path says anything about where it goes next


def fit(path, t):
    """Least-squares straight line through (t, x, y) points, evaluated at time t."""
    n = len(path)
    mt, mx, my = (sum(column) / n for column in zip(*path))
    spread = sum((s - mt) ** 2 for s, _, _ in path)
    if not spread:
        return mx, my
    vx = sum((s - mt) * (x - mx) for s, x, _ in path) / spread
    vy = sum((s - mt) * (y - my) for s, _, y in path) / spread
    return mx + vx * (t - mt), my + vy * (t - mt)


class Candidate:
    def __init__(self, t, dot):
        self.path = [(t, *dot)]
        self.x, self.y = dot
        self.activity, self.misses = 0.0, 0


class Selector:
    def __init__(self, params, enabled=True):
        self.p, self.enabled = params, enabled
        self.reset()

    def reset(self):
        self.t, self.candidates, self.winner = 0, [], None

    def update(self, dots, hunter, gain):
        """Return the selected Candidate, or None. gain(point) is the sensitivity map."""
        self.t += 1

        def salience(dot):  # nearer is stronger
            return math.exp(-math.dist(dot, hunter) / self.p["range"]) * gain(dot)

        if not self.enabled:
            dot = max(dots, key=salience, default=None)
            return None if dot is None else Candidate(self.t, dot)

        pairs = sorted(
            (math.dist(dot, (c.x, c.y)), i, j)
            for i, c in enumerate(self.candidates)
            for j, dot in enumerate(dots)
        )
        matched, used = {}, set()
        for distance, i, j in pairs:
            if distance <= self.p["match_radius"] and i not in matched and j not in used:
                matched[i] = j
                used.add(j)

        keep = 1 - self.p["decay"]
        for i, c in enumerate(self.candidates):
            if i not in matched:
                c.misses += 1
                c.activity *= self.p["decay"]
                continue
            dot = dots[matched[i]]
            drive = salience(dot)
            if len(c.path) >= MIN_PATH:
                error = math.dist(dot, fit(c.path, self.t))
                drive *= 1 + self.p["priming"] * math.exp(-(error**2) / (2 * PRIME_SD**2))
            c.path = [*c.path, (self.t, *dot)][-self.p["window"] :]
            c.x, c.y = fit(c.path, self.t) if len(c.path) >= MIN_PATH else dot
            c.activity += keep * (drive - c.activity)
            c.misses = 0

        for j, dot in enumerate(dots):
            if j not in used:
                c = Candidate(self.t, dot)
                c.activity = keep * salience(dot)
                self.candidates.append(c)
        self.candidates = [c for c in self.candidates if c.misses <= (self.p["max_miss"] if len(c.path) > 1 else 1)]

        if self.winner not in self.candidates:
            self.winner = None
        best = max(self.candidates, key=lambda c: c.activity, default=None)
        if self.winner is None or best.activity > self.winner.activity * (1 + self.p["resist"]):
            self.winner = best
        return self.winner
