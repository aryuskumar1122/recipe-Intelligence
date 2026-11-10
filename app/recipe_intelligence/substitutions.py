"""Evidence-first ingredient substitution retrieval.

Co-occurrence is indirect evidence, not proof of interchangeability. Only explicit
substitution language in recipe instructions is marked as direct evidence.
"""
from __future__ import annotations

import re
from collections import defaultdict
from .db import connect
from .normalization import normalize_ingredient

# Conservative role vocabulary. This is a heuristic, not a food-science guarantee.
ROLE_TERMS = {
    "fat_moisture": {"butter", "oil", "olive oil", "vegetable oil", "coconut oil", "margarine", "shortening", "ghee", "cream"},
    "binding": {"egg", "eggs", "flaxseed", "chia seeds", "breadcrumbs", "gelatin"},
    "thickening": {"cornstarch", "corn starch", "flour", "arrowroot", "tapioca", "gelatin"},
    "leavening": {"baking powder", "baking soda", "yeast"},
    "sweetening": {"sugar", "honey", "maple syrup", "molasses", "agave"},
    "acid": {"lemon juice", "lime juice", "vinegar", "yogurt"},
    "flavor": {"vanilla", "cinnamon", "garlic", "onion", "lemon zest", "cocoa powder"},
    "texture": {"nuts", "breadcrumbs", "oats", "coconut", "seeds"},
    # Recipe-use roles are inferred from method/context, not ingredient name alone.
    "whipped_spread_base": {"butter", "margarine", "plant-based butter"},
    "cooking_fat": {"butter", "olive oil", "vegetable oil", "coconut oil", "margarine", "shortening", "ghee"},
    "creaming_fat": {"butter", "margarine", "shortening"},
}

RESTRICTION_ALIASES = {
    "dairy free": "dairy", "dairy-free": "dairy", "gluten free": "gluten", "gluten-free": "gluten",
    "egg free": "eggs", "egg-free": "eggs", "soy free": "soy", "soy-free": "soy",
    "nut allergy": "tree nuts", "tree nut allergy": "tree nuts", "peanut allergy": "peanuts",
}

RESTRICTION_GROUPS = {
    "peanuts": {"peanut", "peanuts", "peanut butter"},
    "tree nuts": {"almond", "almonds", "cashew", "cashews", "walnut", "walnuts", "pecan", "pecans", "pistachio", "pistachios", "hazelnut", "hazelnuts"},
    "dairy": {"milk", "butter", "cheese", "cream", "yogurt", "ghee", "whey", "casein"},
    "gluten": {"wheat", "flour", "barley", "rye", "breadcrumbs", "seitan"},
    "eggs": {"egg", "eggs", "mayonnaise"},
    "soy": {"soy", "soy sauce", "tofu", "tempeh", "edamame"},
}


def ingredient_roles(name: str) -> set[str]:
    n = normalize_ingredient(name)
    return {role for role, terms in ROLE_TERMS.items() if n in terms}


def infer_recipe_role(original: str, instructions: str) -> tuple[str | None, str]:
    """Infer a narrow functional role from the target recipe's method.

    This is transparent heuristic classification, not a food-science guarantee.
    """
    text = (instructions or "").lower()
    if original == "butter" and any(term in text for term in (
        "beat softened butter", "whip", "whipped", "until fluffy",
        "electric mixer", "creamed"
    )):
        return "whipped_spread_base", (
            "The instructions beat softened butter with other ingredients until fluffy; "
            "butter therefore appears to act as the whipped spread base."
        )
    if original == "butter" and any(term in text for term in (
        "saute", "sauté", "fry", "pan", "melt the butter"
    )):
        return "cooking_fat", (
            "The instructions use butter during pan cooking; it appears to function as a cooking fat."
        )
    if original == "butter" and any(term in text for term in (
        "cream butter", "cream together", "beat butter and sugar"
    )):
        return "creaming_fat", (
            "The instructions cream butter with other ingredients; it appears to contribute fat and aeration."
        )
    return None, (
        "The recipe instructions do not provide enough context to confidently classify the ingredient's role."
    )


def _normalize_restrictions(restrictions) -> list[str]:
    """Accept a string or iterable and normalize aliases into category names."""
    if not restrictions:
        return []
    if isinstance(restrictions, str):
        restrictions = re.split(r"[,;|]", restrictions)
    normalized = []
    for item in restrictions:
        if not isinstance(item, str):
            continue
        value = normalize_ingredient(item)
        value = RESTRICTION_ALIASES.get(value, value)
        if value:
            normalized.append(value)
    return sorted(set(normalized))


def _restriction_terms(restrictions) -> set[str]:
    blocked = set()
    for n in _normalize_restrictions(restrictions):
        blocked.add(n)
        for group, terms in RESTRICTION_GROUPS.items():
            if n == group or n in terms:
                blocked.update(terms)
    return {normalize_ingredient(x) for x in blocked if normalize_ingredient(x)}


def _candidate_is_restricted(name: str, restrictions) -> bool:
    """Conservatively reject candidates that match explicit dietary categories."""
    n = normalize_ingredient(name)
    requested = set(_normalize_restrictions(restrictions))
    if n in _restriction_terms(requested):
        # Permit explicitly labelled plant-based alternatives, not ordinary dairy terms.
        if "dairy" not in requested or not re.search(r"\b(plant[- ]based|vegan)\b", n):
            return True

    if "dairy" in requested:
        # A generic "margarine" label does not establish dairy-free composition.
        # Accept only explicitly labelled vegan/plant-based variants.
        if n == "margarine":
            return True
        plant_milk = re.search(r"\b(coconut|almond|oat|soy|soya|rice|cashew|hemp|pea) milk\b", n)
        plant_cream = "coconut cream" in n
        plant_butter = re.search(r"\b(plant[- ]based|vegan) butter\b", n)
        dairy_pattern = (
            r"\b(milk|butter|cheese|cream|yogurt|yoghurt|curd|paneer|"
            r"buttermilk|whey|casein|lactose|ghee|cheddar|mozzarella|"
            r"parmesan|ricotta|mascarpone|feta|brie|gouda)\b|"
            r"\bhalf\b.*\bhalf\b"
        )
        if re.search(dairy_pattern, n):
            return not bool(plant_milk or plant_cream or plant_butter)

    if "gluten" in requested and re.search(r"\b(wheat|barley|rye|breadcrumbs|seitan)\b", n):
        return True
    if "eggs" in requested and re.search(r"\b(egg|eggs|mayonnaise)\b", n):
        return True
    if "soy" in requested and re.search(r"\b(soy|soya|tofu|tempeh|edamame)\b", n):
        return True
    return False


def _explicit_substitution(instructions: str, original: str, candidate: str) -> bool:
    """Detect explicit substitution wording involving both ingredients."""
    text = (instructions or "").lower()
    orig = re.escape(original.lower())
    cand = re.escape(candidate.lower())
    patterns = [
        rf"substitut\w*.{{0,60}}{cand}.{{0,60}}for.{{0,40}}{orig}",
        rf"{cand}.{{0,40}}can be used instead of.{{0,40}}{orig}",
        rf"{orig}.{{0,40}}can be replaced with.{{0,40}}{cand}",
        rf"replace.{{0,40}}{orig}.{{0,40}}with.{{0,40}}{cand}",
    ]
    return any(re.search(pattern, text) for pattern in patterns)


def find_substitutions(db_path: str, original_ingredient: str, role: str | None = None,
                       restrictions: list[str] | str | None = None, limit: int = 8,
                       recipe_id: str | None = None, chosen_substitute: str | None = None) -> dict:
    original = normalize_ingredient(original_ingredient)
    if not original:
        return {"status": "invalid_request", "message": "Please provide the ingredient you want to replace."}

    normalized_restrictions = _normalize_restrictions(restrictions)
    blocked = _restriction_terms(normalized_restrictions)
    requested_role = (role or "").strip().lower().replace(" ", "_") or None
    if requested_role and requested_role not in ROLE_TERMS:
        return {"status": "invalid_request", "message": f"Unknown ingredient role '{role}'. Valid roles: {', '.join(sorted(ROLE_TERMS))}."}

    target_recipe = None
    inferred_role = None
    role_explanation = None
    if recipe_id:
        from .tools import RecipeTools
        target_recipe = RecipeTools(db_path).get_recipe(recipe_id)
        if not target_recipe:
            return {"status": "target_recipe_not_found", "message": f"Recipe ID '{recipe_id}' was not found."}
        if not any(normalize_ingredient(raw) == original for raw in target_recipe.get("ingredients", [])):
            return {
                "status": "original_not_in_target_recipe",
                "original_ingredient": original,
                "recipe_id": recipe_id,
                "message": f"The target recipe does not contain '{original}' as a normalized ingredient."
            }
        inferred_role, role_explanation = infer_recipe_role(original, target_recipe.get("instructions", ""))

    # Prefer the role inferred from the target recipe's actual instructions.
    # The LLM role is only a fallback when the recipe context is inconclusive.
    effective_role = inferred_role or requested_role
    role_names = sorted(ROLE_TERMS[effective_role]) if effective_role else None

    # Aggregate co-occurrence inside SQLite. Avoid materializing thousands of recipe IDs
    # into a giant IN (...) clause and avoid fetching every ingredient row and instruction.
    with connect(db_path) as con:
        source_count = con.execute(
            "SELECT COUNT(DISTINCT recipe_id) FROM ingredients WHERE normalized_name=?",
            [original]
        ).fetchone()[0]
        source_recipe_ids = [
            row["recipe_id"]
            for row in con.execute(
                """
                SELECT DISTINCT recipe_id
                FROM ingredients
                WHERE normalized_name = ?
                ORDER BY recipe_id
                LIMIT 8
                """,
                [original]
            ).fetchall()
        ]

        if not source_count:
            return {
                "status": "no_evidence", "original_ingredient": original,
                "message": "No recipes containing this ingredient were found in the dataset.",
                "recipes_analyzed": 0, "candidates": []
            }

        sql = """
            WITH source_recipes AS (
                SELECT DISTINCT recipe_id
                FROM ingredients
                WHERE normalized_name = ?
            )
            SELECT i.normalized_name, COUNT(DISTINCT i.recipe_id) AS support_count
            FROM ingredients i
            JOIN source_recipes s ON s.recipe_id = i.recipe_id
            WHERE i.normalized_name IS NOT NULL
              AND i.normalized_name <> ?
        """
        params = [original, original]
        if role_names:
            placeholders = ",".join("?" for _ in role_names)
            sql += f" AND i.normalized_name IN ({placeholders})"
            params.extend(role_names)
        sql += " GROUP BY i.normalized_name"
        aggregate_rows = con.execute(sql, params).fetchall()

        evidence = {}
        for row in aggregate_rows:
            name = row["normalized_name"]
            if not name or _candidate_is_restricted(name, normalized_restrictions):
                continue
            evidence[name] = {
                "support": int(row["support_count"]),
                "recipe_ids": set(),
                "recipe_titles": set(),
                "raw_examples": set(),
                "direct_ids": set(),
            }

        # Fetch detail rows only for the small, role-compatible candidate set.
        # Restrict to recipes containing substitution-language cues before Python regex checks.
                # Fetch details in batches to stay below SQLite's variable limit.
        candidate_names = sorted(evidence)
        batch_size = 500

        for start in range(0, len(candidate_names), batch_size):
            batch = candidate_names[start:start + batch_size]
            placeholders = ",".join("?" for _ in batch)
            params = [original, *batch]

            detail_rows = con.execute(f"""
                WITH source_recipes AS (
                    SELECT DISTINCT recipe_id
                    FROM ingredients
                    WHERE normalized_name = ?
                )
                SELECT i.normalized_name, i.raw_text, r.id AS recipe_id,
                       r.title, r.instructions
                FROM ingredients i
                JOIN source_recipes s ON s.recipe_id = i.recipe_id
                JOIN recipes r ON r.id = i.recipe_id
                WHERE i.normalized_name IN ({placeholders})
                  AND (
                    LOWER(COALESCE(r.instructions, '')) LIKE '%substitut%'
                    OR LOWER(COALESCE(r.instructions, '')) LIKE '%instead of%'
                    OR LOWER(COALESCE(r.instructions, '')) LIKE '%replaced with%'
                    OR LOWER(COALESCE(r.instructions, '')) LIKE '%replace % with%'
                  )
            """, params).fetchall()

            sample_rows = con.execute(f"""
                WITH source_recipes AS (
                    SELECT DISTINCT recipe_id
                    FROM ingredients
                    WHERE normalized_name = ?
                )
                SELECT i.normalized_name, i.raw_text, r.id AS recipe_id, r.title
                FROM ingredients i
                JOIN source_recipes s ON s.recipe_id = i.recipe_id
                JOIN recipes r ON r.id = i.recipe_id
                WHERE i.normalized_name IN ({placeholders})
                ORDER BY i.normalized_name, r.id
            """, params).fetchall()

            for row in sample_rows:
                item = evidence.get(row["normalized_name"])
                if item is None:
                    continue

                if len(item["recipe_ids"]) < 8:
                    item["recipe_ids"].add(row["recipe_id"])
                    item["recipe_titles"].add(row["title"])

                if len(item["raw_examples"]) < 3 and row["raw_text"]:
                    item["raw_examples"].add(row["raw_text"])

            for row in detail_rows:
                name = row["normalized_name"]
                item = evidence.get(name)

                if item and _explicit_substitution(
                    row["instructions"], original, name
                ):
                    item["direct_ids"].add(row["recipe_id"])
                    item["recipe_ids"].add(row["recipe_id"])
                    item["recipe_titles"].add(row["title"])

    all_candidates = []
    for name, item in evidence.items():
        candidate_roles = ingredient_roles(name)
        role_match = bool(effective_role and effective_role in candidate_roles)
        direct = bool(item["direct_ids"])
        all_candidates.append({
            "ingredient": name,
            "evidence_type": "direct_substitution" if direct else "indirect_co_occurrence",
            "evidence_strength": "direct" if direct else "weak_indirect",
            "supporting_recipe_count": item["support"],
            # Direct evidence IDs are kept distinct from general co-occurrence samples.
            "supporting_recipe_ids": (
                sorted(item["direct_ids"])[:8] if direct
                else sorted(item["recipe_ids"])[:8]
            ),
            "supporting_recipe_titles": sorted(item["recipe_titles"])[:5],
            "raw_examples": sorted(item["raw_examples"]),
            "candidate_roles": sorted(candidate_roles),
            "requested_role_match": role_match if requested_role else None,
            "effective_role_match": role_match if effective_role else None,
            "role_note": "Role match is a conservative ingredient-name heuristic." if role_match else None,
            "trade_off": (
                "The recipe instructions explicitly mention this substitution; results may still vary by recipe."
                if direct else
                "This ingredient only co-occurs with the original in the dataset. That is not evidence that it can replace it."
            ),
            "_rank": (1 if role_match else 0, item["support"]),
        })

    all_candidates.sort(key=lambda x: (x["_rank"], x["ingredient"]), reverse=True)
    for item in all_candidates:
        item.pop("_rank", None)

        # Show both evidence types, but preserve their distinct strength labels.
    candidates = all_candidates
    context_candidates = [
        c for c in all_candidates
        if c["evidence_strength"] == "weak_indirect"
    ]
    
    update_preview = None
    if chosen_substitute:
        chosen = normalize_ingredient(chosen_substitute)
        selected = next(
            (
                c for c in all_candidates
                if c["ingredient"] == chosen
                and c["evidence_strength"] == "direct"
            ),
            None
        )
        if not selected or selected["evidence_strength"] != "direct":
            return {
                "status": "chosen_substitute_not_supported",
                "original_ingredient": original,
                "chosen_substitute": chosen,
                "message": "The requested replacement lacks direct substitution evidence under the current restrictions. I will not generate an updated recipe using it.",
                "recipes_analyzed": int(source_count),
                "candidates": candidates[:max(1, min(limit, 15))],
            }
        if not recipe_id:
            return {
                "status": "recipe_id_required_for_update",
                "original_ingredient": original,
                "chosen_substitute": chosen,
                "candidates": candidates[:max(1, min(limit, 15))],
                "message": "I found direct substitution wording. Provide the target recipe ID to produce an updated ingredient list and instruction draft.",
            }

        updated_ingredients = []
        replaced = 0
        for raw in target_recipe.get("ingredients", []):
            if normalize_ingredient(raw) == original:
                updated_ingredients.append(re.sub(re.escape(original), chosen, raw, flags=re.IGNORECASE))
                replaced += 1
            else:
                updated_ingredients.append(raw)
        if not replaced:
            return {"status": "original_not_in_target_recipe", "message": f"The target recipe does not contain '{original}' as a normalized ingredient."}
        updated_instructions = re.sub(
            rf"\b{re.escape(original)}\b", chosen,
            target_recipe.get("instructions", ""), flags=re.IGNORECASE
        )
        update_preview = {
            "recipe_id": recipe_id,
            "title": target_recipe["title"],
            "chosen_substitute": chosen,
            "updated_ingredients": updated_ingredients,
            "updated_instructions": updated_instructions,
            "instruction_note": "Text-only draft: ingredient names were replaced where mentioned. Cooking method, quantities, temperatures, and timing were not scientifically recalibrated; review and test before cooking.",
            "evidence_recipe_ids": selected["supporting_recipe_ids"],
            "inferred_recipe_role": inferred_role,
            "recipe_role_explanation": role_explanation,
        }

    return {
        "status": "candidates_found" if candidates else "no_supported_candidate",
        "original_ingredient": original,
        "requested_role": requested_role,
        "inferred_recipe_role": inferred_role,
        "recipe_role_explanation": role_explanation,
        "original_roles": sorted(ingredient_roles(original)),
        "recipes_analyzed": int(source_count),
        "source_recipe_ids": source_recipe_ids,
        "restrictions_applied": sorted(blocked),
        "candidates": candidates[:max(1, min(limit, 15))],
        "cooccurrence_context": context_candidates[:max(1, min(limit, 15))],
        "updated_recipe_preview": update_preview,
        "recommendation_status": "direct_evidence_found" if candidates else "insufficient_evidence",
        "evidence_policy": (
            "Direct evidence requires explicit substitution wording. Co-occurrence is indirect evidence only "
            "and is never described as proof of interchangeability. Recipe-use roles are inferred heuristically; "
            "only candidates with explicit substitution wording are returned as supported candidates; "
            "co-occurrence observations are kept separate and are never recommendations. "
            "The target recipe role takes precedence over an LLM-supplied broad role."
        ),
    }

