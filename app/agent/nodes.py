"""LangGraph nodes for intent extraction, deterministic tool execution, and grounded rendering."""
import json
import os
from openai import OpenAI
from recipe_intelligence.tools import RecipeTools
import re

INTENT_SYSTEM = """You are an intent and constraint extractor for a grounded recipe dataset assistant. Return JSON only.
Allowed intent values: SEARCH, RECIPE_DETAILS, ANALYTICS, INGREDIENT_MATCH, SUBSTITUTION, UNKNOWN.
Fields:
- intent: one of the allowed intent values
- search_query: concise dish or ingredient query for SEARCH (e.g. "penne pasta", "chicken rice")
- recipe_id: exact recipe ID (e.g. "epi:...", "fn:...", "ar:...")
- analytics_operation: one of count, common_ingredients, ingredient_stats, ingredient_combination, cooccurrence, fewest_steps
- ingredient: single target ingredient for analytics (cooccurrence, fewest_steps)
- ingredients: list of ingredients when analytics_operation is "ingredient_combination" (e.g. ["garlic", "onion"])
- top_n: integer limit if requested (e.g. "five recipes" -> 5)
- available_ingredients: list of ingredients the user has on hand (e.g. ["eggs", "onions", "tomatoes", "rice"])
- required_ingredients: list of hard-required ingredients
- excluded_ingredients: list of forbidden/excluded ingredients or dietary groups (e.g. ["dairy", "peanuts"])
- preferred_ingredients: list of soft-preference ingredients
- max_steps: integer maximum instruction steps when explicitly requested (e.g. "at most six instruction steps" -> 6)
- original_ingredient: ingredient to replace in SUBSTITUTION
- ingredient_role: optional functional role from [fat_moisture, binding, thickening, leavening, sweetening, acid, flavor, texture]
- allergies_or_restrictions: list of restrictions for SUBSTITUTION
- target_recipe_id: exact recipe ID to adapt in SUBSTITUTION
- chosen_substitute: specific replacement ingredient requested for a recipe draft
- is_follow_up: boolean indicating whether this message refines the previous turn

Rules:
1. Combine `previous_context` and `current_message` to output the FULL active constraint state.
2. Choose INGREDIENT_MATCH whenever the user states ingredients they have on hand (e.g. "I have...", "using as many of these as possible", "with the fewest additional ingredients"), or specifies `available_ingredients` / `max_steps` / `required_ingredients`.
3. Choose SEARCH only for general dish/title/ingredient lookups where the user is NOT matching against a pantry list of available ingredients.
4. If `previous_context` was a SEARCH (e.g. search_query="penne pasta") and the user adds a restriction (e.g. "I cannot have dairy"), keep intent="SEARCH", preserve `search_query`, and add "dairy" to `excluded_ingredients`.
5. If `previous_context` was INGREDIENT_MATCH and the user adds a follow-up constraint (e.g. "Exclude eggs too"), keep intent="INGREDIENT_MATCH", remove "eggs" from `available_ingredients`, and add "eggs" to `excluded_ingredients`.
6. If the user asks how many recipes or what percentage of the dataset contain two or more ingredients together (e.g. "both garlic and onion"), set intent="ANALYTICS", analytics_operation="ingredient_combination", and populate `ingredients`.
7. Never infer an allergy or restriction unless explicitly stated.
Return all keys; use [] or null when absent."""


class RecipeNodes:
    """Executes LangGraph workflow steps using deterministic SQLite tools."""

    def __init__(self, tools: RecipeTools):
        self.tools = tools

    def extract_intent(self, state: dict) -> dict:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key or api_key == "replace_me":
            raise RuntimeError("OPENAI_API_KEY is missing. Copy .env.example to .env and add your key.")

        previous = state.get("previous_context") or {}
        client = OpenAI(api_key=api_key)
        model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

        response = client.chat.completions.create(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": INTENT_SYSTEM},
                {
                    "role": "user",
                    "content": json.dumps({
                        "previous_context": previous,
                        "current_message": state["user_query"],
                    }),
                },
            ],
        )

        extracted = json.loads(response.choices[0].message.content or "{}")
        allowed = {
            "SEARCH",
            "RECIPE_DETAILS",
            "ANALYTICS",
            "INGREDIENT_MATCH",
            "SUBSTITUTION",
            "UNKNOWN",
        }
        intent = str(extracted.get("intent", "UNKNOWN")).upper()
        if intent not in allowed:
            intent = "UNKNOWN"

        # Deterministic routing safeguard: if available_ingredients are extracted or
        # the prompt is a pantry-matching query ("I have ..."), force INGREDIENT_MATCH.
        query_lower = state["user_query"].lower()
        if intent == "SEARCH":
            if extracted.get("available_ingredients") or (
                re.search(r"\bi have\b", query_lower)
                or "as many of these" in query_lower
                or "fewest additional" in query_lower
            ):
                intent = "INGREDIENT_MATCH"

        extracted["intent"] = intent
        return {"intent": intent, "extracted": extracted}

    def search(self, state: dict) -> dict:
        extracted = state.get("extracted") or {}
        query = extracted.get("search_query") or state["user_query"]
        excluded = extracted.get("excluded_ingredients") or []
        rows = self.tools.search(
            query,
            extracted.get("top_n") or 8,
            excluded_ingredients=excluded,
        )
        return {
            "tool_result": {
                "kind": "search",
                "query": query,
                "excluded_ingredients": excluded,
                "recipes": rows,
            }
        }

    def recipe_details(self, state: dict) -> dict:
        recipe_id = (state.get("extracted") or {}).get("recipe_id")
        recipe = self.tools.get_recipe(recipe_id) if recipe_id else None
        return {
            "tool_result": {
                "kind": "recipe_details",
                "recipe": recipe,
                "recipe_id": recipe_id,
            }
        }

    def analytics(self, state: dict) -> dict:
        extracted = state.get("extracted") or {}
        op = extracted.get("analytics_operation", "count")

        if op == "common_ingredients":
            result = {
                "operation": op,
                "results": self.tools.common_ingredients(extracted.get("top_n") or 15),
                "recipes_analyzed": self.tools.count()["recipe_count"],
            }
        elif op == "ingredient_stats":
            result = {"operation": op, **self.tools.ingredient_stats()}
        elif op == "ingredient_combination":
            combo_list = extracted.get("ingredients") or []
            if not combo_list and extracted.get("ingredient"):
                combo_list = [extracted["ingredient"]]
            result = {
                "operation": op,
                **self.tools.ingredient_combination_stats(combo_list),
            }
        elif op == "cooccurrence":
            result = {
                "operation": op,
                "ingredient": extracted.get("ingredient"),
                "results": self.tools.cooccurrence(
                    extracted.get("ingredient") or "",
                    extracted.get("top_n") or 15,
                ),
            }
        elif op == "fewest_steps":
            result = {
                "operation": op,
                "ingredient": extracted.get("ingredient"),
                "results": self.tools.fewest_steps(
                    extracted.get("ingredient") or "",
                    extracted.get("top_n") or 5,
                ),
            }
        else:
            result = {"operation": "count", **self.tools.count()}

        return {"tool_result": result}

    def matching(self, state: dict) -> dict:
        extracted = state.get("extracted") or {}
        result = self.tools.match(
            available_ingredients=extracted.get("available_ingredients") or [],
            required_ingredients=extracted.get("required_ingredients") or [],
            excluded_ingredients=extracted.get("excluded_ingredients") or [],
            preferred_ingredients=extracted.get("preferred_ingredients") or [],
            limit=extracted.get("top_n") or 10,
            near_miss_limit=5,
            max_steps=extracted.get("max_steps"),
        )
        return {"tool_result": {"kind": "matching", **result}}

    def substitution(self, state: dict) -> dict:
        extracted = state.get("extracted") or {}
        original = extracted.get("original_ingredient") or extracted.get("ingredient") or ""
        result = self.tools.substitutions(
            original_ingredient=original,
            role=extracted.get("ingredient_role"),
            restrictions=extracted.get("allergies_or_restrictions") or [],
            limit=extracted.get("top_n") or 8,
            recipe_id=extracted.get("target_recipe_id"),
            chosen_substitute=extracted.get("chosen_substitute"),
        )
        return {"tool_result": {"kind": "substitution", **result}}

    def unknown(self, state: dict) -> dict:
        return {
            "tool_result": {
                "kind": "unknown",
                "message": (
                    "I can search recipes, compute dataset statistics, match recipes to your "
                    "available ingredients, or evaluate evidence-based ingredient substitutions. "
                    "Please rephrase your request in one of those areas."
                ),
            }
        }

    def render(self, state: dict) -> dict:
        result = state.get("tool_result") or {}
        kind = result.get("kind")

        if kind == "unknown":
            response = result["message"]

        elif kind == "recipe_details":
            recipe = result.get("recipe")
            if not recipe:
                response = (
                    f"I couldn't find a recipe with ID `{result.get('recipe_id')}`. "
                    "Search the collection first to get its exact stable ID."
                )
            else:
                ingredients_md = "\n".join(f"- {item}" for item in recipe["ingredients"])
                response = (
                    f"**{recipe['title']}** (ID: `{recipe['id']}`)\n\n"
                    f"**Ingredients**\n{ingredients_md}\n\n"
                    f"**Instructions**\n{recipe['instructions']}"
                )

        elif kind == "search":
            recipes = result.get("recipes", [])
            exclusions = result.get("excluded_ingredients") or []
            excl_note = f" (excluding: {', '.join(exclusions)})" if exclusions else ""
            if not recipes:
                response = (
                    f"I couldn't find recipes matching **{result.get('query')}**{excl_note}. "
                    "Try a broader title or ingredient search."
                )
            else:
                lines = [f"Found {len(recipes)} recipe(s) matching **{result.get('query')}**{excl_note}:"]
                for r in recipes:
                    sample_ings = ", ".join(r.get("sample_ingredients", [])[:5])
                    ing_evidence = f" — _Ingredients include: {sample_ings}_" if sample_ings else ""
                    lines.append(
                        f"- **{r['title']}** (ID: `{r['id']}`; {r['instruction_steps']} instruction steps){ing_evidence}"
                    )
                lines.append("\nAsk for any recipe ID above to view its full raw ingredient list and instructions.")
                response = "\n".join(lines)

        elif kind == "substitution":
            if result.get("status") == "invalid_request":
                response = result.get("message", "Please clarify the ingredient to replace.")
            elif result.get("status") == "no_evidence":
                response = (
                    f"I found no dataset recipes containing **{result.get('original_ingredient')}**. "
                    "I cannot ground a substitution review in this collection."
                )
            elif result.get("status") in {
                "chosen_substitute_not_supported",
                "recipe_id_required_for_update",
                "target_recipe_not_found",
                "original_not_in_target_recipe",
            }:
                response = result.get("message", "The requested recipe update could not be validated.")
            else:
                lines = [
                    f"**Evidence review** — replacing **{result.get('original_ingredient')}**. "
                    f"Analyzed {result.get('recipes_analyzed', 0):,} recipe(s) containing it."
                ]
                if result.get("inferred_recipe_role"):
                    lines.append(
                        f"- **Inferred functional role**: `{result['inferred_recipe_role']}` "
                        f"({result.get('recipe_role_explanation', '')})"
                    )
                candidates = result.get("candidates", [])
                if candidates:
                    for c in candidates:
                        label = (
                            "Direct substitution wording"
                            if c.get("evidence_strength") == "direct"
                            else "Indirect co-occurrence (not proof of substitutability)"
                        )
                        lines.append(
                            f"- **{c['ingredient']}** — {label}; appears with the original ingredient "
                            f"in {c['supporting_recipe_count']:,} recipe(s)."
                        )
                        lines.append(
                            f"  - Supporting recipe IDs: {', '.join(c.get('supporting_recipe_ids', [])) or 'none'}"
                        )
                        if c.get("trade_off"):
                            lines.append(f"  - Limitation: {c['trade_off']}")
                else:
                    lines.append("No candidate ingredients were found under the requested role and restrictions.")

                preview = result.get("updated_recipe_preview")
                if preview:
                    lines.append(f"\n**Updated recipe draft: {preview['title']}** (ID: `{preview['recipe_id']}`)")
                    lines.append(
                        "**Updated ingredients**\n"
                        + "\n".join(f"- {item}" for item in preview["updated_ingredients"])
                    )
                    lines.append(
                        "**Updated instructions**\n"
                        + (preview["updated_instructions"] or "No instructions were supplied.")
                    )
                    lines.append(f"\n_Caution: {preview['instruction_note']}_")

                lines.append(
                    "\nThese are dataset evidence leads, not guaranteed one-to-one replacements. "
                    "Co-occurrence does not establish substitutability, equivalent quantities, or "
                    "medical/allergy safety."
                )
                response = "\n".join(lines)

        elif kind == "matching":
            if result.get("status") == "invalid_request":
                response = result.get("message", "Please provide the ingredients you have.")
            elif result.get("matches"):
                lines = [
                    f"Found **{result['eligible_count']}** eligible recipe(s) satisfying all hard constraints. "
                    f"Hard constraints were not relaxed. ({result.get('scoring')})"
                ]
                for r in result["matches"]:
                    lines.append(
                        f"\n- **{r['title']}** (ID: `{r['id']}`; score `{r['score']}`; {r['instruction_steps']} steps)\n"
                        f"  - Matched ingredients: {', '.join(r['matched_ingredients']) or 'none'}\n"
                        f"  - Additional required ingredients ({r['extra_ingredient_count']}): "
                        f"{', '.join(r['extra_ingredients'][:12]) or 'none'}"
                    )
                if result.get("quantity_note"):
                    lines.append(f"\n_{result['quantity_note']}_")
                response = "\n".join(lines)
            else:
                near_lines = [
                    f"- **{r['title']}** (ID: `{r['id']}`; {r['instruction_steps']} steps) — "
                    f"missing required: {', '.join(r['missing_required_ingredients']) or 'none'}; "
                    f"excluded present: {', '.join(r['excluded_ingredients_present']) or 'none'}"
                    for r in result.get("near_misses", [])
                ]
                response = (
                    "No recipe satisfies all hard constraints. Hard constraints were **not** relaxed.\n\n"
                    "**Closest near-misses (violate at least one hard constraint):**\n"
                    + ("\n".join(near_lines) if near_lines else "None found.")
                )

        elif result.get("operation") == "count":
            response = (
                f"The database contains **{result.get('recipe_count', 0):,} recipes** across all three "
                f"ingested sources (`epi`, `fn`, `ar`). Total recipes analyzed: {result.get('recipes_analyzed', 0):,}."
            )

        elif result.get("operation") == "ingredient_stats":
            response = (
                f"Across **{result.get('recipes_analyzed', 0):,}** analyzed recipes:\n"
                f"- **Ingredients per recipe**: average = **{result.get('average'):.2f}**, "
                f"median = **{result.get('median')}**\n"
                f"- **Instruction steps per recipe**: average = **{result.get('average_steps', 0):.2f}**, "
                f"median = **{result.get('median_steps', 0)}**\n\n"
                "_Note: Instruction-step counts use a deterministic newline/sentence-splitting heuristic._"
            )

        elif result.get("operation") == "ingredient_combination":
            if result.get("status") == "invalid_request":
                response = result.get("message", "Provide at least two ingredients.")
            else:
                ings = ", ".join(f"**{i}**" for i in result.get("ingredients", []))
                response = (
                    f"**{result.get('matching_recipes', 0):,}** recipes contain {ings} "
                    f"out of **{result.get('total_recipes', 0):,}** total recipes in the dataset "
                    f"(**{result.get('percentage', 0):.2f}%**; calculation: `{result.get('calculation')}`).\n\n"
                    f"_{result.get('normalization_note', '')}_"
                )

        elif result.get("operation") == "common_ingredients":
            lines = [
                f"Most common normalized ingredients across **{result.get('recipes_analyzed', 0):,}** recipes:"
            ]
            for r in result.get("results", []):
                lines.append(f"- **{r['ingredient']}**: {r['recipe_count']:,} recipes")
            response = "\n".join(lines)

        elif result.get("operation") == "cooccurrence":
            lines = [f"Ingredients most frequently co-occurring with **{result.get('ingredient')}**:"]
            for r in result.get("results", []):
                lines.append(f"- **{r['ingredient']}**: {r['cooccurrence_count']:,} recipes")
            response = "\n".join(lines)

        elif result.get("operation") == "fewest_steps":
            lines = [
                f"Recipes containing **{result.get('ingredient')}** with the fewest instruction steps "
                "(ranked by newline/sentence step segmentation):"
            ]
            for r in result.get("results", []):
                lines.append(
                    f"- **{r['title']}** (ID: `{r['id']}`) — **{r['instruction_steps']}** instruction step(s)"
                )
            response = "\n".join(lines)

        else:
            response = "I completed the recipe query, but there were no displayable results."

        return {"final_response": response}

    def output_guardrail(self, state: dict) -> dict:
        response = (state.get("final_response") or "").strip()
        if not response:
            response = "I couldn't generate a response. Please try again."
        return {"final_response": response}
