"""Live demo screen: python demo.py [--scenario N] [--seed S] [--params v2r2|v1]

The first screen is the simple one: left/right scenario, Space pause, R restart, D detailed view.
--seed picks the game in the detailed view; the simple screen always shows EXAMPLES.

Every panel runs its own arena from the same scenario and seed. The overlay is read
from the dragonfly-inspired agent's own state. draw() never advances anything.
"""

import argparse
import math
import re
import threading
import time
from pathlib import Path

import pygame

import baselines
import dragonfly
import gate
from arena import CAPTURE_RADIUS, DT, SCENARIOS, SIZE as WORLD, Arena
from baselines import KalmanAgent
from dragonfly import PARTS, DragonflyAgent
from dragonfly.direction import PREFERRED
from llm import LLMAgent, OllamaProvider
from run import agent_seed

ROOT = Path(__file__).parent
WIDTH, HEIGHT = 1564, 940
ABLATIONS = ("full", *(f"no {part}" for part in PARTS), "all off")
PART_NAMES = {"gain": "gain map", "wta": "winner-takes-all", "units": "direction units", "gaze": "gaze steering"}

# Theme: every colour and font of the screen is here.
BG, CARD, ARENA_BG, LINE = (13, 15, 20), (22, 26, 34), (10, 12, 16), (44, 50, 64)
TEXT, DIM = (226, 230, 238), (128, 138, 156)
HUNTER, PREY, DECOY, DOT = (86, 156, 255), (88, 214, 141), (222, 156, 74), (240, 240, 240)
TARGET, GAIN, SUPPRESS, WARN = (255, 92, 138), (255, 176, 46), (48, 66, 140), (255, 76, 76)
OBSTACLE = (62, 68, 84)
FONT = "segoeui,arial"

# The simple screen. Example games are development seeds: of the games with the most common
# pair of outcomes (ours, Kalman) over seeds 0-199 with v2r2, the one of median length.
EXAMPLES = {1: 84, 2: 121, 3: 132, 4: 14, 5: 101}
TEST_RESULTS = ROOT / "results" / "20261230-154840"  # the numbers on the simple screen
PLAIN = {1: "The prey runs in a straight line", 2: "The prey twists and turns",
         3: "The prey can hide behind obstacles", 4: "Fake targets flash all around",
         5: "Look-alike fake targets move with the prey"}
BRIGHT, MUTED = (255, 255, 255), (184, 194, 210)
GOOD, UNSURE, BAD = (88, 214, 141), (255, 200, 60), (255, 96, 96)
SIDE, TOP, LEFTS = 520, 172, (170, 874)  # the two large arenas


def plain_verdict(verdict):
    """The report's PASS / FAIL wording in plain words, about our controller."""
    if verdict.startswith("PASS"):
        return "Better", GOOD
    return ("Worse", BAD) if "worse" in verdict else ("Not clearly better", UNSURE)


def latest_report(results=ROOT / "results"):
    """What the newest results/*/REPORT.md says, a test-seed report before any dev one, or None."""
    reports = sorted(results.glob("*/REPORT.md"), key=lambda path: (
        path.read_text(encoding="utf-8").startswith("# TEST-SEED"), path.parent.name))
    return read_report(reports[-1]) if reports else None


def read_report(path):
    text = path.read_text(encoding="utf-8")
    out = {"folder": path.parent.name, "test": text.startswith("# TEST-SEED"),
           "v2": "SPEC v2 world" in text,
           "groups": {}, "verdicts": {}, "helps": {}, "hurts": {}, "losses": 0}
    section = None
    for line in text.splitlines():
        if line.startswith("## "):
            section = line
            group = re.match(r"## Capture rate, (all seeds|LLM subset).*\((\d+)-(\d+)\)", line)
            if group:
                out["groups"][group[1]] = (int(group[3]) - int(group[2]) + 1, {})
                section = group[1]
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if section in out["groups"] and line.startswith("|") and cells[-1].endswith("%"):
            out["groups"][section][1][cells[0]] = cells[1:]
        elif section and section.startswith("## Verdict") and line[:3] in ("| 1", "| 2", "| 3", "| 4", "| 5"):
            out["verdicts"][int(cells[0][0])] = (cells[1], cells[2])
        elif section == "## Ablations" and line.startswith("| no "):
            lows = [re.search(r"\[([+-][\d.]+)", c) for c in cells[1:]]
            out["helps"][cells[0][3:]] = [s for s, low in enumerate(lows, 1) if low and float(low[1]) > 0]
            found = [re.search(r"([+-][\d.]+) \[[^,]+, ([+-][\d.]+)\]", c) for c in cells[1:]]
            out["hurts"][cells[0][3:]] = [(s, f[1].lstrip("-")) for s, f in enumerate(found, 1) if f and float(f[2]) < 0]
        elif section == "## Where we lose" and line.startswith("- "):
            out["losses"] += 1
    return out


def benefit_lines(report):
    """What the report's ablations say about each part the screen draws."""
    helps = report["helps"] if report else {}
    if not helps:
        return ["No ablation results found: no part has a measured benefit."]
    seeds = "test seeds" if report["test"] else "development seeds"
    if not report["v2"]:
        seeds = f"v1 {seeds}"
    none = [PART_NAMES.get(part, part) for part, where in helps.items() if not where]
    some = [f"{PART_NAMES.get(part, part)} only in {', '.join(f'S{s}' for s in where)}"
            for part, where in helps.items() if where]
    worse = [f"{PART_NAMES.get(part, part)} in {', '.join(f'S{s} by {points} points' for s, points in where)}"
             for part, where in report["hurts"].items() if where]
    return [f"No measured capture benefit: {', '.join(none) or 'none'}.",
            f"Benefit on {seeds}: {'; '.join(some) or 'none'}.",
            *([f"Reduced capture on {seeds}: {'; '.join(worse)}."] if worse else [])]


class Panel:
    """One controller in its own arena. Only the LLM is slow enough to need a thread."""

    def __init__(self, kind, agent, scenario, seed):
        self.kind, self.agent = kind, agent
        self.arena = Arena(scenario, seed)
        self.held, self.reply, self.late = 0.0, 0.0, 0
        self.realtime, self.started, self.wait = False, 0.0, 0  # wait: whole steps the reply took
        self.thread, self.error, self.recorded = None, None, False
        self.asked = False  # one act() per step, however long the screen waits for the LLM
        if agent:
            agent.reset(agent_seed(scenario, seed))

    @property
    def waiting(self):
        return self.thread is not None and self.thread.is_alive()

    @property
    def replayed(self):
        return any(r["cached"] for r in getattr(self.agent, "records", ()))

    def request(self, realtime=False):
        """Ask for this step's action, in a thread when it means calling the model."""
        if self.arena.done or self.error or self.asked:
            return
        self.asked, self.realtime = True, realtime
        self.started, self.wait = time.perf_counter(), 0
        if isinstance(self.agent, LLMAgent) and self.agent.step >= self.agent.next_query:
            self.thread = threading.Thread(target=self._act, args=(self.arena.obs,), daemon=True)
            self.thread.start()
        else:
            self._act(self.arena.obs)

    def _act(self, obs):
        try:
            self.reply = self.agent.act(obs)
            if self.realtime:  # as run.py: whole steps, rounded down
                self.wait = int((time.perf_counter() - self.started) / DT)
        except Exception as error:  # shown on the panel; the others keep running
            self.error = f"{type(error).__name__}: {error}"

    def step(self):
        """One tick. While a reply is late the world moves on with the previous action."""
        if self.arena.done or self.error:
            return
        if self.realtime and self.waiting:  # late only once this whole step has passed
            self.thread.join(max(0.0, self.started + (self.late + 1) * DT - time.perf_counter()))
        if self.waiting or self.late < self.wait:
            self.late += 1
        else:
            if self.late:
                self.agent.skip(self.late)
            self.held, self.late, self.thread, self.asked = self.reply, 0, None, False
        self.arena.step(self.held)


class Demo:
    def __init__(self, seed=0, scenario=1, provider=None, log_path=None, detailed=False):
        self.seed, self.scenario = seed, scenario
        self.ablation, self.realtime, self.replay = 0, False, False
        self.manual, self.kalman, self.paused = False, True, False
        self.board = {}  # (who, scenario, seed) -> (captured, seconds); this session only
        self.report = latest_report()
        self.test_report = read_report(TEST_RESULTS / "REPORT.md")
        self.detailed, self.loading = detailed, False
        self.provider, self.llm_error = provider, None
        self.log_path = log_path
        self.fonts = {}
        self.load()

    def _load_model(self):
        try:
            provider = OllamaProvider()
            provider.warmup()
            self.provider = provider
        except Exception as error:
            self.llm_error = f"LLM unavailable ({type(error).__name__}: {error})"

    def _llm(self):
        kwargs = {"log_path": self.log_path} if self.log_path else {}
        # shortcut: no call cap, the model is local and free; cap it if a paid provider is added
        return LLMAgent(self.provider, max_calls=10**9, use_cache=self.replay and not self.realtime, **kwargs)

    def _dragonfly(self):
        name = ABLATIONS[self.ablation]
        off = PARTS if name == "all off" else (name[3:],) if name != "full" else ()
        return DragonflyAgent(**{part: False for part in off})

    def load(self):
        """Restart every panel from the current settings."""
        if not self.detailed:  # no LLM here: the model is not even loaded
            seed = EXAMPLES[self.scenario]
            self.panels = [Panel("dragonfly", DragonflyAgent(), self.scenario, seed),
                           Panel("kalman", KalmanAgent(), self.scenario, seed)]
            return
        if self.provider is None and not self.loading:
            self.loading = True
            threading.Thread(target=self._load_model, daemon=True).start()
        if self.manual:
            self.panels = [Panel("you", None, self.scenario, self.seed)]
            return
        self.panels = [Panel("dragonfly", self._dragonfly(), self.scenario, self.seed),
                       Panel("llm", self._llm() if self.provider else None, self.scenario, self.seed)]
        if self.kalman:
            self.panels.append(Panel("kalman", KalmanAgent(), self.scenario, self.seed))

    def key(self, key):
        if key == pygame.K_SPACE:
            self.paused = not self.paused
            return
        if key == pygame.K_d:
            self.detailed = not self.detailed
        elif not self.detailed:
            if key in (pygame.K_LEFT, pygame.K_RIGHT):
                self.scenario = (self.scenario - 1 + (1 if key == pygame.K_RIGHT else -1)) % len(SCENARIOS) + 1
            elif pygame.K_1 <= key <= pygame.K_5:
                self.scenario = key - pygame.K_0
            elif key != pygame.K_r:
                return
        elif pygame.K_1 <= key <= pygame.K_5:
            self.scenario = key - pygame.K_0
        elif key in (pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET):
            self.seed = (self.seed + (1 if key == pygame.K_RIGHTBRACKET else -1)) % 200  # development seeds only
        elif key == pygame.K_a:
            self.ablation = (self.ablation + 1) % len(ABLATIONS)
        elif key == pygame.K_t:
            self.realtime = not self.realtime
        elif key == pygame.K_l:
            self.replay = not self.replay
        elif key == pygame.K_m:
            self.manual = not self.manual
        elif key == pygame.K_k:
            self.kalman = not self.kalman
        elif key != pygame.K_r:
            return
        self.load()

    def who(self, panel):
        if panel.kind == "dragonfly" and self.ablation:
            return f"dragonfly, {ABLATIONS[self.ablation]}"
        if panel.kind == "llm":
            mode = "real-time" if self.realtime else "turn-based"
            return f"llm, {mode}{', replay' if panel.replayed else ''}"
        return panel.kind

    def tick(self, turn=0.0):
        """Advance one step. turn is the manual player's."""
        if self.paused:
            return
        llm = next((p for p in self.panels if p.kind == "llm"), None)
        if llm and llm.agent is None:
            if self.llm_error:
                llm.error = self.llm_error
            elif self.provider is None:
                return  # loading: nobody starts, so the panels stay in step
            else:
                llm.agent = self._llm()
                llm.agent.reset(agent_seed(self.scenario, self.seed))
        if self.manual:
            self.panels[0].reply = turn
        else:
            for panel in self.panels:
                panel.request(self.realtime and self.detailed)
            if not self.realtime and any(p.waiting for p in self.panels):
                return  # turn-based: the world waits for the model
        for panel in self.panels:
            panel.step()
            if self.detailed and panel.arena.done and not panel.recorded:
                panel.recorded = True
                self.board[self.who(panel), self.scenario, self.seed] = (
                    panel.arena.captured, panel.arena.t * DT)

    # ---- drawing ----

    def font(self, size, bold=False):
        if (size, bold) not in self.fonts:
            self.fonts[size, bold] = pygame.font.SysFont(FONT, size, bold)
        return self.fonts[size, bold]

    def text(self, screen, value, pos, colour=TEXT, size=15, bold=False, right=False):
        image = self.font(size, bold).render(str(value), True, colour)
        screen.blit(image, image.get_rect(topright=pos) if right else pos)
        return image.get_width()

    def badge(self, screen, value, centre, colour, size=22):
        image = self.font(size, True).render(value, True, BG)
        box = image.get_rect(center=centre)
        pygame.draw.rect(screen, colour, box.inflate(20, 8), border_radius=6)
        screen.blit(image, box)

    def words(self, screen, value, size, colour=BRIGHT, bold=False, **at):
        """Text placed by any rect anchor, e.g. midtop=(x, y). Returns where it landed."""
        image = self.font(size, bold).render(value, True, colour)
        return screen.blit(image, image.get_rect(**at))

    def _simple(self, screen):
        screen.fill((0, 0, 0))
        middle = WIDTH // 2
        self.words(screen, "Two hunters chase the same prey", 52, bold=True, midtop=(middle, 8))
        self.words(screen, PLAIN[self.scenario], 32, MUTED, midtop=(middle, 80))
        for panel, x, name in zip(self.panels, LEFTS, ("Ours (dragonfly-inspired)", "Standard (Kalman filter)")):
            self.words(screen, name, 29, bold=True, bottomleft=(x, TOP - 4))
            self.words(screen, "Example game", 22, MUTED, bottomright=(x + SIDE, TOP - 8))
            self._field(screen, panel.arena, pygame.Rect(x, TOP, SIDE, SIDE))
        self._legend(screen, TOP + SIDE + 30)
        self._stats(screen)
        if self.paused:
            self.badge(screen, "PAUSED", (middle, TOP + SIDE // 2), MUTED, 30)

    def _marker(self, screen, kind, at, heading=0.0):
        """The one shape for each thing, used in the arenas and in the legend."""
        if kind == "Hunter":
            nose = pygame.math.Vector2(20, 0).rotate_rad(-heading)  # world y points up
            at = pygame.math.Vector2(at)
            pygame.draw.polygon(screen, HUNTER, [at + nose, at + nose.rotate(140) * 0.8, at + nose.rotate(-140) * 0.8])
        elif kind == "Prey":
            pygame.draw.circle(screen, GOOD, at, 11)
        elif kind == "Fake target":
            for dx, dy in ((8, 8), (8, -8)):
                pygame.draw.line(screen, DECOY, (at[0] - dx, at[1] - dy), (at[0] + dx, at[1] + dy), 5)
        else:
            pygame.draw.circle(screen, (112, 118, 132), at, 12)

    def _field(self, screen, arena, box):
        world = box.inflate(-44, -44)  # room for a marker standing against a wall
        scale = world.width / WORLD

        def px(p):
            return (world.x + p[0] * scale, world.bottom - p[1] * scale)

        pygame.draw.rect(screen, ARENA_BG, box)
        screen.set_clip(box)
        for ox, oy, r in arena.obstacles:
            pygame.draw.circle(screen, (112, 118, 132), px((ox, oy)), r * scale)
        fakes = list(arena.pos[1:])
        if arena.scenario == 4:  # the false dots: every observed dot that is not near the true prey
            near = 3 * arena.world["noise_sd"]
            fakes = [d for d in arena.obs.dots if math.dist(d, arena.pos[0]) > near]
        for p in fakes:
            self._marker(screen, "Fake target", px(p))
        self._marker(screen, "Prey", px(arena.pos[0]))
        self._marker(screen, "Hunter", px(arena.hunter), arena.heading)
        screen.set_clip(None)
        pygame.draw.rect(screen, MUTED, box, 2)
        if arena.done:  # on the half the hunter is not in, so it hides nothing that matters
            y = box.top + 60 if arena.hunter[1] < WORLD / 2 else box.bottom - 60
            self.badge(screen, "Caught" if arena.captured else "Missed", (box.centerx, y),
                       GOOD if arena.captured else BAD, 64)

    def _legend(self, screen, y):
        x = 415
        for kind, width in (("Hunter", 170), ("Prey", 150), ("Fake target", 240), ("Obstacle", 0)):
            self._marker(screen, kind, (x, y))
            self.words(screen, kind, 26, MUTED, midleft=(x + 30, y - 2))
            x += width + 60

    def _stats(self, screen):
        middle, top = WIDTH // 2, TOP + SIDE + 66
        pygame.draw.line(screen, LINE, (LEFTS[0], top), (LEFTS[1] + SIDE, top), 2)
        if baselines.VERSION != "v2r2":  # the test numbers belong to other settings than those on screen
            self.words(screen, "No test results for these settings", 36, UNSURE, midtop=(middle, top + 60))
            return
        self.words(screen, "Catch rate on 1,000 unseen simulated games", 30, MUTED, midtop=(middle, top + 8))
        rates = self.test_report["groups"]["all seeds"][1]
        for agent, x in zip(("dragonfly", "kalman"), LEFTS):
            self.words(screen, rates[agent][self.scenario - 1], 96, bold=True, midtop=(x + SIDE // 2, top + 48))
        verdict, colour = plain_verdict(self.test_report["verdicts"][self.scenario][1])
        self.words(screen, "Ours is", 28, MUTED, midtop=(middle, top + 52))
        self.words(screen, verdict, 52, colour, True, midtop=(middle, top + 94))

    def draw(self, screen):
        if not self.detailed:
            self._simple(screen)
            return
        screen.fill(BG)
        self._header(screen)
        n = len(self.panels)
        side = min(540, (WIDTH - 16 * (n + 1)) // n)
        left = (WIDTH - n * side - (n - 1) * 16) // 2
        for i, panel in enumerate(self.panels):
            self._panel(screen, panel, left + i * (side + 16), 64, side)
        self._scoreboard(screen, pygame.Rect(16, 734, 640, 190))
        self._results(screen, pygame.Rect(672, 734, WIDTH - 688, 190))

    def _header(self, screen):
        self.text(screen, f"{self.scenario}  {SCENARIOS[self.scenario]}", (16, 6), size=24, bold=True)
        mode = "manual play" if self.manual else "REAL-TIME" if self.realtime else "TURN-BASED"
        self.text(screen, f"seed {self.seed}  |  {mode}  |  dragonfly parts: {ABLATIONS[self.ablation]}"
                          f"  |  replay from log: {'ON' if self.replay and not self.realtime else 'off'}"
                          f"  |  parameters: {baselines.VERSION}",
                  (16, 38), DIM)
        self.text(screen, "1-5 scenario   [ ] seed   A ablation   T real-time/turn-based   K Kalman panel",
                  (WIDTH - 16, 12), DIM, right=True)
        self.text(screen, "M manual (arrows steer)   L log replay   D simple screen   Space pause   R restart   Esc quit",
                  (WIDTH - 16, 34), DIM, right=True)

    def _panel(self, screen, panel, x, y, side):
        arena, scale = panel.arena, side / WORLD

        def px(p):
            return (x + p[0] * scale, y + 26 + side - p[1] * scale)  # world y points up

        title = {"dragonfly": "Dragonfly-inspired controller", "llm": "LLM (llama3.2:3b)",
                 "kalman": "Kalman baseline", "you": "You"}[panel.kind]
        self.text(screen, title, (x, y), size=17, bold=True)
        state = "CAPTURED" if arena.captured else "MISS" if arena.done else ""
        self.text(screen, f"{state}  {arena.t * DT:5.2f} s", (x + side, y + 2),
                  PREY if arena.captured else WARN if arena.done else DIM, bold=bool(state), right=True)

        box = pygame.Rect(x, y + 26, side, side)
        pygame.draw.rect(screen, ARENA_BG, box)
        screen.set_clip(box)
        if panel.kind == "dragonfly":
            self._gain(screen, panel.agent, box)
        reveal = panel.kind != "you" or arena.done  # the player sees only what a controller gets
        if reveal:
            for ox, oy, r in arena.obstacles:
                pygame.draw.circle(screen, OBSTACLE, px((ox, oy)), r * scale)
            for i, p in enumerate(arena.pos):
                pygame.draw.circle(screen, PREY if i == 0 else DECOY, px(p), 7)
        for dot in arena.obs.dots:
            pygame.draw.circle(screen, DOT, px(dot), 3)
        hunter = pygame.math.Vector2(px(arena.hunter))
        nose = pygame.math.Vector2(18, 0).rotate_rad(-arena.heading)
        pygame.draw.circle(screen, HUNTER, hunter, max(CAPTURE_RADIUS * scale, 6), 2)
        pygame.draw.line(screen, HUNTER, hunter, hunter + nose, 3)
        if panel.kind == "dragonfly":
            self._tracking(screen, panel.agent, px, box)
        screen.set_clip(None)
        pygame.draw.rect(screen, LINE, box, 1)
        if panel.kind == "dragonfly":  # beside the arena when there is room, else in its corner
            left = x - 182 if x >= 196 else box.left + 8
            self._zoom(screen, panel.agent, arena, pygame.Rect(left, box.bottom - 190, 166, 166))

        if panel.kind == "llm":
            self._llm_state(screen, panel, box)
        if self.paused:
            self.badge(screen, "PAUSED", box.center, DIM)
        self._readout(screen, panel, x, box.bottom + 6)

    def _gain(self, screen, agent, box, corner=(0.0, 0.0), span=WORLD, cells=60):
        """The agent's own sensitivity map over a square of the world. 1.0 everywhere draws nothing."""
        gain = agent.map
        if gain.position is None:
            return
        heat = pygame.Surface((cells, cells), pygame.SRCALPHA)
        for i in range(cells):
            for j in range(cells):
                value = gain.value((corner[0] + (i + 0.5) * span / cells, corner[1] + span - (j + 0.5) * span / cells))
                if value > 1:
                    alpha = min(1.0, (value - 1) / max(gain.p["boost"], 1e-9))
                    heat.set_at((i, j), (*GAIN, int(230 * alpha)))
                else:
                    alpha = min(1.0, (1 - value) / max(gain.p["suppression"], 1e-9))
                    heat.set_at((i, j), (*SUPPRESS, int(70 * alpha)))
        screen.blit(pygame.transform.smoothscale(heat, box.size), box)

    def _zoom(self, screen, agent, arena, box, span=16.0):
        """The same map magnified around where the agent put it: at arena scale it is only a few pixels."""
        pygame.draw.rect(screen, ARENA_BG, box)
        centre = agent.map.position
        if centre is None:
            state = "gain map idle" if agent.map.enabled else "gain map off (ablated)"
            self.text(screen, state, (box.x + 8, box.centery - 8), DIM, 13)
        else:
            corner = (centre[0] - span / 2, centre[1] - span / 2)
            scale = box.width / span

            def px(p):
                return (box.x + (p[0] - corner[0]) * scale, box.bottom - (p[1] - corner[1]) * scale)

            screen.set_clip(box)
            self._gain(screen, agent, box, corner, span, cells=48)
            for dot in arena.obs.dots:
                pygame.draw.circle(screen, DOT, px(dot), 4)
            cx, cy = px(agent.position)
            pygame.draw.circle(screen, TARGET, (cx, cy), 10, 2)
            vx, vy = agent.units.vector()
            pygame.draw.line(screen, TARGET, (cx, cy), (cx + 40 * vx, cy - 40 * vy), 3)
            screen.set_clip(None)
        pygame.draw.rect(screen, LINE, box, 1)
        self.text(screen, f"gain map, {WORLD / span:.0f}x zoom", (box.x, box.bottom + 4), DIM, 12)

    def _tracking(self, screen, agent, px, box):
        winner = agent.selector.winner
        strongest = max((c.activity for c in agent.selector.candidates), default=0) or 1
        for c in agent.selector.candidates:  # ring size = activity, relative to the strongest
            if c is not winner and c.misses == 0:
                pygame.draw.circle(screen, DIM, px((c.x, c.y)), 5 + 9 * c.activity / strongest, 1)
        if agent.position is not None:
            cx, cy = px(agent.position)
            pygame.draw.circle(screen, TARGET, (cx, cy), 13, 2)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pygame.draw.line(screen, TARGET, (cx + 9 * dx, cy + 9 * dy), (cx + 19 * dx, cy + 19 * dy), 2)
            vx, vy = agent.units.vector()
            if vx or vy:
                pygame.draw.line(screen, TARGET, (cx, cy), (cx + 45 * vx, cy - 45 * vy), 3)
        # the 16 direction units, each drawn as long as its rate
        centre = pygame.math.Vector2(box.right - 46, box.top + 46)
        pygame.draw.circle(screen, LINE, centre, 38, 1)
        for (dx, dy), rate in zip(PREFERRED, agent.units.rates):
            length = 38 * min(1.0, float(rate))
            pygame.draw.line(screen, TARGET, centre, centre + (dx * length, -dy * length), 3)
        self.text(screen, "direction units", (box.right - 8, box.top + 86), DIM, 12, right=True)

    def _llm_state(self, screen, panel, box):
        if panel.error or (panel.agent is None and self.llm_error):
            self.badge(screen, "LLM NOT RUNNING", box.center, WARN)
        elif panel.agent is None:
            self.badge(screen, "loading the model...", box.center, DIM)
        elif panel.replayed:
            self.badge(screen, "REPLAY - replies read from the log", (box.centerx, box.top + 24), WARN)
        if panel.waiting:
            text = "world moving, reply pending" if self.realtime else "PAUSED - waiting for the LLM"
            self.badge(screen, text, (box.centerx, box.bottom - 24), GAIN, 18)

    def _readout(self, screen, panel, x, y):
        agent = panel.agent
        lines = [f"turn {panel.held:+.2f}"]
        if panel.kind == "dragonfly":
            if agent.position is None:
                lines.append("no target: searching")
            else:
                winner = agent.selector.winner
                seen = "seen" if agent.unseen == 0 else f"unseen {agent.unseen} steps"
                activity = f"activity {winner.activity:.2f}   " if winner else ""
                lines.append(f"target {seen}   {activity}gain at target {agent.map.value(agent.position):.2f}")
            lines.append("orange: boosted   blue: suppressed   pink: tracked target and its direction")
            lines += benefit_lines(self.report if baselines.VERSION == "v2r2" else None)
        elif panel.kind == "llm":
            if panel.error:
                lines.append(panel.error[:80])
            elif agent and agent.records:
                r = agent.records[-1]
                source = "from log" if r["cached"] else f"{r['latency_s']:.2f} s"
                lines.append(f"last reply {str(r['reply']).strip().rpartition(chr(10))[2][:24]!r}   {r['status']}   {source}")
                lines.append(f"invalid {agent.invalid}   timeouts {agent.timeouts}   asked every 10 steps")
            if agent and not gate.passed(agent.provider.info):
                lines.append("Direction gate not passed: not a fair opponent.")
        elif panel.kind == "kalman":
            lines.append("white: observed dots   green: true prey   orange: decoys")
        else:
            lines.append("left / right arrows steer. You see only the dots until the end.")
        for i, line in enumerate(lines):
            colour = TEXT if i < 1 else WARN if line.startswith(("No ", "Benefit on", "Reduced capture", "Direction gate")) else DIM
            self.text(screen, line, (x, y + 18 * i), colour, 14)

    def _card(self, screen, rect, title):
        pygame.draw.rect(screen, CARD, rect, border_radius=10)
        self.text(screen, title, (rect.x + 12, rect.y + 8), size=16, bold=True)

    def _scoreboard(self, screen, rect):
        self._card(screen, rect, "This session  (captured / finished episodes)")
        columns = [rect.x + 300 + 66 * i for i in range(5)]
        for s, cx in zip(SCENARIOS, columns):
            self.text(screen, f"S{s}", (cx, rect.y + 34), TEXT if s == self.scenario else DIM, bold=True)
        rows = list(dict.fromkeys(who for who, _, _ in self.board))
        if not rows:
            self.text(screen, "No episode finished yet.", (rect.x + 12, rect.y + 58), DIM)
        for row, who in enumerate(rows[-6:]):  # shortcut: six rows fit; scroll if a session needs more
            y = rect.y + 56 + 21 * row
            self.text(screen, who, (rect.x + 12, y))
            for s, cx in zip(SCENARIOS, columns):
                done = [c for (w, sc, _), (c, _) in self.board.items() if w == who and sc == s]
                self.text(screen, f"{sum(done)}/{len(done)}" if done else "-", (cx, y), TEXT if done else DIM)

    def _results(self, screen, rect):
        report = self.report
        if report is None:
            self._card(screen, rect, "Latest report: none found in results/")
            return
        self._card(screen, rect, f"Latest report: results/{report['folder']}")
        kind = "test seeds" if report["test"] else "DEVELOPMENT SEEDS: used for tuning, not a result"
        if not report["v2"]:
            kind = "OLD v1 WORLD, not the one on screen (development seeds)"
        elif baselines.VERSION != "v2r2":
            kind = f"v2r2 PARAMETERS, not the {baselines.VERSION} on screen"
        current = report["test"] and report["v2"] and baselines.VERSION == "v2r2"
        self.text(screen, kind, (rect.right - 12, rect.y + 9), DIM if current else WARN,
                  bold=True, right=True)
        columns = [rect.x + 330 + 108 * i for i in range(5)]
        for s, cx in zip(SCENARIOS, columns):
            self.text(screen, f"S{s} capture", (cx, rect.y + 34), TEXT if s == self.scenario else DIM, bold=True)
        n_all, table = report["groups"].get("all seeds", (0, {}))
        n_llm, llm_table = report["groups"].get("LLM subset", (0, {}))
        rows = [("dragonfly-inspired", table.get("dragonfly"), n_all),
                ("Kalman baseline", table.get("kalman"), n_all),
                ("LLM", llm_table.get("llm"), n_llm)]
        if self.ablation:
            name = ABLATIONS[self.ablation]
            rows.insert(1, (f"dragonfly, {name}", table.get(name), n_all))
        for i, (label, values, n) in enumerate(rows):
            y = rect.y + 56 + 21 * i
            self.text(screen, label, (rect.x + 12, y))
            self.text(screen, f"{n} episodes each" if values else "not in report",
                      (rect.x + 180, y), DIM)
            for s, cx in zip(SCENARIOS, columns):
                if values:
                    self.text(screen, values[s - 1], (cx, y), TEXT if s == self.scenario else DIM)
        difference, verdict = report["verdicts"].get(self.scenario, ("-", "-"))
        self.text(screen, f"S{self.scenario} dragonfly minus Kalman, points [95% CI]: {difference}  ->  {verdict}",
                  (rect.x + 12, rect.bottom - 46), PREY if verdict.startswith("PASS") else WARN, bold=True)
        self.text(screen, f"The report lists {report['losses']} loss lines, including capture time and compute. "
                          "See REPORT.md.", (rect.x + 12, rect.bottom - 24), DIM, 13)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=0, help="development seeds are 0-199")
    parser.add_argument("--scenario", type=int, default=1, choices=list(SCENARIOS))
    parser.add_argument("--params", default="v2r2", choices=["v2r2", "v1"], help="parameter files to load")
    args = parser.parse_args()
    if not 0 <= args.seed <= 199:
        parser.error("seed must be in the development range 0-199")

    baselines.use(args.params)
    dragonfly.use(args.params)
    print(f"parameters {args.params}: {baselines.CONFIG.name}, dragonfly/{dragonfly.CONFIG.name}")
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.RESIZABLE)
    pygame.display.set_caption("dragonfly-arena")
    clock = pygame.time.Clock()
    demo = Demo(args.seed, args.scenario)  # opens on the simple screen
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                demo.key(event.key)
        pressed = pygame.key.get_pressed()
        demo.tick(float(pressed[pygame.K_LEFT]) - float(pressed[pygame.K_RIGHT]))
        demo.draw(screen)
        pygame.display.flip()
        clock.tick(round(1 / DT))


if __name__ == "__main__":
    main()
