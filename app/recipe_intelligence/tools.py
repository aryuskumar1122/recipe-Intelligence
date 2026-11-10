"""Deterministic SQLite recipe domain tools for search, analytics, matching, and substitutions."""
import json
import re
from pathlib import Path
from .db import connect
from .normalization import normalize_ingredient
from .ingest import split_steps


class RecipeTools:
    """Provides deterministic SQLite queries for recipe retrieval, statistics, and matching."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._ensure()

    def _ensure(self) -> None:
        with connect(self.db_path):
            pass

    def _rows(self, sql: str, params: tuple | list = ()) -> list[dict]:
        with connect(self.db_path) as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    # -------------------------------------------------------------------------
    # Analytics & Dataset Statistics
    # -------------------------------------------------------------------------

    def count(self) -> dict:
        """Return the total number of ingested recipes."""
        row = self._rows("SELECT COUNT(*) AS n FROM recipes")[0]
        return {
            "recipe_count": row["n"],
            "recipes_analyzed": row["n"],
            "scope": "all ingested recipes",
        }

    def ingredient_combination_stats(self, ingredients: list[str]) -> dict:
        """Compute exact count and dataset percentage of recipes containing all listed ingredients."""
        normalized = list(dict.fromkeys(
            normalize_ingredient(x)
            for x in (ingredients or [])
            if normalize_ingredient(x)
        ))

        if len(normalized) < 2:
            return {
                "status": "invalid_request",
                "message": "Provide at least two distinct ingredients.",
            }

        all_variants: list[list[str]] = [self._search_variants(ing) for ing in normalized]

        with connect(self.db_path) as con:
            total = con.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
            candidate_sets = []
            for variants in all_variants:
                placeholders = ",".join("?" for _ in variants)
                rows = con.execute(
                    f"SELECT DISTINCT recipe_id FROM ingredients WHERE normalized_name IN ({placeholders})",
                    variants,
                ).fetchall()
                candidate_sets.append({r["recipe_id"] for r in rows})

            matched = len(set.intersection(*candidate_sets)) if candidate_sets else 0

        return {
            "status": "ok",
            "ingredients": normalized,
            "matching_recipes": matched,
            "total_recipes": total,
            "percentage": round(matched / total * 100, 2) if total else 0.0,
            "calculation": f"({matched} / {total}) * 100",
            "normalization_note": (
                "Ingredient lines are normalized by stripping quantities, units, and "
                "preparation words, and matched across singular/plural variants."
            ),
        }

    def common_ingredients(self, limit: int = 15) -> list[dict]:
        """Return the most frequent normalized ingredients across distinct recipes."""
        capped_limit = max(1, min(limit, 50))
        return self._rows(
            """
            SELECT normalized_name AS ingredient, COUNT(DISTINCT recipe_id) AS recipe_count
            FROM ingredients
            WHERE normalized_name <> ''
            GROUP BY normalized_name
            ORDER BY recipe_count DESC, ingredient
            LIMIT ?
            """,
            (capped_limit,),
        )

    def ingredient_stats(self) -> dict:
        """Compute average and median counts for both ingredients and instruction steps per recipe."""
        rows = self._rows(
            """
            SELECT
                r.id,
                r.instruction_steps,
                COUNT(i.id) AS ingredient_count
            FROM recipes r
            LEFT JOIN ingredients i
                ON i.recipe_id = r.id
                AND TRIM(i.normalized_name) <> ''
            GROUP BY r.id
            """
        )

        if not rows:
            return {
                "recipes_analyzed": 0,
                "average": None,
                "median": None,
                "average_steps": None,
                "median_steps": None,
                "metric": "ingredient-list entries and instruction steps per recipe",
            }

        ing_counts = sorted(row["ingredient_count"] for row in rows)
        step_counts = sorted(row["instruction_steps"] for row in rows)
        n = len(rows)

        def _median(vals: list[int]) -> float | int:
            if n % 2 == 1:
                return vals[n // 2]
            return (vals[n // 2 - 1] + vals[n // 2]) / 2

        return {
            "recipes_analyzed": n,
            "average": round(sum(ing_counts) / n, 2),
            "median": _median(ing_counts),
            "average_steps": round(sum(step_counts) / n, 2),
            "median_steps": _median(step_counts),
            "metric": "ingredient-list entries per recipe",
        }

    def cooccurrence(self, ingredient: str, limit: int = 15) -> list[dict]:
        """Return normalized ingredients that most frequently co-occur with the given ingredient."""
        target = normalize_ingredient(ingredient)
        capped_limit = max(1, min(limit, 50))
        return self._rows(
            """
            SELECT
                i2.normalized_name AS ingredient,
                COUNT(DISTINCT i1.recipe_id) AS cooccurrence_count
            FROM ingredients i1
            JOIN ingredients i2 ON i1.recipe_id = i2.recipe_id
            WHERE i1.normalized_name = ? AND i2.normalized_name <> ?
            GROUP BY i2.normalized_name
            ORDER BY cooccurrence_count DESC, ingredient
            LIMIT ?
            """,
            (target, target, capped_limit),
        )

    def fewest_steps(self, ingredient: str, limit: int = 10) -> list[dict]:
        """Rank recipes containing the given ingredient by fewest instruction steps."""
        term = f"%{normalize_ingredient(ingredient)}%"
        capped_limit = max(1, min(limit, 30))
        return self._rows(
            """
            SELECT DISTINCT r.id, r.title, r.instruction_steps
            FROM recipes r
            JOIN ingredients i ON i.recipe_id = r.id
            WHERE i.normalized_name LIKE ?
            ORDER BY r.instruction_steps ASC, r.title ASC
            LIMIT ?
            """,
            (term, capped_limit),
        )

    # -------------------------------------------------------------------------
    # Recipe Search & Detail Lookup
    # -------------------------------------------------------------------------

    @staticmethod
    def _search_terms(query: str) -> tuple[list[str], list[str]]:
        """Extract positive search terms and explicit exclusions from a natural-language query."""
        text = (query or "").lower().replace("’", "'")
        text = re.sub(r"[^a-z0-9,\s-]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()

        exclusion_patterns = (
            r"\bwithout\s+(.+?)(?=\s+but\s+|$)",
            r"\bexcluding\s+(.+?)(?=\s+but\s+|$)",
            r"\bexclude\s+(.+?)(?=\s+but\s+|$)",
            r"\bno\s+(.+?)(?=\s+but\s+|$)",
        )
        exclusions = []
        for pattern in exclusion_patterns:
            for match in list(re.finditer(pattern, text)):
                exclusion_phrase = match.group(1).strip()
                exclusions.extend(
                    part.strip()
                    for part in re.split(r"\s+(?:and|or)\s+|[,;]+", exclusion_phrase)
                    if part.strip()
                )
                text = text[:match.start()] + " " + text[match.end():]

        stop_phrases = (
            "find me", "find", "show me", "show", "search for", "look for",
            "recipes", "recipe", "containing", "contains", "contain", "with",
            "using", "use", "please", "in the collection", "in collection",
            "from the dataset", "from dataset", "that have", "which have",
            "i want", "i need", "give me", "get me", "but", "a", "an", "the",
        )
        for phrase in sorted(stop_phrases, key=len, reverse=True):
            text = re.sub(r"\b" + re.escape(phrase) + r"\b", " ", text)

        chunks = re.split(r"\s+(?:and|or|plus)\s+|[,;]+", text)
        terms = []
        for chunk in chunks:
            term = normalize_ingredient(chunk)
            if term and term not in {"but", "also", "please"}:
                terms.append(term)

        compounds = {
            "rice vinegar", "rice wine", "chicken stock", "chicken broth",
            "rice flour", "rice noodles", "coconut milk", "olive oil",
            "soy sauce", "tomato paste", "baking powder", "baking soda",
            "cream cheese", "peanut butter", "bread crumbs",
        }
        expanded = []
        for term in terms:
            if " " in term and term not in compounds:
                expanded.extend(term.split())
            else:
                expanded.append(term)

        return list(dict.fromkeys(expanded)), exclusions

    @staticmethod
    def _search_variants(term: str) -> list[str]:
        """Return small, explicit equivalence sets without conflating distinct products."""
        variants = {term}
        if term in {"chicken", "chicken breast", "chicken breasts"}:
            variants.update({
                "chicken", "chicken breast", "chicken breasts",
                "chicken thigh", "chicken thighs", "chicken leg",
                "chicken legs", "chicken drumstick", "chicken drumsticks",
                "whole chicken",
            })
        elif term == "rice":
            variants.update({
                "rice", "white rice", "brown rice", "basmati rice",
                "jasmine rice", "long grain rice", "short grain rice",
                "wild rice",
            })
        elif term in {"egg", "eggs"}:
            variants.update({"egg", "eggs"})
        elif term in {"tomato", "tomatoes"}:
            variants.update({"tomato", "tomatoes"})
        elif term in {"onion", "onions"}:
            variants.update({
                "onion", "onions", "yellow onion", "red onion",
                "white onion", "green onion",
            })
        elif term in {"garlic", "garlic cloves"}:
            variants.update({"garlic", "garlic cloves"})
        elif term in {"peanut", "peanuts"}:
            variants.update({"peanut", "peanuts", "peanut butter"})
        return sorted(variants)

    @staticmethod
    def _title_has_term(title: str, term: str) -> bool:
        normalized = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
        phrase = re.sub(r"[^a-z0-9]+", " ", term.lower()).strip()
        return bool(phrase and re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", normalized))

    @staticmethod
    def _is_excluded_ingredient(ingredient: str, exclusions: set[str]) -> bool:
        """Check whether a normalized ingredient violates explicit or dietary-group exclusions."""
        name = ingredient.lower().strip()

        if "dairy" in exclusions:
            plant_milk = re.search(
                r"\b(coconut|almond|oat|soy|soya|rice|cashew|hemp|pea) milk\b",
                name,
            )
            plant_cream = re.search(r"\bcoconut cream\b", name)
            nut_butter = re.search(
                r"\b(peanut|almond|cashew|sunflower|seed|cocoa) butter\b",
                name,
            )
            dairy_patterns = [
                r"\bmilk\b", r"\bbutter\b", r"\bcheese\b", r"\bcream\b",
                r"\byogurt\b", r"\byoghurt\b", r"\bcurd\b", r"\bpaneer\b",
                r"\bbuttermilk\b", r"\bwhey\b", r"\bcasein\b", r"\blactose\b",
                r"\bghee\b", r"\bcheddar\b", r"\bmozzarella\b", r"\bparmesan\b",
                r"\bricotta\b", r"\bmascarpone\b", r"\bfeta\b", r"\bbrie\b", r"\bgouda\b",
            ]
            is_dairy = any(re.search(pattern, name) for pattern in dairy_patterns)
            if re.search(r"\bhalf\b.*\bhalf\b", name):
                return True

            if is_dairy:
                is_plant_alternative = bool(
                    (plant_milk and not re.search(r"\bbutter\b|\bcheese\b", name))
                    or (plant_cream and not re.search(r"\bmilk\b|\bbutter\b|\bcheese\b", name))
                    or (nut_butter and not re.search(r"\bmilk\b|\bcheese\b", name))
                )
                if not is_plant_alternative:
                    return True

        for exclusion in exclusions:
            if exclusion == "dairy":
                continue
            if exclusion == "milk" and re.search(r"\bhalf\b.*\bhalf\b", name):
                return True
            for variant in RecipeTools._search_variants(exclusion):
                pattern = r"(?<!\w)" + re.escape(variant) + r"(?!\w)"
                if re.search(pattern, name):
                    return True

        return False

    def search(
        self,
        query: str,
        limit: int = 8,
        excluded_ingredients: list[str] | None = None,
    ) -> list[dict]:
        """Search recipes using indexed ingredient lookups, title matching, and exclusion filtering."""
        terms, extracted_exclusions = self._search_terms(query)
        exclusions = list(excluded_ingredients or []) + extracted_exclusions

        if not terms:
            return []

        normalized_exclusions = {
            normalize_ingredient(str(item))
            for item in exclusions
            if normalize_ingredient(str(item))
        }

        term_variants = [self._search_variants(term) for term in terms]
        term_candidate_sets = []

        with connect(self.db_path) as con:
            for term, variants in zip(terms, term_variants):
                placeholders = ",".join("?" for _ in variants)
                ingredient_rows = con.execute(
                    f"""
                    SELECT DISTINCT recipe_id
                    FROM ingredients
                    WHERE normalized_name IN ({placeholders})
                    """,
                    variants,
                ).fetchall()
                ingredient_ids = {row["recipe_id"] for row in ingredient_rows}

                title_rows = con.execute(
                    "SELECT id FROM recipes WHERE LOWER(title) LIKE ?",
                    ("%" + term.lower() + "%",),
                ).fetchall()
                title_ids = {row["id"] for row in title_rows}

                term_candidate_sets.append(ingredient_ids | title_ids)

            candidate_ids = set.intersection(*term_candidate_sets)
            if not candidate_ids:
                return []

            candidates = []
            candidate_list = list(candidate_ids)
            batch_size = 400

            for start in range(0, len(candidate_list), batch_size):
                batch = candidate_list[start:start + batch_size]
                placeholders = ",".join("?" for _ in batch)
                rows = con.execute(
                    f"""
                    SELECT id, title, source, instructions, instruction_steps
                    FROM recipes
                    WHERE id IN ({placeholders})
                    """,
                    batch,
                ).fetchall()
                candidates.extend(dict(row) for row in rows)

            ingredient_map: dict[str, set[str]] = {}
            for start in range(0, len(candidate_list), batch_size):
                batch = candidate_list[start:start + batch_size]
                placeholders = ",".join("?" for _ in batch)
                rows = con.execute(
                    f"""
                    SELECT recipe_id, normalized_name
                    FROM ingredients
                    WHERE recipe_id IN ({placeholders})
                    """,
                    batch,
                ).fetchall()
                for row in rows:
                    ingredient_map.setdefault(row["recipe_id"], set()).add(
                        row["normalized_name"]
                    )

        ranked = []
        for row in candidates:
            names = ingredient_map.get(row["id"], set())

            if normalized_exclusions and any(
                self._is_excluded_ingredient(name, normalized_exclusions)
                for name in names
            ):
                continue

            title_hits = sum(self._title_has_term(row["title"], term) for term in terms)
            ingredient_hits = sum(bool(names.intersection(variants)) for variants in term_variants)

            term_hits = [
                self._title_has_term(row["title"], term) or bool(names.intersection(variants))
                for term, variants in zip(terms, term_variants)
            ]
            if not all(term_hits):
                continue

            row["search_score"] = title_hits * 3 + ingredient_hits * 2
            row["matched_terms"] = terms
            row["sample_ingredients"] = sorted(names)[:6]
            ranked.append(row)

        ranked.sort(
            key=lambda r: (
                -r["search_score"],
                r["instruction_steps"],
                r["title"],
            )
        )
        return ranked[:max(1, min(limit, 20))]

    def get_recipe(self, recipe_id: str) -> dict | None:
        """Retrieve a full recipe record including original ingredients and split steps."""
        rows = self._rows(
            "SELECT id, title, source, instructions, instruction_steps, raw_json FROM recipes WHERE id = ?",
            (recipe_id,),
        )
        if not rows:
            return None
        row = rows[0]
        raw = json.loads(row.pop("raw_json"))
        row["ingredients"] = raw.get("ingredients", [])
        row["steps"] = split_steps(row["instructions"])
        return row

    # -------------------------------------------------------------------------
    # Ingredient-Based Recipe Matching
    # -------------------------------------------------------------------------

    def match(
        self,
        available_ingredients: list[str],
        required_ingredients: list[str] | None = None,
        excluded_ingredients: list[str] | None = None,
        preferred_ingredients: list[str] | None = None,
        limit: int = 10,
        near_miss_limit: int = 5,
        max_steps: int | None = None,
    ) -> dict:
        """Rank recipes by available ingredients while strictly enforcing hard constraints."""
        available = {
            normalize_ingredient(x)
            for x in (available_ingredients or [])
            if normalize_ingredient(x)
        }
        required = {
            normalize_ingredient(x)
            for x in (required_ingredients or [])
            if normalize_ingredient(x)
        }
        excluded = {
            normalize_ingredient(x)
            for x in (excluded_ingredients or [])
            if normalize_ingredient(x)
        }
        preferred = {
            normalize_ingredient(x)
            for x in (preferred_ingredients or [])
            if normalize_ingredient(x)
        }

        if not available:
            return {
                "status": "invalid_request",
                "message": "Provide at least one available ingredient.",
            }

        with connect(self.db_path) as con:
            recipes = con.execute(
                """
                SELECT
                    r.id,
                    r.title,
                    r.instructions,
                    r.instruction_steps,
                    GROUP_CONCAT(DISTINCT i.normalized_name) AS ingredient_names
                FROM recipes r
                LEFT JOIN ingredients i ON i.recipe_id = r.id
                GROUP BY r.id
                """
            ).fetchall()

            ranked = []
            near = []

            for r in recipes:
                names = set((r["ingredient_names"] or "").split(",")) - {""}
                matched = available & names
                missing = required - names
                pref = preferred & names
                blocked = {
                    name
                    for name in names
                    if self._is_excluded_ingredient(name, excluded)
                }
                extras = names - available

                row = {
                    "id": r["id"],
                    "title": r["title"],
                    "instruction_steps": r["instruction_steps"],
                    "matched_ingredients": sorted(matched),
                    "missing_required_ingredients": sorted(missing),
                    "excluded_ingredients_present": sorted(blocked),
                    "preferred_ingredients_matched": sorted(pref),
                    "extra_ingredients": sorted(extras),
                    "extra_ingredient_count": len(extras),
                    "coverage": len(matched) / len(available),
                    "ingredients": sorted(names),
                }

                violations = (
                    not matched
                    or missing
                    or blocked
                    or (max_steps is not None and r["instruction_steps"] > max_steps)
                )

                if violations:
                    if matched:
                        near.append(row)
                    continue

                pref_score = (len(pref) / len(preferred)) if preferred else 0.0
                extra_penalty = min(len(extras) / 12, 1.0)

                row["score"] = round(
                    max(
                        0.0,
                        0.80 * row["coverage"]
                        + 0.15 * pref_score
                        + 0.05 * (1.0 - extra_penalty),
                    ),
                    4,
                )
                ranked.append(row)

            ranked.sort(
                key=lambda x: (
                    -x["score"],
                    -len(x["matched_ingredients"]),
                    x["extra_ingredient_count"],
                    x["instruction_steps"],
                    x["title"],
                )
            )
            near.sort(
                key=lambda x: (
                    -len(x["matched_ingredients"]),
                    len(x["missing_required_ingredients"]) + len(x["excluded_ingredients_present"]),
                    x["instruction_steps"],
                )
            )

        return {
            "status": "matches_found" if ranked else "no_valid_match",
            "eligible_count": len(ranked),
            "hard_constraints_relaxed": False,
            "quantity_note": (
                "Ingredient matches are evaluated at the normalized name level; "
                "quantity sufficiency is not verified against raw text."
            ),
            "constraints": {
                "required": sorted(required),
                "excluded": sorted(excluded),
                "max_steps": max_steps,
            },
            "scoring": (
                "80% available-ingredient coverage, "
                "15% preferred-ingredient coverage, "
                "5% fewer-extra-ingredients adjustment; "
                "ties favor fewer extras then fewer steps"
            ),
            "matches": ranked[:max(1, min(limit, 20))],
            "near_misses": near[:max(0, min(near_miss_limit, 20))],
        }

    # -------------------------------------------------------------------------
    # Evidence-Based Ingredient Substitutions
    # -------------------------------------------------------------------------

    def substitutions(
        self,
        original_ingredient: str,
        role: str | None = None,
        restrictions: list[str] | str | None = None,
        limit: int = 8,
        recipe_id: str | None = None,
        chosen_substitute: str | None = None,
    ) -> dict:
        """Retrieve evidence-backed substitution candidates and optional recipe adaptation drafts."""
        from .substitutions import find_substitutions

        return find_substitutions(
            self.db_path,
            original_ingredient,
            role,
            restrictions,
            limit,
            recipe_id,
            chosen_substitute,
        )
