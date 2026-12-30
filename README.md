# dragonfly-arena

A 2D hunting game that compares a dragonfly-inspired controller with a local LLM and classical controllers. Each controller sees its own position and heading plus noisy, unlabeled dots, and can only turn.

**Status:** the arena, a random controller, a pygame viewer and three classical baselines (`baselines.py`: simple chase, proportional navigation, Kalman intercept) and the dragonfly-inspired controller (`dragonfly/`, see [MODEL.md](MODEL.md)) exist. The evaluation command (`evaluate.py`) and a live demo screen (`demo.py`) exist too. The world is [SPEC.md](SPEC.md) version 2, and `evaluate.py` and `demo.py` load the parameters of the final version 2 tuning round (`*_v2r2*.json`, from `retune_v2.py`); `--params v1` selects the version 1 files. The [results](#results) below are version 1, on development seeds; no test-seed run has been made. `python tune.py` and `python tune_dragonfly.py` repeat the version 1 parameter searches and overwrite `baselines.json` and `dragonfly/params.json`; with `--hz 2` they write `baselines_2hz.json` and `dragonfly/params_2hz.json`. `python calibrate.py` repeats the choice of scenario difficulty.

- [SPEC.md](SPEC.md): world, scenarios, evaluation and success criteria
- [CLAUDE.md](CLAUDE.md): working rules

## Setup

Python 3 is required. In PowerShell:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt
```

`python gate.py` explains the LLM direction gate without calling the model; `--practice` and `--final` each make 40 local calls. No model passed the [practice states](#llm-direction-gate-not-passed), so the LLM is left out of version 2 and `evaluate.py --llm-seeds` above 0 stops.

The LLM controller (`llm.py`) needs [Ollama](https://ollama.com) with `llama3.2:3b` downloaded. No paid API is used.

## Run

```powershell
python -m pytest
```

```powershell
python run.py
```

```powershell
python render.py
```

`python llm.py` plays one episode with the LLM (`--realtime` keeps the world moving while it answers) and logs every call to `runs/llm_log.jsonl`.

`run.py` plays 20 headless episodes per scenario on development seeds. In the viewer: space pauses, R resets, 1-5 choose the scenario.

## Demo

```powershell
python demo.py
```

`python demo.py --seed 7 --scenario 5` picks the start (development seeds 0-199). It opens a pygame window with the dragonfly-inspired controller, the LLM and the Kalman baseline side by side on the same scenario and seed, all computed live. Without Ollama the LLM panel says it is not running and the others play on.

Keys: 1-5 scenario, `[` `]` seed, A switch a dragonfly part off, T real-time or turn-based, K hide or show the Kalman panel, M play by hand with the arrow keys, L replay LLM replies from the log (marked REPLAY on screen), Space pause, R restart, Esc quit.

## Evaluate

`python evaluate.py --seeds 5 --llm-seeds 1` checks the pipeline on development seeds. `python evaluate.py --test --no-llm` is the one test-seed run of SPEC.md, without the LLM (no local model passed the gate); it needs a clean git tree, and records the run in `TEST_RUNS.txt`, which blocks a second one even if `results/` is deleted. `python evaluate.py --resume results/<timestamp>` finishes an interrupted run. Each run writes `config.json`, `episodes.csv`, `REPORT.md` and `DETAILS.md` to `results/<timestamp>/`.

## LLM direction gate: not passed

**No model tried passed, so there is no LLM result for version 2.** These are scores on the 40 practice states of `gate.py` (240 real local calls in all). Pass mark 32; always turning the same way scores 20. The 40 final states were never run.

| Model | Prompt | Reply limit (tokens) | Correct, of 40 | What happened |
|---|---|---|---|---|
| `llama3.2:3b` | one number | 16 | 20 | turned left in all 40 |
| `llama3.2:3b` | plus two worked examples | 16 | 20 | turned left in all 40 |
| `llama3.2:3b` | plus "reason briefly, then `ANSWER:`" | 200 | 20 | gave no reasoning; left in all 40 |
| `llama3.2:3b` | three compulsory lines: direction, difference, answer | 200 | 20 | left in 38; no direction within 0.1 rad |
| `mistral:latest` | same three lines | 200 | 18 | 3 directions within 0.1 rad; 7 invalid replies |
| `qwen3:4b`, separate thinking off | same three lines | 200 | 0 | all 40 cut off before an `ANSWER` line |

`qwen3:4b` was not fairly tested: it reasoned in the reply itself and never reached an answer within the limit. A higher limit was not tried. Median time per call was 1.5 s for `llama3.2:3b` with the three-line prompt and about 12 s for the other two. The raw replies are in `runs/llm_gate.jsonl`, which git ignores.

The version 1 LLM results below used the first prompt and the 16-token limit.

## Results

**Version 1 results, from the easier world in [SPEC-v1.md](SPEC-v1.md). These are not test results.** Seeds 0-199 were also used for tuning. The run is [results/20261228-083511](results/20261228-083511/REPORT.md), made at commit `8d9b0d8` with uncommitted changes; every metric per scenario is in [DETAILS.md](results/20261228-083511/DETAILS.md).

In short: the dragonfly-inspired controller is not shown better than the Kalman baseline in any scenario, and is 54.5 points worse on Similar moving dots. Only winner-takes-all selection shows a capture-rate benefit, on False dots; the gain map, direction units and gaze steering show none. The LLM (`llama3.2:3b`, untuned, deciding at 2 Hz against 20 Hz for the others) captured 0 of 25 episodes and all 1,000 of its logged replies turned the same way, so beating it says little.

### Verdict: dragonfly-inspired controller vs Kalman baseline (SPEC.md)

| scenario | capture-rate difference, points [95% CI] | verdict |
|---|---|---|
| 1 Straight prey | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 2 Turning prey | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 3 Hidden behind obstacles | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 4 False dots | +0.0 [+0.0, +0.0] | FAIL (not shown better) |
| 5 Similar moving dots | -54.5 [-61.5, -47.5] | FAIL (worse) |

### Where we lose

Dragonfly-inspired controller against the others; 95% interval entirely on the bad side.

- 1 Straight prey, vs kalman (all seeds): capture time (s, both captured) +0.18 [+0.09, +0.28]
- 2 Turning prey, vs kalman (all seeds): capture time (s, both captured) +0.16 [+0.08, +0.24]
- 4 False dots, vs kalman (all seeds): capture time (s, both captured) +0.72 [+0.52, +0.91]
- 5 Similar moving dots, vs kalman (all seeds): capture rate (points) -54.5 [-61.5, -47.5]
- 5 Similar moving dots, vs kalman (all seeds): wrong-target locks +3.26 [+2.75, +3.77]
- 2 Turning prey, vs pursuit (all seeds): capture time (s, both captured) +0.11 [+0.03, +0.20]
- 2 Turning prey, vs chase (all seeds): capture time (s, both captured) +0.12 [+0.04, +0.21]
- 3 Hidden behind obstacles, vs chase (all seeds): capture time (s, both captured) +0.36 [+0.19, +0.54]
- 3 Hidden behind obstacles, vs chase (all seeds): recovery (points) -11.4 [-18.5, -4.9]
- 5 Similar moving dots, vs chase (all seeds): capture time (s, both captured) +0.67 [+0.17, +1.34]
- 4 False dots, vs pn (all seeds): capture time (s, both captured) +0.43 [+0.19, +0.65]
- 5 Similar moving dots, vs pn (all seeds): capture rate (points) -55.5 [-63.0, -48.0]
- 5 Similar moving dots, vs pn (all seeds): wrong-target locks +3.52 [+3.00, +4.04]
- Capture rate not shown better than kalman (all seeds) in scenarios 1, 2, 3, 4.
- Capture rate not shown better than pursuit (all seeds) in scenarios 1, 2.
- Capture rate not shown better than chase (all seeds) in scenarios 1, 2, 3.
- Capture rate not shown better than pn (all seeds) in scenarios 1, 2, 3, 4.
- Slower per action than kalman (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pursuit (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than chase (all seeds) in scenarios 1, 2, 3, 4, 5.
- Slower per action than pn (all seeds) in scenarios 1, 2, 3, 4, 5.

### Capture rate, all seeds (0-199)

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| dragonfly | 100.0% | 100.0% | 99.5% | 100.0% | 35.5% |
| kalman | 100.0% | 100.0% | 99.5% | 100.0% | 90.0% |
| pursuit | 100.0% | 100.0% | 96.5% | 80.5% | 26.5% |
| chase | 100.0% | 100.0% | 100.0% | 94.0% | 21.5% |
| pn | 100.0% | 100.0% | 99.5% | 100.0% | 91.0% |
| no gain | 100.0% | 100.0% | 99.5% | 100.0% | 34.0% |
| no wta | 100.0% | 100.0% | 99.5% | 83.0% | 29.0% |
| no units | 100.0% | 100.0% | 99.5% | 100.0% | 38.0% |
| no gaze | 100.0% | 100.0% | 99.5% | 100.0% | 33.0% |
| all off | 100.0% | 100.0% | 99.5% | 82.0% | 26.0% |

### Capture rate, LLM subset (0-4)

| agent | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| llm | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dragonfly | 100.0% | 100.0% | 100.0% | 100.0% | 60.0% |
| kalman | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| pursuit | 100.0% | 100.0% | 80.0% | 60.0% | 40.0% |
| chase | 100.0% | 100.0% | 100.0% | 100.0% | 40.0% |
| pn | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| no gain | 100.0% | 100.0% | 100.0% | 100.0% | 80.0% |
| no wta | 100.0% | 100.0% | 100.0% | 80.0% | 60.0% |
| no units | 100.0% | 100.0% | 100.0% | 100.0% | 60.0% |
| no gaze | 100.0% | 100.0% | 100.0% | 100.0% | 80.0% |
| all off | 100.0% | 100.0% | 100.0% | 100.0% | 40.0% |

### Ablations

Capture-rate points, full controller minus the variant, 95% interval. Above zero: the part helps.

| variant | 1 Straight prey | 2 Turning prey | 3 Hidden behind obstacles | 4 False dots | 5 Similar moving dots |
|---|---|---|---|---|---|
| no gain | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +1.5 [-4.5, +7.5] |
| no wta | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +17.0 [+12.0, +22.5] | +6.5 [-1.0, +14.0] |
| no units | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | -2.5 [-8.5, +4.0] |
| no gaze | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +2.5 [-2.0, +7.5] |
| all off | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +18.0 [+13.0, +23.5] | +9.5 [+2.5, +17.0] |

### LLM

llama3.2:3b: 1000 calls, 462057 prompt and 4000 reply tokens, 0 invalid replies, 0 timeouts, 1.14 s per call. Its prompt and settings were not tuned, unlike the parameters of the other controllers (Pure pursuit has none).
