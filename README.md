# dragonfly-arena

A 2D hunting game that compares a dragonfly-inspired controller with a local LLM and classical controllers. Each controller sees its own position and heading plus noisy, unlabeled dots, and can only turn.

**Status:** the arena, a random controller, a pygame viewer and three classical baselines (`baselines.py`: simple chase, proportional navigation, Kalman intercept) and the dragonfly-inspired controller (`dragonfly/`, see [MODEL.md](MODEL.md)) exist. All have development-seed results only (`python tune.py --report`, and `python tune_dragonfly.py --report` for the ablations). `python tune.py` and `python tune_dragonfly.py` repeat the parameter searches and overwrite `baselines.json` and `dragonfly/params.json`.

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

## Evaluate

`python evaluate.py --seeds 5 --llm-seeds 1` checks the pipeline on development seeds. `python evaluate.py --test` is the one test-seed run of SPEC.md; it needs a clean git tree. `python evaluate.py --resume results/<timestamp>` finishes an interrupted run. Each run writes `config.json`, `episodes.csv`, `REPORT.md` and `DETAILS.md` to `results/<timestamp>/`.
