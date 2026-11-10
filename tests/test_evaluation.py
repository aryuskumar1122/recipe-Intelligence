import json
from recipe_intelligence.db import connect
from recipe_intelligence.ingest import ingest
from recipe_intelligence.tools import RecipeTools
from evaluation.evaluate import run_evaluation


def test_evaluation_suite_passes_on_fixture(tmp_path):
    raw=tmp_path/'raw'; raw.mkdir()
    datasets={
      'epi': {'e1': {'title':'Egg Toast','ingredients':['eggs','bread','butter'],'instructions':'Beat eggs.\nCook eggs.\nServe.'},
               'e2': {'title':'Egg Bread Bake','ingredients':['eggs','bread','milk'],'instructions':'Mix.\nBake.'}},
      'fn': {'f1': {'title':'Tomato Pasta','ingredients':['pasta','tomatoes','garlic'],'instructions':'Boil.\nCook sauce.'}},
      'ar': {'a1': {'title':'Egg Salad','ingredients':['eggs','mayonnaise','salt'],'instructions':'Chop.\nMix.'}}
    }
    for source, filename in [('epi','recipes_raw_nosource_epi.json'),('fn','recipes_raw_nosource_fn.json'),('ar','recipes_raw_nosource_ar.json')]:
        (raw/filename).write_text(json.dumps(datasets[source]),encoding='utf-8')
    db=tmp_path/'recipes.db'; ingest(raw,db)
    report=run_evaluation(RecipeTools(db))
    assert report['metrics']['cases_total']==10
    assert report['metrics']['cases_passed']==10
    assert report['metrics']['case_pass_rate']==1.0
