import json
import pytest
from recipe_intelligence.db import connect
from recipe_intelligence.ingest import ingest
from recipe_intelligence.tools import RecipeTools

@pytest.fixture
def tools(tmp_path):
    raw=tmp_path/"raw"; raw.mkdir()
    data={
      "epi":{"e1":{"title":"Apple Cake","ingredients":["2 cups flour","1 cup butter","1 cup sugar","2 eggs","2 tbsp olive oil","1 tbsp cream"],"instructions":"Cream butter and sugar. Add eggs and flour. Bake."},
             "e2":{"title":"Butter Cookies","ingredients":["butter","flour","sugar"],"instructions":"Mix butter and sugar. Add flour."}},
      "fn":{"f1":{"title":"Olive Oil Cake","ingredients":["olive oil","flour","sugar","eggs"],"instructions":"Whisk olive oil and sugar. Add eggs and flour."}},
      "ar":{"a1":{"title":"Vegan Cake","ingredients":["vegetable oil","flour","sugar"],"instructions":"Mix vegetable oil, sugar and flour."}}
    }
    for source,filename in [("epi","recipes_raw_nosource_epi.json"),("fn","recipes_raw_nosource_fn.json"),("ar","recipes_raw_nosource_ar.json")]:
        (raw/filename).write_text(json.dumps(data[source]))
    db=tmp_path/"db.sqlite"; ingest(raw,db)
    return RecipeTools(db)

def test_substitution_returns_dataset_candidates(tools):
    result=tools.substitutions("butter")
    assert result["status"]=="candidates_found"
    assert result["recipes_analyzed"]==2
    assert any(x["ingredient"]=="flour" for x in result["candidates"])

def test_cooccurrence_is_never_called_direct(tools):
    result=tools.substitutions("butter")
    assert all(x["evidence_strength"]=="weak_indirect" for x in result["candidates"])

def test_role_filter(tools):
    result=tools.substitutions("butter",role="fat_moisture")
    assert result["status"]=="candidates_found"
    assert all("fat_moisture" in x["candidate_roles"] for x in result["candidates"])

def test_restriction_filters_candidate(tools):
    result=tools.substitutions("butter",restrictions=["dairy"])
    assert "cream" not in {x["ingredient"] for x in result["candidates"]}
    assert all(x["ingredient"] not in {"butter","milk","cheese","ghee"} for x in result["candidates"])
    assert result["restrictions_applied"]

def test_target_recipe_does_not_limit_dataset_evidence(tools):
    result=tools.substitutions("butter",recipe_id="epi:e1")
    assert result["recipes_analyzed"]==2
    assert "epi:e1" in result["source_recipe_ids"]

def test_unknown_ingredient_has_no_evidence(tools):
    result=tools.substitutions("dragonfruit")
    assert result["status"]=="no_evidence"

def test_invalid_role_rejected(tools):
    assert tools.substitutions("butter",role="magic") ["status"]=="invalid_request"

def test_empty_original_rejected(tools):
    assert tools.substitutions("")["status"]=="invalid_request"


def test_direct_substitution_language_is_marked_direct(tools):
    from recipe_intelligence.db import connect
    with connect(tools.db_path) as con:
        con.execute("UPDATE recipes SET instructions=? WHERE id=?", ("You can substitute olive oil for butter in this recipe.", "epi:e1"))
    result=tools.substitutions("butter")
    olive=next(x for x in result["candidates"] if x["ingredient"]=="olive oil")
    assert olive["evidence_strength"]=="direct"

def test_updated_recipe_preview_requires_evidence_and_recipe_id(tools):
    # The fixture has no substitution wording by default; add explicit evidence
    # before testing that an evidence-backed preview can be generated.
    with connect(tools.db_path) as con:
        con.execute(
            "UPDATE recipes SET instructions=? WHERE id=?",
            ("You can substitute olive oil for butter in this recipe.", "epi:e1"),
        )
    result=tools.substitutions("butter", recipe_id="epi:e1", chosen_substitute="olive oil")
    assert result["status"]=="candidates_found"
    preview=result["updated_recipe_preview"]
    assert preview["recipe_id"]=="epi:e1"
    assert any("olive oil" in item for item in preview["updated_ingredients"])
    assert "review and test" in preview["instruction_note"]

def test_chosen_substitute_without_evidence_is_rejected(tools):
    result=tools.substitutions("butter", recipe_id="epi:e1", chosen_substitute="dragonfruit")
    assert result["status"]=="chosen_substitute_not_supported"


def test_langgraph_substitution_node_and_renderer(tools):
    from agent.nodes import RecipeNodes
    node=RecipeNodes(tools)
    state={"extracted":{"original_ingredient":"butter","ingredient_role":None,"allergies_or_restrictions":[]}}
    result=node.substitution(state)
    assert result["tool_result"]["kind"]=="substitution"
    rendered=node.render(result)
    assert "Evidence review" in rendered["final_response"]
    assert "Indirect co-occurrence" in rendered["final_response"]

def test_dairy_free_alias_applies_restriction(tools):
    result=tools.substitutions("butter",restrictions=["dairy-free"])
    assert "cream" not in {x["ingredient"] for x in result["candidates"]}
