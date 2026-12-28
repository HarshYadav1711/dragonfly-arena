"""Pygame viewer: python render.py [--seed S]. Space pause, R reset, 1-5 scenario.

draw() only reads the arena. The view shows true positions for the viewer;
the controller still gets only the observation.
"""

import argparse

import pygame

from arena import CAPTURE_RADIUS, DT, SCENARIOS, SIZE as WORLD, Arena
from controllers import RandomAgent
from run import agent_seed

SIZE = 800
SCALE = SIZE / WORLD


def _px(p):
    return (p[0] * SCALE, SIZE - p[1] * SCALE)  # world y points up


def draw(screen, arena, paused):
    screen.fill((18, 18, 24))
    for x, y, r in arena.obstacles:
        pygame.draw.circle(screen, (80, 80, 92), _px((x, y)), r * SCALE)
    for i, p in enumerate(arena.pos):
        pygame.draw.circle(screen, (90, 220, 120) if i == 0 else (210, 150, 70), _px(p), 6)
    for dot in arena.obs.dots:  # what the controller sees
        pygame.draw.circle(screen, (235, 235, 235), _px(dot), 3)
    hunter = pygame.math.Vector2(_px(arena.hunter))
    nose = pygame.math.Vector2(18, 0).rotate_rad(-arena.heading)
    pygame.draw.circle(screen, (90, 160, 255), hunter, CAPTURE_RADIUS * SCALE, 2)
    pygame.draw.line(screen, (90, 160, 255), hunter, hunter + nose, 3)

    status = "CAPTURED" if arena.captured else "MISS" if arena.done else "PAUSED" if paused else ""
    font = pygame.font.Font(None, 24)
    lines = (
        f"{arena.scenario} {SCENARIOS[arena.scenario]} | seed {arena.seed} | {arena.t * DT:.2f} s {status}",
        "random controller | green prey, orange decoys, white observed dots",
        "space pause, R reset, 1-5 scenario",
    )
    for i, line in enumerate(lines):
        screen.blit(font.render(line, True, (220, 220, 220)), (8, 8 + 20 * i))


class View:
    """Owns the running episode; keys and ticks change it, draw() does not."""

    def __init__(self, seed=0, scenario=1):
        self.seed, self.paused, self.agent = seed, False, RandomAgent()
        self.load(scenario)

    def load(self, scenario):
        self.arena = Arena(scenario, self.seed)
        self.agent.reset(agent_seed(scenario, self.seed))

    def key(self, key):
        if key == pygame.K_SPACE:
            self.paused = not self.paused
        elif key == pygame.K_r:
            self.load(self.arena.scenario)
        elif pygame.K_1 <= key <= pygame.K_5:
            self.load(key - pygame.K_0)

    def tick(self):
        if not self.paused and not self.arena.done:
            self.arena.step(self.agent.act(self.arena.obs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="development seeds are 0-199")
    args = parser.parse_args()
    if not 0 <= args.seed <= 199:
        parser.error("seed must be in the development range 0-199")

    pygame.init()
    screen = pygame.display.set_mode((SIZE, SIZE))
    pygame.display.set_caption("dragonfly-arena")
    clock = pygame.time.Clock()
    view = View(args.seed)
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                view.key(event.key)
        view.tick()
        draw(screen, view.arena, view.paused)
        pygame.display.flip()
        clock.tick(round(1 / DT))


if __name__ == "__main__":
    main()
