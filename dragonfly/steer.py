"""Part 4: steer on a gaze angle, kept up to date by a forward model of the agent's own turn.

The gaze angle is where the target is relative to the heading. The forward model
predicts how the last turn command shifted it; the observation corrects the rest.
Switched off: steer on the raw bearing of the selected position.
"""

import math

from arena import HUNTER_TURN


class Steering:
    def __init__(self, params, enabled=True):
        self.p, self.enabled = params, enabled
        self.reset()

    def reset(self):
        self.gaze, self.last_turn = None, 0.0

    def predict(self):
        """Where the gaze angle should be after the agent's own last turn."""
        return math.remainder(self.gaze - self.last_turn * HUNTER_TURN * self.p["dt"], math.tau)

    def turn(self, obs, position, direction):
        """Turn command toward position, leading it by the target's motion direction."""
        angle = math.atan2(position[1] - obs.y, position[0] - obs.x) - obs.heading
        angle = math.remainder(angle, math.tau)
        if self.enabled:
            if self.gaze is not None:
                predicted = self.predict()
                angle = predicted + self.p["gaze_alpha"] * math.remainder(angle - predicted, math.tau)
            self.gaze = angle = math.remainder(angle, math.tau)
        sight = obs.heading + angle
        across = direction[1] * math.cos(sight) - direction[0] * math.sin(sight)
        self.last_turn = max(-1.0, min(1.0, self.p["gain"] * (angle + self.p["lead"] * across)))
        return self.last_turn
