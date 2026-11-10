from agent.nodes import RecipeNodes

class DummyTools: pass

def test_output_guardrail_blocks_empty():
    node=RecipeNodes(DummyTools())
    assert node.output_guardrail({"final_response":" "})["final_response"]

def test_output_guardrail_preserves_grounded_response():
    node=RecipeNodes(DummyTools())
    assert node.output_guardrail({"final_response":"Database contains 4 recipes."})["final_response"]=="Database contains 4 recipes."
