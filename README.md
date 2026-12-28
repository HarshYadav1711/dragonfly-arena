# dragonfly-arena

A 2D hunting game that compares a dragonfly-inspired controller with a local LLM and classical controllers. Each controller sees its own position and heading plus noisy, unlabeled dots, and can only turn.

**Status:** the arena, a random controller and a pygame viewer exist. There are no other controllers and no results yet.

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
