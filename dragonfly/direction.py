"""Part 3: sixteen direction-tuned units; their population vector is the target's motion direction."""

import math

import numpy as np

from arena import PREY_SPEED

UNITS = 16
PREFERRED = np.array([(math.cos(a), math.sin(a)) for a in (math.tau * k / UNITS for k in range(UNITS))])


class DirectionUnits:
    def __init__(self, params, enabled=True):
        self.p, self.enabled = params, enabled
        self.reset()

    def reset(self):
        self.history, self.rates = [], np.zeros(UNITS)

    def update(self, position):
        """Feed one target position; units respond to its movement over the last few steps."""
        if not self.enabled:
            return
        self.history = [*self.history, position][-(self.p["lag"] + 1) :]
        if len(self.history) > 1:
            steps = (len(self.history) - 1) * PREY_SPEED * self.p["dt"]
            velocity = np.subtract(position, self.history[0]) / steps  # 1 = prey speed
            drive = np.maximum(PREFERRED @ velocity, 0)  # half-wave rectified cosine tuning
            self.rates += (1 - self.p["unit_decay"]) * (drive - self.rates)

    def vector(self):
        """Population vector, length at most 1. (0, 0) with no evidence or switched off."""
        x, y = self.rates @ PREFERRED / (UNITS / 4)  # UNITS / 4 undoes the sum over tuning curves
        length = max(1.0, math.hypot(x, y))
        return float(x / length), float(y / length)
