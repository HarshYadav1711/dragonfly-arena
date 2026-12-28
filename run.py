"""Headless runs: python run.py [--episodes N] [--seed-start S]"""

import argparse
import time

import numpy as np

from arena import SCENARIOS, Arena
from controllers import RandomAgent


def agent_seed(scenario, seed):
    # Not the episode seed itself: with that a controller could rebuild the world.
    return int(np.random.default_rng([seed, scenario, 3]).integers(2**63))


def run_episode(agent, scenario, seed):
    """Return (captured, steps, trajectory)."""
    arena = Arena(scenario, seed)
    agent.reset(agent_seed(scenario, seed))
    trajectory = []
    while True:
        trajectory.append(
            (tuple(arena.hunter.tolist()), arena.heading, tuple(map(tuple, arena.pos.tolist())), arena.obs)
        )
        if arena.done:
            return arena.captured, arena.t, trajectory
        arena.step(agent.act(arena.obs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episodes", type=int, default=20, help="episodes per scenario")
    parser.add_argument("--seed-start", type=int, default=0, help="development seeds are 0-199")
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
        results = [run_episode(agent, scenario, seed)[:2] for seed in seeds]
        captures = sum(c for c, _ in results)
        total += len(results)
        print(f"{scenario} {name:<26}{len(results):>9}{captures:>9}{np.mean([s for _, s in results]):>12.1f}")
    print(f"{total} episodes in {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
