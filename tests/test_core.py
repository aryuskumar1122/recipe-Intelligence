import json
import pytest
from recipe_intelligence.db import connect
from recipe_intelligence.ingest import ingest
from recipe_intelligence.tools import RecipeTools

@pytest.fixture
def tools(tmp_path):
    raw=tmp_path/"raw"; raw.mkdir()
    datasets={
      "epi":{"e1":{"title":"Egg Toast","ingredients":["2 eggs","2 slices bread","1 tsp butter"],"instructions":"Beat eggs.\nCook eggs.\nServe."},
             "e2":{"title":"Peanut Noodles","ingredients":["noodles","peanut butter","soy sauce"],"instructions":"Boil noodles. Mix sauce."}},
      "fn":{"f1":{"title":"Tomato Pasta","ingredients":["pasta","tomatoes","garlic"],"instructions":"Boil pasta.\nCook sauce."}},
      "ar":{"a1":{"title":"Simple Egg Salad","ingredients":["eggs","mayonnaise","salt"],"instructions":"Chop eggs. Mix ingredients."}}
    }
    for source,filename in [("epi","recipes_raw_nosource_epi.json"),("fn","recipes_raw_nosource_fn.json"),("ar","recipes_raw_nosource_ar.json")]:
        (raw/filename).write_text(json.dumps(datasets[source]))
    db=tmp_path/"db.sqlite"
    assert ingest(raw,db)["total"]==4
    return RecipeTools(db)

def test_count(tools):
    assert tools.count()["recipe_count"]==4

def test_search(tools):
    assert tools.search("egg")

def test_search_requires_tokens(tools):
    assert tools.search("peanut noodles")[0]["title"]=="Peanut Noodles"

def test_recipe_keeps_original_ingredients(tools):
    r=tools.get_recipe("epi:e1")
    assert r["ingredients"][0]=="2 eggs"
    assert r["title"]=="Egg Toast"

def test_common_ingredients(tools):
    assert tools.common_ingredients(5)

def test_stats(tools):
    result=tools.ingredient_stats()
    assert result["recipes_analyzed"]==4
    assert result["average"]>0

def test_cooccurrence(tools):
    assert tools.cooccurrence("eggs")

def test_fewest_steps(tools):
    assert tools.fewest_steps("eggs")

def test_matching_returns_match(tools):
    result=tools.match(["eggs","bread"])
    assert result["status"]=="matches_found"
    assert result["matches"][0]["id"]=="epi:e1"

def test_required_is_hard(tools):
    result=tools.match(["eggs","bread"],required_ingredients=["blue cheese"])
    assert result["status"]=="no_valid_match"
    assert result["hard_constraints_relaxed"] is False

def test_excluded_is_hard(tools):
    result=tools.match(["eggs","bread"],excluded_ingredients=["eggs"])
    assert all("eggs" not in r["ingredients"] for r in result["matches"])

def test_preferred_does_not_change_eligibility(tools):
    a=tools.match(["eggs","bread"])
    b=tools.match(["eggs","bread"],preferred_ingredients=["butter"])
    assert a["eligible_count"]==b["eligible_count"]

def test_max_steps_is_hard(tools):
    result=tools.match(["eggs","bread"],max_steps=1)
    assert all(r["instruction_steps"]<=1 for r in result["matches"])

def test_empty_available_invalid(tools):
    assert tools.match([])["status"]=="invalid_request"

def test_near_miss_separate(tools):
    result=tools.match(["eggs","bread"],required_ingredients=["cheese"])
    assert result["matches"]==[]
    assert result["near_misses"]


def test_matching_excludes_zero_overlap(tools):
    result=tools.match(["eggs","bread"])
    assert all(r["matched_ingredients"] for r in result["matches"])


def test_search_natural_language_ignores_filler(tools):
    result = tools.search("Find recipes containing eggs and bread.")
    assert result
    assert result[0]["title"] == "Egg Toast"


def test_search_natural_language_applies_without_exclusion(tools):
    result = tools.search("Find recipes containing eggs and bread without peanuts.")
    assert result
    assert all(r["title"] != "Peanut Noodles" for r in result)


def test_search_explicit_exclusion_argument(tools):
    result = tools.search("Find recipes containing eggs", excluded_ingredients=["peanuts"])
    assert result
    assert all(r["title"] != "Peanut Noodles" for r in result)


def test_search_does_not_match_substrings_in_compound_ingredients(tools):
    from recipe_intelligence.db import connect
    with connect(tools.db_path) as con:
        con.execute(
            "INSERT INTO recipes(id,source,source_id,title,instructions,instruction_steps,raw_json) "
            "VALUES(?,?,?,?,?,?,?)",
            ("fn:incidental", "fn", "incidental", "Stock and Vinegar Soup",
             "Simmer ingredients.", 1, json.dumps({"ingredients": [], "instructions": "Simmer ingredients."}))
        )
        con.executemany(
            "INSERT INTO ingredients(recipe_id,position,raw_text,normalized_name) VALUES(?,?,?,?)",
            [("fn:incidental", 0, "chicken stock", "chicken stock"),
             ("fn:incidental", 1, "rice vinegar", "rice vinegar")]
        )
        con.execute(
            "INSERT INTO recipes(id,source,source_id,title,instructions,instruction_steps,raw_json) "
            "VALUES(?,?,?,?,?,?,?)",
            ("fn:chicken-rice", "fn", "chicken-rice", "Chicken and Rice Bowl",
             "Cook and serve.", 2, json.dumps({"ingredients": [], "instructions": "Cook and serve."}))
        )
        con.executemany(
            "INSERT INTO ingredients(recipe_id,position,raw_text,normalized_name) VALUES(?,?,?,?)",
            [("fn:chicken-rice", 0, "chicken breasts", "chicken breasts"),
             ("fn:chicken-rice", 1, "rice", "rice")]
        )

    results = tools.search("Find recipes containing chicken and rice")
    ids = {r["id"] for r in results}
    assert "fn:chicken-rice" in ids
    assert "fn:incidental" not in ids


def test_search_rice_does_not_match_rice_vinegar_or_rice_noodles(tools):
    from recipe_intelligence.db import connect
    with connect(tools.db_path) as con:
        for rid, ingredient in [("fn:vinegar", "rice vinegar"), ("fn:noodles", "rice noodles")]:
            con.execute(
                "INSERT INTO recipes(id,source,source_id,title,instructions,instruction_steps,raw_json) "
                "VALUES(?,?,?,?,?,?,?)",
                (rid, "fn", rid, "Unrelated Dish " + rid, "Cook.", 1,
                 json.dumps({"ingredients": [], "instructions": "Cook."}))
            )
            con.execute(
                "INSERT INTO ingredients(recipe_id,position,raw_text,normalized_name) VALUES(?,?,?,?)",
                (rid, 0, ingredient, ingredient)
            )
    assert tools.search("rice") == []


def test_search_preserves_compound_ingredient_phrase(tools):
    from recipe_intelligence.db import connect
    with connect(tools.db_path) as con:
        con.execute(
            "INSERT INTO recipes(id,source,source_id,title,instructions,instruction_steps,raw_json) "
            "VALUES(?,?,?,?,?,?,?)",
            ("fn:rice-vinegar", "fn", "rice-vinegar", "Sushi Dressing",
             "Mix.", 1, json.dumps({"ingredients": [], "instructions": "Mix."}))
        )
        con.execute(
            "INSERT INTO ingredients(recipe_id,position,raw_text,normalized_name) VALUES(?,?,?,?)",
            ("fn:rice-vinegar", 0, "rice vinegar", "rice vinegar")
        )
    assert tools.search("rice vinegar")[0]["id"] == "fn:rice-vinegar"


def test_search_parses_multiple_exclusions(tools):
    from recipe_intelligence.db import connect
    with connect(tools.db_path) as con:
        con.execute(
            "INSERT INTO recipes(id,source,source_id,title,instructions,instruction_steps,raw_json) "
            "VALUES(?,?,?,?,?,?,?)",
            ("fn:egg-bread-peanut", "fn", "egg-bread-peanut", "Egg Bread",
             "Cook.", 1, json.dumps({"ingredients": [], "instructions": "Cook."}))
        )
        con.executemany(
            "INSERT INTO ingredients(recipe_id,position,raw_text,normalized_name) VALUES(?,?,?,?)",
            [("fn:egg-bread-peanut", 0, "eggs", "eggs"),
             ("fn:egg-bread-peanut", 1, "bread", "bread"),
             ("fn:egg-bread-peanut", 2, "peanut butter", "peanut butter")]
        )
    results = tools.search("Find recipes with eggs and bread without peanuts and dairy")
    assert all(r["id"] != "fn:egg-bread-peanut" for r in results)
