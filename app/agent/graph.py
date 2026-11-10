from langgraph.graph import StateGraph, START, END
from .state import RecipeState
from .nodes import RecipeNodes


def route_intent(state):
    """Route only to a known workflow; fail safely to UNKNOWN."""
    intent = str(state.get("intent") or "UNKNOWN").upper()
    allowed = {
        "SEARCH",
        "RECIPE_DETAILS",
        "ANALYTICS",
        "INGREDIENT_MATCH",
        "SUBSTITUTION",
        "UNKNOWN",
    }
    return intent if intent in allowed else "UNKNOWN"


def build_graph(tools):
    nodes = RecipeNodes(tools)
    graph = StateGraph(RecipeState)

    graph.add_node("extract_intent", nodes.extract_intent)
    graph.add_node("search", nodes.search)
    graph.add_node("analytics", nodes.analytics)
    graph.add_node("recipe_details", nodes.recipe_details)
    graph.add_node("matching", nodes.matching)
    graph.add_node("substitution", nodes.substitution)
    graph.add_node("unknown", nodes.unknown)
    graph.add_node("render", nodes.render)
    graph.add_node("output_guardrail", nodes.output_guardrail)

    graph.add_edge(START, "extract_intent")

    graph.add_conditional_edges(
        "extract_intent",
        route_intent,
        {
            "SEARCH": "search",
            "RECIPE_DETAILS": "recipe_details",
            "ANALYTICS": "analytics",
            "INGREDIENT_MATCH": "matching",
            "SUBSTITUTION": "substitution",
            "UNKNOWN": "unknown",
        },
    )

    for node_name in (
        "search",
        "recipe_details",
        "analytics",
        "matching",
        "substitution",
        "unknown",
    ):
        graph.add_edge(node_name, "render")

    graph.add_edge("render", "output_guardrail")
    graph.add_edge("output_guardrail", END)

    return graph.compile()
