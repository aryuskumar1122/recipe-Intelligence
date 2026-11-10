# Evaluation and benchmark protocol

## Automated deterministic evaluation

Run `uv run python -m evaluation.evaluate --db data/processed/recipes.db`. The suite uses the same deterministic SQLite tools as the application and produces `evaluation/results/latest.json`.

The 10 cases cover search, analytics, ingredient matching, hard required/excluded/max-step constraints, no-match behavior, substitution evidence labels, supporting recipe IDs, and rejection of an unsupported substitute during recipe update.

A passing case means its listed invariants held for the current database. It does **not** establish that all natural-language interpretations are correct or that a substitution will work in a real kitchen.

## Metrics

- **Case pass rate** = passed deterministic cases / total deterministic cases.
- **Hard-constraint violation rate** = proportion of matching results that violate required, excluded, or max-step constraints. The invariant suite expects zero.
- **Evidence-label validity** = all substitution candidates use `direct` or `weak_indirect` labels.
- **Evidence traceability** = every candidate includes at least one supporting stable recipe ID.

## Multi-turn conversation evaluation

Use `/docs` and preserve the same `session_id` across requests. Record whether the follow-up preserves earlier active constraints, whether a newly stated restriction is added, and whether a changed constraint replaces the prior value only when the user explicitly changes it. The current API session store is process-local; restart the server to reset the test.

Suggested conversation:
1. “I have eggs, bread and butter. Find recipes.”
2. “Also exclude peanuts.”
3. “Now require cheese too.”
4. “Remove the cheese requirement.”

Inspect the returned `evidence` on each turn; do not score only the prose response.

## One-shot LLM baseline

The optional `baseline_one_shot.py` sends the same natural-language prompts directly to the configured OpenAI model without database retrieval, deterministic tools, or LangGraph orchestration. It saves raw answers for side-by-side human review. It is a qualitative baseline, not a claim that the baseline has access to the recipe dataset.

Score each answer 0/1 on: dataset grounding, factual correctness, constraint compliance, evidence/recipe-ID traceability, and unsupported-claim avoidance. For fairness, compare agent and baseline on the same prompt and use the same reviewer rubric. The baseline should be described as “one-shot LLM without retrieval/tools,” not as a fully equivalent system.

## Reporting limitations

- The automated suite uses the current local database; record its recipe count and database version with each report.
- Instruction-step counts are heuristic segment counts, not semantic cooking-action counts.
- Co-occurrence is indirect evidence, not proof of interchangeability.
- No medical or allergy-safety claim is evaluated or permitted from recipe text alone.
- Human review is still required for semantic relevance, answer clarity, and real-world substitution quality.
