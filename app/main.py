"""FastAPI application entrypoint and multi-turn session manager."""
"""FastAPI application entrypoint and multi-turn session manager."""
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

# Add the `app/` directory itself to sys.path so `recipe_intelligence` and `agent`
# resolve everywhere (including inside app/agent/nodes.py on Windows reloader workers)
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from recipe_intelligence.tools import RecipeTools
from agent.graph import build_graph

load_dotenv()

DB_PATH = os.getenv("DATABASE_PATH", "data/processed/recipes.db")
app = FastAPI(title="Recipe Intelligence API", version="1.0.0")
tools = RecipeTools(DB_PATH)
recipe_graph = build_graph(tools)

# Process-local session store retaining active constraints across follow-up turns.
SESSIONS: dict[str, dict] = {}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    response: str
    intent: str
    evidence: dict


@app.get("/health")
def health() -> dict:
    try:
        count = tools.count()["recipe_count"]
    except Exception:
        count = 0
    return {"status": "ok", "database_path": DB_PATH, "recipes": count}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    session_id = request.session_id or str(uuid.uuid4())
    previous = SESSIONS.get(session_id, {})

    start = time.perf_counter()
    try:
        result = recipe_graph.invoke({
            "user_query": request.message,
            "session_id": session_id,
            "previous_context": previous,
        })
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    elapsed = time.perf_counter() - start
    print(f"[CHAT] intent={result.get('intent')} elapsed={elapsed:.2f}s")

    extracted = result.get("extracted", {})
    intent = result.get("intent", "UNKNOWN")

    if intent == "SEARCH":
        SESSIONS[session_id] = {
            "last_intent": "SEARCH",
            "search_query": extracted.get("search_query") or request.message,
            "excluded_ingredients": extracted.get("excluded_ingredients") or [],
            "top_n": extracted.get("top_n"),
        }
    elif intent == "INGREDIENT_MATCH":
        SESSIONS[session_id] = {
            "last_intent": "INGREDIENT_MATCH",
            **{
                k: extracted.get(k)
                for k in (
                    "available_ingredients",
                    "required_ingredients",
                    "excluded_ingredients",
                    "preferred_ingredients",
                    "max_steps",
                )
            },
        }
    elif intent == "SUBSTITUTION":
        SESSIONS[session_id] = {
            "last_intent": "SUBSTITUTION",
            **{
                k: extracted.get(k)
                for k in (
                    "original_ingredient",
                    "ingredient_role",
                    "allergies_or_restrictions",
                    "target_recipe_id",
                    "chosen_substitute",
                )
            },
        }
    elif extracted.get("is_follow_up"):
        SESSIONS[session_id] = previous
    else:
        SESSIONS[session_id] = {}

    return ChatResponse(
        session_id=session_id,
        response=result.get("final_response", ""),
        intent=intent,
        evidence=result.get("tool_result", {}),
    )
