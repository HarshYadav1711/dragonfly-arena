"""The controller interface and the random controller."""

from typing import Protocol

import numpy as np

from arena import Observation


class Agent(Protocol):
    def reset(self, seed: int) -> None:
        """Start an episode. Drop all memory of earlier ones."""

    def act(self, observation: Observation) -> float:
        """Return turn in [-1, 1], positive is counterclockwise."""


class RandomAgent:
    def reset(self, seed):
        self.rng = np.random.default_rng(seed)

    def act(self, observation):
        return float(self.rng.uniform(-1, 1))
