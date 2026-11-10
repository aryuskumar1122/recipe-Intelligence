# NOSH — GenAI Intern Assignment

## Demo Conversations & Evaluation Log

This document records five live demo conversations and evaluation results for the NOSH Recipe Intelligence system, using a SQLite database of **125,164 recipes** across `epi`, `fn`, and `ar`.

## Demo 1 — Multi-Turn Recipe Search & Dietary Restriction Refinement

**Task 1: Recipe Search**

**What it demonstrates:**

- Natural-language dish search with stable `<source>:<id>` recipe IDs.
- Session-state persistence across turns.
- Deterministic dietary exclusion filtering.

### Turn 1

**User:** Find a penne pasta recipe.

**Assistant (`Intent: SEARCH`):** Found 8 recipes matching `penne pasta`.

| Recipe                                                                  | Recipe ID                            | Steps |
| ----------------------------------------------------------------------- | ------------------------------------ | ----: |
| Penne Pasta Primavera                                                   | `fn:w2RTSdugzUTK9TT2jYcpQ2xNH8/ms6y` |     4 |
| Creamy Ham and Penne Pasta                                              | `fn:4tITdgG7jS.lgVlCCxBlTiiLq9JCj2G` |     2 |
| Creamy Penne Pasta                                                      | `ar:nvQzTEX.J7/2LmKnF8KjsR6aCqNHGxO` |     2 |
| Drunken Penne Pasta                                                     | `fn:6Vi.RvXGd.fVPiUz10UWjlpt.bzgnXW` |     2 |
| Italian Sausage Penne Pasta with Tomatoes and Peas and Sweet Corn Salad | `fn:Fa0AuDYa4SItG.bL1kA8votemAaTPZ6` |     2 |
| Penne Pasta Salad with Sun Dried Tomatoes, Asparagus and Basil          | `fn:ck/foCIv1g.W0SyPMLF5DWS/ZdeQBRi` |     2 |
| Penne Pasta with Cannellini Beans and Escarole                          | `ar:zwRAInNlhnKD1jMf/HOm5a9oKhjC8Om` |     2 |
| Penne Pesto Pasta Salad                                                 | `ar:O/vIRg8lYa0cKmTwTWHZwOFMj4.cwmG` |     2 |

Users can request a recipe ID to retrieve its full raw ingredient list and instructions.

### Turn 2 — Same session

**User:** I cannot have dairy.

**Assistant (`Intent: SEARCH`):** Retained the active `penne pasta` query and refined it with a dairy exclusion. Eight results were returned, including:

| Recipe                                                                  | Recipe ID                             | Steps |
| ----------------------------------------------------------------------- | ------------------------------------- | ----: |
| Italian Sausage Penne Pasta with Tomatoes and Peas and Sweet Corn Salad | `fn:Fa0AuDYa4SItG.bL1kA8votemAaTPZ6`  |     2 |
| Penne Pasta Salad with Sun Dried Tomatoes, Asparagus and Basil          | `fn:ck/foCIv1g.W0SyPMLF5DWS/ZdeQBRi`  |     2 |
| Penne Pasta with Cannellini Beans and Escarole                          | `ar:zwRAInNlhnKD1jMf/HOm5a9oKhjC8Om`  |     2 |
| Penne Pasta with Spinach and Bacon                                      | `ar:23to8XzUux0FF.g5ZFsqnxvhByMzfJ.`  |     3 |
| Scallops and Penne Pasta in a Saffron Broth                             | `fn:3xGSq4jxwkdB1cabVkvXBRVHv7OxflC`  |    10 |
| Pasta with Arugula and Prosciutto                                       | `epi:QTDsVJLTA5S0iQ2f5MyZvTmv1SN97fi` |     3 |
| Sweet Peppers with Pasta                                                | `epi:Js561739N0VrknmyFjEn6WXbvHDVrJa` |     3 |
| Asparagus and Pistachio Pesto Pasta                                     | `fn:1UQCd1CY/B0TLIA2ROvh.RWlMZ711B2`  |     4 |

**Evaluation:** Five dairy-heavy results from Turn 1 were removed while preserving the original dish query.

**Edge case:** `parmigiano-reggiano` may evade patterns that only match `cheese` or `parmesan`.

**Improvement:** Add aliases such as `parmigiano`, `reggiano`, and `pecorino`, with regression tests.

> Ingredient filtering is not a guarantee of allergy safety; ingredient data and taxonomy coverage may be incomplete.

---

## Demo 2 — Programmatic Analytics & Instruction-Step Ranking

**Task 1: Recipe Analytics**

**What it demonstrates:** SQLite co-occurrence queries, programmatic percentages, transparent denominators, and recipe ranking.

### Turn 1

**User:** How many recipes contain both garlic and onion? What percentage of the dataset is that?

**Assistant (`Intent: ANALYTICS`):**

**10,779** recipes contain both garlic and onion out of **125,164** total recipes.

Calculation:

`(10,779 / 125,164) × 100 = 8.61%`

Ingredient lines are normalized by stripping quantities, units, and preparation words, with singular/plural variants matched.

### Turn 2

**User:** Among recipes containing tomato, which five have the fewest instruction steps?

**Assistant (`Intent: ANALYTICS`):**

| Recipe                      | Recipe ID                            | Steps |
| --------------------------- | ------------------------------------ | ----: |
| 'Cherry' Caprese Salad      | `ar:t2uUbIkPS5/4Zspoxpw8pfjr5XYUzbW` |     1 |
| 'Who Needs Lettuce?' Salad  | `ar:fldTuwcDEVmNTCD6/bhJPqsBE8W79..` |     1 |
| 6 Can Chicken Tortilla Soup | `ar:bl5wNmvCOAjUiIqywj.Z7WUVqnnvaLi` |     1 |
| Antipasti Platter           | `fn:1HpNRMys9LWnNe0YXok6ak1Scg7hidW` |     1 |
| Apricot Salsa               | `ar:Y8.FC4f/DY2QnQ/N2AvUeN2QWpNDGAy` |     1 |

**Evaluation:** Ingredient intersections and percentages are computed programmatically; tomato recipes are sorted by instruction-step segmentation.

**Limitation:** Newline/sentence segmentation estimates instruction steps and may not exactly represent the number of actual cooking steps.

---

## Demo 3 — Ingredient Matching & Multi-Turn Constraint Update

**Task 2: Ingredient-Based Recipe Matching**

**What it demonstrates:**

- Matching recipes against available ingredients.
- Ranking results using ingredient coverage and extra-ingredient penalties.
- Enforcing exclusions and maximum instruction-step limits.
- Updating constraints through follow-up turns.

### Turn 1

**User:** I have eggs, onions, tomatoes, and rice. Suggest five recipes using as many of these as possible, with no peanuts and at most six instruction steps.

**Assistant (`Intent: INGREDIENT_MATCH`):**

Found **15,567 eligible recipes** satisfying all hard constraints. Hard constraints were not relaxed.

Ranking weights:

- 80% available-ingredient coverage
- 15% preferred-ingredient coverage
- 5% fewer-extra-ingredients adjustment
- Ties favour fewer extras, then fewer steps

| Recipe                            | Recipe ID                             |  Score | Steps | Matched ingredients    |
| --------------------------------- | ------------------------------------- | -----: | ----: | ---------------------- |
| Cajun Omelet                      | `fn:gbWxLWhgWPURqi.rRKyGTXq3lrYH866`  | 0.6292 |     4 | eggs, onions, tomatoes |
| Egg in Pergatory                  | `fn:GEZoL1QfXiafQ6YCChc/Kn0bl3Rlk1a`  | 0.6250 |     3 | eggs, onions, tomatoes |
| Pappardelle al Cinghiale          | `fn:I4Q83UQtByHDUVKWFYlTmRuH.f5wRPm`  | 0.6250 |     3 | eggs, onions, tomatoes |
| Corn and Tomato Gratin with Basil | `epi:2d8YTSNRMj38ZlpEa4ilwkqf.mNjrHS` | 0.6167 |     4 | eggs, onions, tomatoes |
| Pipérade with Ham                 | `epi:oFPzpIclk0DaAbZIIqUYMVURAW1bSvi` | 0.6167 |     6 | eggs, onions, tomatoes |

The original response also reports additional required ingredients for each recipe.

**Limitation:** Matching uses normalized ingredient names; it does not verify whether the user's available quantities are sufficient.

### Turn 2 — Follow-up constraint

**User:** Exclude eggs too.

**Assistant (`Intent: INGREDIENT_MATCH`):**

The system retained the active matching context and added eggs to the exclusions.

Found **3,861 eligible recipes**. Hard constraints were not relaxed.

| Recipe                       | Recipe ID                            |  Score | Steps | Matched ingredients |
| ---------------------------- | ------------------------------------ | -----: | ----: | ------------------- |
| This Is Not Rice Pilaf       | `fn:46voFXUvFCiP3186l7F5iXWYj/ctTHu` | 0.5667 |     2 | onions, rice        |
| Irene's Christmas Cheese Dip | `ar:mYHmzo0j/If5B7EunlBttIpxrq8Vdri` | 0.5667 |     3 | onions, tomatoes    |
| Fresh Tomato Sauce           | `ar:psLqq30CVZxZ0r/hFUKdSETrTcO8E7u` | 0.5625 |     2 | onions, tomatoes    |
| Greek Green Beans            | `ar:lvF259.pXw/0fFw6MBePn1A5s9AeSNC` | 0.5625 |     2 | onions, tomatoes    |
| Letcho                       | `ar:bq8roycHyCyRo/2XXBZZMN.Oo0U4xDq` | 0.5625 |     2 | onions, tomatoes    |
| Italian Sausage Dip          | `ar:hsFTzP.EqfZ50tF87hlVc1gytrBLkKG` | 0.5625 |     3 | onions, tomatoes    |
| Pink's Guadalajara Dog       | `fn:unEMFPV9Td6SCj6iWVKs9bgYKU1ovv.` | 0.5625 |     3 | onions, tomatoes    |
| Stewed Escarole with Feta    | `fn:NQqeXYtlCY9ooM5F158Vwbd3Gtp/EfW` | 0.5625 |     3 | onions, tomatoes    |
| Lechon Special               | `fn:mjqKdoq1nvqji9iMVoFukBpUV6xk6Gu` | 0.5625 |     5 | onions, tomatoes    |
| Bulgur Pilaf with Lamb       | `ar:Uzp7/JtLgzCW5UCFb.YUAJRspUHHb2K` | 0.5625 |     6 | onions, tomatoes    |

The eligible count is the number satisfying hard constraints; the table is a ranked sample, not the entire result set.

---

## Demo 4 — Hard-Constraint No-Match & Near-Miss Separation

**Task 2: Ingredient-Based Recipe Matching**

**What it demonstrates:** The system does not silently relax hard constraints to force recommendations. It separates valid matches from near-misses.

**User:** I have eggs and bread. Require blue cheese, exclude butter, and use at most 1 instruction step.

**Assistant (`Intent: INGREDIENT_MATCH`):**

No recipe satisfies all hard constraints. Hard constraints were not relaxed.

**Closest near-misses:**

| Recipe                           | Recipe ID                            | Steps | Missing requirement | Excluded ingredient present |
| -------------------------------- | ------------------------------------ | ----: | ------------------- | --------------------------- |
| Cinnamon-Accented French Toast   | `ar:PKwJ4cvUrUsPtwa4iRZeN8leJ.dekcq` |     2 | blue cheese         | none                        |
| Ultimate French Toast            | `ar:u9JP3SEPXnrRuxBG1kDoJOzgI0vd4L6` |     2 | blue cheese         | none                        |
| French Egg and Bacon Sandwich    | `ar:UkuEfb35I3tblipeso/lqRbZXMI7AZe` |     3 | blue cheese         | none                        |
| Black Bean Quinoa Veggie Burgers | `ar:Us7ZMHN6U9zn4kvBR9ZUIgF5Ms2anye` |     3 | blue cheese         | none                        |
| Vanilla Banana French Toast      | `ar:nmjd4ucM3sdTnUE0Lmi4Iv0fWkP100a` |     3 | blue cheese         | none                        |

**Evaluation:** No valid match was returned, which is correct.

**Improvement identified:** Every listed near-miss also exceeds the maximum-one-step constraint. Improve near-miss diagnostics so they report **all** violated constraints, for example `step limit exceeded (2 > 1)`, in addition to missing required ingredients and excluded ingredients.

---

## Demo 5 — Evidence-Based Substitution & Weak/Indirect Evidence Handling

**Task 3: Ingredient Substitution**

**What it demonstrates:**

- Dataset-backed evidence retrieval.
- Distinction between direct substitution evidence and indirect co-occurrence.
- Transparent communication of uncertainty.
- Refusal to generate unsupported substitutions.

### Turn 1

**User:** What can replace butter in its fat_moisture role while excluding dairy? Cite supporting recipe IDs.

**Assistant (`Intent: SUBSTITUTION`):**

Analysed **16,908 recipes** containing butter.

The following candidates were found through indirect co-occurrence. Their appearance alongside butter is not proof that they can replace it.

| Candidate     | Co-occurrence count | Evidence               |
| ------------- | ------------------: | ---------------------- |
| olive oil     |               1,738 | Indirect co-occurrence |
| vegetable oil |                 806 | Indirect co-occurrence |
| shortening    |                 291 | Indirect co-occurrence |
| oil           |                  86 | Indirect co-occurrence |
| coconut oil   |                  20 | Indirect co-occurrence |

Examples of supporting recipe IDs:

- **Olive oil:** `ar:..VDFobAHiAa0127h.N784Y2pnZyBZK`, `ar:.OAdY10DI5tfAmzqGzUPa9LFljbCnXm`, `ar:.R0qzJitnTUaKXUg2hxrO2x0F5iGTee`, `ar:.R6T6.IzD5Sj7DGV4bKH4dt9XFO/6be`
- **Vegetable oil:** `ar:.3k1IaoxRnfbOwSSoXUYJJWnD5leLcK`, `ar:.FHL/F00uH2fqTBUeVQDzT5eR/zH4b2`, `ar:.IKm6tCQjVzEv.hfySi9ar32BmkTVOS`
- **Shortening:** `ar:.BTs.eOEhX2i78OFelR803H649VbbDW`, `ar:.FntUfiyuBwQGW2cqaACIFacG2Uowki`, `ar:.p6s1noF/acup5tKb.G0sbPpYIUOCjK`

**Limitation:** Co-occurrence does not establish substitutability, equivalent quantities, or medical/allergy safety. These are evidence leads, not guaranteed one-to-one replacements.

### Turn 2 — Unsupported replacement request

**User:** Update recipe `ar:.R6T6.IzD5Sj7DGV4bKH4dt9XFO/6be` by replacing butter with dragonfruit.

**Assistant (`Intent: SUBSTITUTION`):**

The requested replacement lacked direct substitution evidence under the current restrictions. The system declined to generate an updated recipe using it.

**Evaluation:** The system did not misrepresent indirect co-occurrence as proof and refused an unsupported recipe modification.

---

## Automated Test & Evaluation Summary

### Pytest unit and guardrail suite

```text
collected 39 items

tests/test_core.py ....................... (23 passed)
tests/test_evaluation.py .                 (1 passed)
tests/test_guardrails.py ..                (2 passed)
tests/test_substitutions.py .............  (13 passed)

39 passed in 3.42s
```

### Deterministic 10-case invariant evaluation

Run:

```bash
python evaluation/evaluate.py
```

Result:

```json
{
  "cases_passed": 10,
  "cases_total": 10,
  "case_pass_rate": 1.0,
  "hard_constraint_violation_rate": 0.0,
  "by_task": {
    "analytics": { "passed": 2, "total": 2 },
    "matching": { "passed": 5, "total": 5 },
    "search": { "passed": 1, "total": 1 },
    "substitution": { "passed": 2, "total": 2 }
  }
}
```

| Metric                                             |  Result |
| -------------------------------------------------- | ------: |
| Pytest tests passed                                | 39 / 39 |
| Invariant evaluation cases passed                  | 10 / 10 |
| Invariant case pass rate                           |    100% |
| Hard-constraint violation rate in evaluation suite |      0% |
| Recipes in database                                | 125,164 |

The 100% rate applies to the defined 10-case evaluation suite; it is not a guarantee that every possible request, ingredient alias, or constraint combination has been tested.

---

## Architecture & Responsibility Boundaries

| Component                            | Responsibility                                                                                             |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------------- |
| LLM / agent orchestration            | Understand natural-language requests, identify intent, manage conversational workflow, formulate responses |
| Python application logic             | Normalize inputs, apply constraints, validate outputs, calculate scores, coordinate operations             |
| SQLite                               | Store and retrieve recipes, ingredients, instructions, and dataset evidence                                |
| Deterministic matching and analytics | Filter hard constraints, rank candidates, calculate statistics, estimate instruction-step counts           |
| Guardrails                           | Prevent silent hard-constraint relaxation and unsupported substitution claims                              |
| Evaluation suite                     | Verify expected behaviour, invariants, and regressions                                                     |

**Core design principle:** Use the LLM for language understanding and orchestration; use deterministic Python and SQL for filtering, calculations, ranking, and validation.

## Known Limitations & Follow-Up Improvements

1. **Ingredient taxonomy:** Add regional and language-specific aliases, including `parmigiano-reggiano`, `parmigiano`, `reggiano`, and `pecorino`.
2. **Dietary safety:** Ingredient-name filtering is not a medical or allergy-safety guarantee; source metadata may be incomplete or ambiguous.
3. **Quantity sufficiency:** Matching checks normalized ingredient names, not whether available quantities are sufficient.
4. **Instruction-step estimation:** Newline/sentence segmentation is an approximation of actual cooking steps.
5. **Near-miss diagnostics:** Report every violated hard constraint, including maximum-step violations.
6. **Substitution evidence:** Keep indirect co-occurrence clearly labelled; do not infer functional replacement, quantities, or safety without stronger evidence.
7. **Evaluation coverage:** Expand beyond 10 invariant cases with aliases, compound ingredients, multi-turn combinations, malformed inputs, and adversarial constraint combinations.

## Demo Checklist

- [x] Run the application and confirm the SQLite recipe database is available.
- [x] Demo 1: show dairy restriction refining the existing penne search.
- [x] Demo 2: explain that counts and percentages are computed deterministically.
- [x] Demo 3: show the follow-up exclusion of eggs.
- [x] Demo 4: explain why no valid match is returned when hard constraints cannot be satisfied.
- [x] Demo 5: explain why co-occurrence is not proof of substitutability.
- [x] Run the pytest suite.
- [x] Run `python evaluation/evaluate.py` and show the evaluation summary.

## Final Summary

These demonstrations cover recipe search, multi-turn dietary refinement, deterministic analytics, ingredient-based matching, hard-constraint handling, and evidence-aware substitution over a 125,164-recipe dataset.

The system separates language understanding from operations that require predictable behaviour: the LLM interprets and orchestrates the conversation, while Python and SQLite perform filtering, calculations, ranking, and validation. The reported results show that all 39 current pytest tests and all 10 defined invariant cases passed.
