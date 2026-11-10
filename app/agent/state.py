from typing import Any, TypedDict

class RecipeState(TypedDict, total=False):
    user_query: str
    session_id: str
    previous_context: dict[str, Any]
    intent: str
    extracted: dict[str, Any]
    tool_result: dict[str, Any]
    final_response: str
    validation_errors: list[str]
