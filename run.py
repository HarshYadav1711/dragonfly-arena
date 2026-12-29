"""Headless runs: python run.py [--episodes N] [--seed-start S] [--realtime]"""

import argparse
import time

import numpy as np

from arena import DT, SCENARIOS, Arena
from controllers import RandomAgent


def agent_seed(scenario, seed):
    # Not the episode seed itself: with that a controller could rebuild the world.
    return int(np.random.default_rng([seed, scenario, 3]).integers(2**63))


class Held:
    """A controller that observes and acts only every `period` steps, holding its turn between."""

    def __init__(self, agent, period):
        self.agent, self.period = agent, period

    def reset(self, seed):
        self.agent.reset(seed)
        self.step, self.turn = 0, 0.0

    def act(self, observation):
        if self.step % self.period == 0:
            self.turn = self.agent.act(observation)
        self.step += 1
        return self.turn


def run_episode(agent, scenario, seed, realtime=False, clock=time.perf_counter):
    """Return (captured, steps, trajectory).

    Turn-based: the world waits for act(). Real-time: every whole step that act() took
    passes with the previous action before the new one applies. Same rule for all agents.
    """
    if realtime and hasattr(agent, "use_cache"):
        agent.use_cache = False  # a replayed reply has no real delay
    arena = Arena(scenario, seed)
    agent.reset(agent_seed(scenario, seed))
    trajectory = []
    held, reply, wait = 0.0, 0.0, None  # wait: ticks until the pending reply applies
    while True:
        trajectory.append(
            (tuple(arena.hunter.tolist()), arena.heading, tuple(map(tuple, arena.pos.tolist())), arena.obs)
        )
        if arena.done:
            return arena.captured, arena.t, trajectory
        if wait is None:
            start = clock()
            reply = agent.act(arena.obs)
            wait = int((clock() - start) / DT) if realtime else 0
            # shortcut: agents without skip() assume one tick per call; add it if one is ever this slow
            if wait and hasattr(agent, "skip"):
                agent.skip(wait)
        if wait:
            wait -= 1
        else:
            held, wait = reply, None
        arena.step(held)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episodes", type=int, default=20, help="episodes per scenario")
    parser.add_argument("--seed-start", type=int, default=0, help="development seeds are 0-199")
    parser.add_argument("--realtime", action="store_true", help="the world keeps moving while act() runs")
    args = parser.parse_args()
    seeds = range(args.seed_start, args.seed_start + args.episodes)
    if args.episodes < 1 or seeds[0] < 0 or seeds[-1] > 199:
        parser.error("seeds must stay within the development range 0-199")

    agent = RandomAgent()
    total = 0
    start = time.perf_counter()
    print(f"controller: random, seeds {seeds[0]}-{seeds[-1]}")
    print(f"{'scenario':<28}{'episodes':>9}{'captures':>9}{'mean steps':>12}")
    for scenario, name in SCENARIOS.items():
        results = [run_episode(agent, scenario, seed, args.realtime)[:2] for seed in seeds]
        captures = sum(c for c, _ in results)
        total += len(results)
        print(f"{scenario} {name:<26}{len(results):>9}{captures:>9}{np.mean([s for _, s in results]):>12.1f}")
    print(f"{total} episodes in {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
