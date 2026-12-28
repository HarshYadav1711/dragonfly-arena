# dragonfly-arena: rules

- Work one step at a time. Do the step that was asked, then stop.
- Never commit or push. The user does that.
- No paid API calls. The LLM runs locally.
- Secrets go only in `.env`, which is git ignored.
- Never call the model a "dragonfly brain". Say "dragonfly-inspired controller".
- Never tune on test seeds (10000-10999). Development seeds are 0-199. Tuning includes parameters, prompts, model choice and scenario constants.
- Report losses and negative results as they are.
- Never show fake or replayed activity as live.

`SPEC.md` defines the world, scenarios, evaluation and success criteria. Change it only when the user asks. After any test-seed run, record every later change to the spec or an agent next to the results.
