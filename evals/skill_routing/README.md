# Skill-routing behavioral eval

Unit tests prove the phase file and toolset plumbing. This eval proves the part that
actually regressed: given an ambiguous request, does the model load the skill the
engagement phase says it should?

Each case:

1. creates a temporary engagement directory with `AGENTS.md` at a fixed phase;
2. runs a real `snxx chat --oneshot --format stream-json` turn with that directory as cwd;
3. reads the `tool_use` events and checks which `skill_view` names the model loaded.

It is deliberately a behavioral eval: no mocked model and no mocked tool registry. It
needs a configured provider and spends one short turn per case.

```bash
# all cases
scripts/run-in-snxx-env python evals/skill_routing/run.py

# inspect the cases without calling a model
scripts/run-in-snxx-env python evals/skill_routing/run.py --dry-run

# one case, useful while tuning the wording
scripts/run-in-snxx-env python evals/skill_routing/run.py --only source-proof
```

Exit code is 1 when any case loads a forbidden skill or never loads the expected one.
The prompts are intentionally short and realistic; they do not name the expected skill.
