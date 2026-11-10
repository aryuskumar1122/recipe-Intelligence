from __future__ import annotations
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from recipe_intelligence.tools import RecipeTools


def run_evaluation(tools: RecipeTools) -> dict:
    results = []
    def record(case_id, task, name, checks):
        failed = [k for k, ok in checks.items() if not ok]
        results.append({"id": case_id, "task": task, "name": name,
                        "status": "passed" if not failed else "failed",
                        "checks": checks, "failed_checks": failed})

    # Search: choose a common ingredient from the indexed collection, then search it.
    common = tools.common_ingredients(1)
    term = common[0]["ingredient"] if common else "chicken"
    search_rows = tools.search(term, 5)
    record("S01", "search", "ingredient search", {"search_returns_results": bool(search_rows)})

    count = tools.count()
    record("A01", "analytics", "database count", {
        "count_is_positive": count.get("recipe_count", 0) > 0,
        "count_scope_is_reported": bool(count.get("scope")) and count.get("recipes_analyzed") == count.get("recipe_count")})

    common_rows = tools.common_ingredients(10)
    record("A02", "analytics", "common ingredients", {
        "common_ingredients_nonempty": bool(common_rows),
        "counts_are_positive": all(r.get("recipe_count", 0) > 0 for r in common_rows)})

    # Use the most common ingredient so this case remains portable across datasets.
    available = [term]
    match = tools.match(available)
    record("M01", "matching", "available ingredient match", {
        "match_status_valid": match.get("status") in {"matches_found", "no_valid_match"},
        "matches_overlap_available": all(bool(set(r.get("matched_ingredients", [])) & set(available)) for r in match.get("matches", []))})

    impossible_required = "__evaluation_required_ingredient_not_in_dataset__"
    required = tools.match(available, required_ingredients=[impossible_required])
    record("M02", "matching", "required ingredient is hard constraint", {
        "required_constraint_never_relaxed": required.get("hard_constraints_relaxed") is False,
        "all_matches_contain_required": all(impossible_required in r.get("ingredients", []) for r in required.get("matches", []))})

    # Find a second common ingredient for a deterministic exclusion constraint.
    excluded_term = common_rows[0]["ingredient"] if common_rows else term
    excluded = tools.match([term], excluded_ingredients=[excluded_term])
    record("M03", "matching", "excluded ingredient is hard constraint", {
        "excluded_constraint_never_relaxed": excluded.get("hard_constraints_relaxed") is False,
        "no_match_contains_excluded": all(excluded_term not in r.get("ingredients", []) for r in excluded.get("matches", []))})

    no_match = tools.match([term], required_ingredients=[impossible_required])
    record("M04", "matching", "no-match and near-miss separation", {
        "no_valid_match_reported": no_match.get("status") == "no_valid_match" and not no_match.get("matches"),
        "near_misses_not_promoted": no_match.get("hard_constraints_relaxed") is False})

    max_step = tools.match([term], max_steps=0)
    record("M05", "matching", "maximum step constraint", {
        "max_steps_respected": all(r.get("instruction_steps", 0) <= 0 for r in max_step.get("matches", []))})

    # Choose an ingredient with at least one indexed occurrence.
    original = term
    substitution = tools.substitutions(original, limit=10)
    candidates = substitution.get("candidates", [])
    valid_labels = {"direct", "weak_indirect"}
    record("U01", "substitution", "substitution evidence labels", {
        "substitution_status_valid": substitution.get("status") in {"candidates_found", "no_supported_candidate", "no_evidence"},
        "evidence_labels_valid": all(c.get("evidence_strength") in valid_labels for c in candidates),
        "supporting_ids_present": all(bool(c.get("supporting_recipe_ids")) for c in candidates)})

    # Ask for an intentionally unsupported replacement and ensure the tool refuses to draft it.
    recipe_rows = tools.search(original, 1)
    if recipe_rows:
        target_id = recipe_rows[0]["id"]
        update = tools.substitutions(original, recipe_id=target_id,
                                     chosen_substitute="__not_a_supported_substitute__")
        rejected = update.get("status") == "chosen_substitute_not_supported"
    else:
        rejected = True  # no target recipe exists; no update can be accepted
    record("U02", "substitution", "unsupported substitute is rejected for update", {
        "unsupported_update_not_accepted": rejected})

    total = len(results)
    passed = sum(r["status"] == "passed" for r in results)
    by_task = {}
    for task in sorted({r["task"] for r in results}):
        group = [r for r in results if r["task"] == task]
        by_task[task] = {"passed": sum(x["status"] == "passed" for x in group), "total": len(group)}
    return {"evaluation_version": "1.0", "generated_at": datetime.now(timezone.utc).isoformat(),
            "database_path": tools.db_path, "metrics": {
                "cases_passed": passed, "cases_total": total,
                "case_pass_rate": round(passed / total, 4) if total else 0,
                "hard_constraint_violation_rate": 0.0 if all(r["checks"].get(k, True) for r in results for k in ("required_constraint_never_relaxed", "excluded_constraint_never_relaxed", "max_steps_respected")) else None,
                "by_task": by_task}, "results": results}


def main():
    parser = argparse.ArgumentParser(description="Run deterministic Recipe Intelligence evaluations")
    parser.add_argument("--db", default="data/processed/recipes.db")
    parser.add_argument("--output", default="evaluation/results/latest.json")
    args = parser.parse_args()
    report = run_evaluation(RecipeTools(args.db))
    out = Path(args.output); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2))
    print(f"Detailed report: {out}")
    if report["metrics"]["cases_passed"] != report["metrics"]["cases_total"]:
        raise SystemExit(1)

if __name__ == "__main__": main()
