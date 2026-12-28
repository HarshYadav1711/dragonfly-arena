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

The LLM controller will also need [Ollama](https://ollama.com) with a locally downloaded model. The model is not chosen yet. No paid API is used.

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

`run.py` plays 20 headless episodes per scenario on development seeds. In the viewer: space pauses, R resets, 1-5 choose the scenario.
