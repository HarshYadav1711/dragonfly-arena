"""Part 1: predictive gain. A map of sensitivity that leads the tracked target.

The map is a function evaluated where it is needed, not a stored grid.
"""

import math

from arena import PREY_SPEED, SIZE


class GainMap:
    def __init__(self, params, enabled=True):
        self.p, self.enabled = params, enabled
        self.clear()

    def clear(self):
        self.position, self.direction, self.coasted = None, (0.0, 0.0), 0

    def follow(self, position, direction):
        """The target is visible: put the map on it."""
        if self.enabled:
            self.position, self.direction, self.coasted = position, direction, 0

    def coast(self):
        """The target is gone: keep moving. Returns the new position, or None when expired."""
        if self.position is None or self.coasted >= self.p["coast_steps"]:
            self.clear()
            return None
        self.coasted += 1
        self.position = tuple(
            min(SIZE, max(0.0, x + v * PREY_SPEED * self.p["dt"])) for x, v in zip(self.position, self.direction)
        )
        return self.position

    def value(self, point):
        """Sensitivity at a point: 1 + boost at the focus, 1 - suppression far from it."""
        if self.position is None:
            return 1.0
        focus = (x + v * self.p["offset"] for x, v in zip(self.position, self.direction))
        d2 = sum((a - b) ** 2 for a, b in zip(point, focus))
        low = 1.0 - self.p["suppression"]
        return low + (1.0 + self.p["boost"] - low) * math.exp(-d2 / (2 * self.p["sigma"] ** 2))
