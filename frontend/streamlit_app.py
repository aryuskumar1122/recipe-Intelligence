"""Streamlit chat interface for the Recipe Intelligence FastAPI backend."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from typing import Any

import streamlit as st

st.set_page_config(
    page_title="Recipe Intelligence",
    page_icon="🍲",
    layout="wide",
    initial_sidebar_state="expanded",
)

DEFAULT_API_URL = os.getenv("RECIPE_API_URL", "http://127.0.0.1:8000").rstrip("/")


def request_json(url: str, *, payload: dict[str, Any] | None = None, timeout: int = 90) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="GET" if data is None else "POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
            detail = parsed.get("detail", detail) if isinstance(parsed, dict) else detail
        except json.JSONDecodeError:
            pass
        raise RuntimeError(f"Backend returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Cannot reach the backend at {url}. Start FastAPI first. Details: {exc.reason}") from exc


def show_evidence(evidence: dict[str, Any]) -> None:
    if not evidence:
        return
    kind = evidence.get("kind", "evidence")
    with st.expander(f"Retrieved evidence · {kind.replace('_', ' ').title()}", expanded=False):
        if kind == "search" and evidence.get("recipes"):
            for recipe in evidence["recipes"]:
                st.markdown(f"**{recipe.get('title', 'Untitled')}** · `{recipe.get('id', 'no ID')}`")
                st.caption(f"{recipe.get('instruction_steps', '—')} instruction steps")
        elif kind == "matching":
            matches = evidence.get("matches", [])
            if matches:
                st.markdown("**Eligible matches**")
                for recipe in matches:
                    st.markdown(
                        f"- **{recipe.get('title', 'Untitled')}** (`{recipe.get('id', 'no ID')}`) "
                        f"· score {recipe.get('score', '—')} · {recipe.get('instruction_steps', '—')} steps"
                    )
                    st.caption("Matched: " + ", ".join(recipe.get("matched_ingredients", [])))
                    st.caption("Additional: " + ", ".join(recipe.get("extra_ingredients", [])))
            near = evidence.get("near_misses", [])
            if near:
                st.markdown("**Near-misses (do not satisfy all hard constraints)**")
                for recipe in near:
                    st.write(f"{recipe.get('title')} · `{recipe.get('id')}`")
        elif kind == "substitution":
            for candidate in evidence.get("candidates", []):
                label = "Direct evidence" if candidate.get("evidence_strength") == "direct" else "Indirect evidence"
                st.markdown(f"**{candidate.get('ingredient')}** · {label}")
                st.caption("Supporting recipe IDs: " + ", ".join(candidate.get("supporting_recipe_ids", [])))
                if candidate.get("trade_off"):
                    st.caption(candidate["trade_off"])
        st.json(evidence, expanded=False)


if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state.messages = []
if "api_url" not in st.session_state:
    st.session_state.api_url = DEFAULT_API_URL

with st.sidebar:
    st.title("🍲 Recipe Intelligence")
    st.caption("A recipe assistant grounded in your Recipe Box dataset")
    st.text_input("Backend URL", key="api_url", help="FastAPI address; normally http://127.0.0.1:8000")
    if st.button("Check backend connection", use_container_width=True):
        try:
            health = request_json(f"{st.session_state.api_url.rstrip('/')}/health", timeout=8)
            st.success(f"API connected · {health.get('recipes', 0):,} recipes")
        except Exception as exc:  # show actionable connection/configuration errors in the UI
            st.error(str(exc))
    st.divider()
    st.markdown("**Try an example**")
    examples = {
        "Recipe search": "Find recipes containing chicken and rice.",
        "Dataset analytics": "How many recipes are in the database?",
        "Ingredient matching": "I have eggs, onions and tomatoes. Exclude peanuts and use at most six steps.",
        "Ingredient substitution": "What evidence-based substitutes are there for butter? Show supporting recipe IDs.",
        "Recipe details": "Show me the ingredients and instructions for recipe epi:REPLACE_WITH_ID.",
    }
    selected_example = st.selectbox("Example request", list(examples))
    if st.button("Use example", use_container_width=True):
        st.session_state.pending_prompt = examples[selected_example]
    st.divider()
    st.caption(f"Session: `{st.session_state.session_id[:8]}…`")
    if st.button("＋ New conversation", use_container_width=True):
        st.session_state.session_id = str(uuid.uuid4())
        st.session_state.messages = []
        st.rerun()
    st.caption("Follow-ups share the same session ID while this conversation is open.")

st.title("Recipe Intelligence Assistant")
st.write("Search recipes, ask questions about the collection, match ingredients, or investigate substitutions.")

if not st.session_state.messages:
    st.info("Start with a question below. For follow-ups, keep using this conversation so your session context is retained.")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("intent"):
            st.caption(f"Intent: {message['intent']}")
        if message.get("evidence"):
            show_evidence(message["evidence"])

prompt = st.session_state.pop("pending_prompt", None) or st.chat_input(
    "Ask about recipes, ingredients, analytics or substitutions…"
)
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Searching the recipe collection…"):
            try:
                result = request_json(
                    f"{st.session_state.api_url.rstrip('/')}/chat",
                    payload={"message": prompt, "session_id": st.session_state.session_id},
                )
                answer = result.get("response", "The backend returned an empty response.")
                st.markdown(answer)
                if result.get("intent"):
                    st.caption(f"Intent: {result['intent']}")
                evidence = result.get("evidence") or {}
                show_evidence(evidence)
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "intent": result.get("intent"),
                    "evidence": evidence,
                })
            except Exception as exc:
                error_message = f"I couldn't complete that request. {exc}"
                st.error(error_message)
                st.session_state.messages.append({"role": "assistant", "content": error_message})
    st.rerun()
