# 🍲 Recipe Intelligence
### An Evidence-Grounded Conversational Recipe Assistant

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![SQLite](https://img.shields.io/badge/Database-SQLite-003B57)](https://www.sqlite.org/)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B)](https://streamlit.io/)

**Recipe Intelligence** is a conversational AI application that searches, analyzes, matches, and adapts recipes using the Recipe Box dataset.

The central design principle is simple:

> **Answers about the dataset should be supported by retrieved evidence and reproducible computations, not generated guesses.**

Instead of relying on an LLM to perform every operation, the system combines LLM-based language understanding and agent orchestration with deterministic Python and SQLite operations.

It is designed to support multi-turn conversations, preserve relevant user constraints, explain its results, and acknowledge uncertainty when the available evidence is insufficient.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Assignment Objectives](#assignment-objectives)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Dataset](#dataset)
- [Getting Started](#getting-started)
- [Running the Application](#running-the-application)
- [Using the Chatbot](#using-the-chatbot)
- [API Documentation](#api-documentation)
- [Evaluation and Testing](#evaluation-and-testing)
- [Design Decisions](#design-decisions)
- [Limitations and Safety](#limitations-and-safety)
- [Project Structure](#project-structure)
- [Future Improvements](#future-improvements)

---

## Project Overview

Recipe Intelligence addresses three major problems:

1. Finding relevant recipes from a large collection using natural-language requests.
2. Finding recipes that can be prepared using ingredients already available to the user.
3. Adapting existing recipes using evidence from related recipes in the dataset.

The application uses an agentic workflow to interpret requests, maintain relevant context, select appropriate operations, and generate grounded responses.

However, the LLM is not treated as the source of truth for recipe information.

| Responsibility | Implementation |
|---|---|
| Natural-language understanding | OpenAI API |
| Agent orchestration | LangGraph |
| Recipe retrieval | Python + SQLite |
| Ingredient normalization | Deterministic Python |
| Ingredient matching | Deterministic ranking |
| Dataset analytics | SQL/Python calculations |
| Substitution evidence | Local recipe analysis |
| API | FastAPI |
| User interface | Streamlit |

---

## Assignment Objectives

The project addresses all three tasks in the GenAI Intern assignment.

### Task 1 — Recipe Search and Factual Q&A

Users can search recipes using dish names, ingredients, and natural-language descriptions.

The system supports:

- Searching recipes by title and ingredients.
- Retrieving recipe details using stable recipe IDs.
- Returning original ingredient lists and instructions.
- Refining an earlier search using follow-up restrictions.
- Answering dataset questions through programmatic calculations.
- Reporting the filters and number of records used in aggregate queries.

Example:

```text
User: Find me a penne pasta recipe.

Assistant: Here are matching recipes...

User: I cannot have dairy.

Assistant: I'll apply the dairy restriction to the
previous search and check the retrieved ingredient lists.
```

Statistical questions are calculated from the relevant database records rather than estimated by the language model.

Supported analytical use cases include:

- Recipe counts.
- Ingredient frequency.
- Average and median ingredient counts.
- Ranking recipes by instruction-step count.
- Ingredient-based filtered statistics.

### Task 2 — Ingredient-Based Recipe Matching

Users can provide ingredients they already have and specify constraints.

The matching system:

- Normalizes ingredient names where justified.
- Identifies matched ingredients.
- Identifies additional required ingredients.
- Applies hard exclusions.
- Supports maximum instruction-step constraints.
- Ranks eligible recipes using explainable criteria.
- Separates eligible matches from alternatives that violate constraints.

Example:

```text
User: I have eggs, onions, tomatoes, and rice.
Find five recipes, exclude peanuts, and use
no more than six instruction steps.
```

The system evaluates existing recipes rather than inventing new ones.

Hard constraints are not silently relaxed to produce more results.

Ingredient quantities are only compared when the underlying data supports a reliable comparison. Otherwise, the result is treated as a name-level match.

### Task 3 — Evidence-Based Ingredient Substitution

The substitution workflow investigates possible alternatives using the local recipe dataset as its primary evidence source.

It considers:

- The ingredient being replaced.
- Its potential role in the recipe.
- Related recipes and ingredient combinations.
- Direct versus indirect substitution evidence.
- User restrictions and excluded ingredients.
- Possible changes in taste, texture, and preparation.

Evidence is classified rather than presented as equally reliable.

**Direct evidence:** The dataset contains an explicit substitution relationship.

**Indirect evidence:** Related recipes contain a possible alternative, but do not explicitly establish that it replaces the original ingredient.

The system should not claim that an ingredient is medically safe merely because it appears in a recipe.

If the evidence is insufficient, the assistant should communicate that uncertainty rather than fabricate a substitution.

---

## Key Features

| Feature | Description |
|---|---|
| Conversational interaction | Supports follow-up questions within a session |
| Stable recipe identifiers | Preserves source-specific recipe IDs |
| Context retention | Carries relevant restrictions across turns |
| Deterministic analytics | Calculates statistics using actual records |
| Ingredient normalization | Handles justified naming variations |
| Explainable matching | Shows matched and missing ingredients |
| Hard-constraint enforcement | Prevents silent relaxation of exclusions |
| Evidence-aware substitutions | Distinguishes direct and indirect evidence |
| Guardrails | Reduces unsupported or misleading responses |
| Reproducible evaluation | Includes evaluation cases and a review rubric |

---

## System Architecture

The application follows a hybrid architecture combining LLM reasoning with deterministic tools.

```mermaid
flowchart TD
    A[User] --> B[Streamlit Interface]
    B --> C[FastAPI Backend]
    C --> D[LangGraph Orchestrator]
    D --> E[Intent and Constraint Extraction]
    E --> F{Request Type}
    F --> G[Recipe Search]
    F --> H[Ingredient Matching]
    F --> I[Dataset Analytics]
    F --> J[Substitution Analysis]
    G --> K[Python and SQLite Tools]
    H --> K
    I --> K
    J --> K
    K --> L[Evidence and Validation]
    L --> M[Response Generation]
    M --> N[User]
```

### Why use LangGraph?

LangGraph provides structured orchestration for the chatbot.

Instead of treating every request as a single prompt, the application organizes processing into distinct stages.

This makes it easier to:

- Route requests to appropriate operations.
- Maintain state across conversational turns.
- Separate language understanding from data operations.
- Introduce validation and guardrails.
- Extend the workflow with additional tools.

### Why deterministic Python and SQLite?

An LLM can interpret a question, but it should not guess the number of recipes containing an ingredient or invent recipe records.

For example:

```text
User: How many recipes contain garlic and onion?
```

The system should:

1. Interpret the requested ingredients.
2. Normalize their names.
3. Filter the relevant database records.
4. Count the matching recipes.
5. Calculate the percentage using the correct denominator.
6. Return the result with its calculation context.

This makes the result reproducible and verifiable.

---

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11+ | Main programming language |
| OpenAI API | Natural-language understanding |
| LangGraph | Agent workflow orchestration |
| FastAPI | Backend API |
| SQLite | Recipe storage and querying |
| Streamlit | Conversational frontend |
| Pydantic | Request and response validation |
| uv | Dependency and environment management |
| Pytest | Automated testing |

---

## Dataset

The application uses the Recipe Box dataset.

**Official dataset:**  
https://eightportions.com/datasets/Recipes/

All three JSON files are required.

Download the dataset files and place them inside:

```text
data/
└── raw/
    ├── recipes_raw_nosource_epi.json
    ├── recipes_raw_nosource_fn.json
    └── recipes_raw_nosource_ar.json
```

The original dataset records are preserved with stable source-prefixed identifiers:

- `epi:`
- `fn:`
- `ar:`

The ingestion pipeline converts the JSON records into a locally queryable SQLite database.

**Important:** The raw dataset files and generated database are not included in the Git repository. The evaluator should download the dataset independently and run the ingestion command.

---

## Getting Started

Follow these steps to run the project on a fresh machine.

### Prerequisites

Install the following:

- Python 3.11 or later.
- Git.
- uv.
- An OpenAI API key.

Install uv if it is not already available:

**Windows PowerShell**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**Linux / macOS**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Verify the installations:

```bash
python --version
uv --version
git --version
```

### 1. Clone the repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
```

Move into the project directory:

```bash
cd recipe-intelligence
```

### 2. Install dependencies

```bash
uv sync
```

This installs the dependencies defined in `pyproject.toml` and uses the lockfile to reproduce the project environment.

### 3. Configure environment variables

Create a `.env` file in the project root.

Copy the example configuration:

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**Linux / macOS**

```bash
cp .env.example .env
```

Configure the values:

```env
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=your_configured_model
DATABASE_PATH=data/processed/recipes.db
```

Use the model configured and supported by your OpenAI API account.

Never commit your `.env` file or expose your API key.

### 4. Download and prepare the dataset

Download the three JSON files from:

https://eightportions.com/datasets/

Place them in:

```text
data/raw/
```

Make sure the filenames match the dataset filenames listed above.

### 5. Build the SQLite database

Run the ingestion script:

```powershell
uv run python ingest_data.py
```

The ingestion process reads all three source files and creates the processed SQLite database.

Expected output location:

```text
data/processed/recipes.db
```

If you want to rebuild the database from scratch and the ingestion command supports replacement:

```powershell
uv run python ingest_data.py --replace
```

---

## Running the Application

The project uses two processes: the FastAPI backend and the Streamlit frontend.

### Terminal 1 — Start FastAPI

From the project root:

```powershell
uv run python -m uvicorn main:app --app-dir .\app --reload
```

The backend will be available at:

```text
http://127.0.0.1:8000
```

Check the health endpoint:

```text
http://127.0.0.1:8000/health
```

### Terminal 2 — Start Streamlit

Open a second terminal in the project root:

```powershell
uv run streamlit run frontend/streamlit_app.py
```

Open the local Streamlit URL displayed in the terminal, normally:

```text
http://localhost:8501
```

You can now interact with Recipe Intelligence through the chat interface.

---

## Using the Chatbot

Here are example conversations to explore the application.

### Recipe Search

```text
Find recipes containing chicken and rice.
```

### Follow-up Restriction

```text
Exclude dairy from those results.
```

### Dataset Analytics

```text
How many recipes contain both garlic and onion?
```

### Ingredient Matching

```text
I have eggs, onions, tomatoes, and rice.
Find recipes using as many of these as possible.
Exclude peanuts and limit the recipes to six steps.
```

### Ingredient Substitution

```text
I want to replace cream in a pasta recipe.
Find supporting examples from the local dataset.
```

### Follow-up Modification

```text
Also exclude butter.
```

These examples demonstrate the intended workflow. Exact outputs depend on the dataset records and the evidence available for each request.

---

## API Documentation

FastAPI automatically exposes interactive API documentation.

Once the backend is running, visit:

**Swagger UI**

```text
http://127.0.0.1:8000/docs
```

**ReDoc**

```text
http://127.0.0.1:8000/redoc
```

### Main Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Check backend and database health |
| POST | `/chat` | Submit a conversational request |

Example chat request:

```json
{
  "message": "Find recipes containing tomatoes",
  "session_id": "demo-session-001"
}
```

The chat endpoint returns the assistant response together with relevant intent and evidence information according to the API response schema.

---

## Evaluation and Testing

The project includes a reproducible evaluation scaffold and automated tests.

The evaluation focuses on:

- Recipe retrieval correctness.
- Ingredient normalization.
- Aggregate calculation correctness.
- Hard-constraint compliance.
- Ingredient matching and ranking.
- Substitution evidence quality.
- Handling of unsupported requests.

### Run automated tests

```bash
uv run pytest -q
```

### Run the evaluation suite

```bash
uv run python -m evaluation.evaluate
```

### One-shot LLM baseline

The project also includes a one-shot LLM baseline for qualitative comparison.

The baseline answers without the same dataset retrieval and deterministic tool workflow. This helps demonstrate why a retrieval- and computation-grounded approach is more appropriate for factual recipe questions.

See:

```text
evaluation/
├── baseline_one_shot.py
├── cases.json
├── evaluate.py
└── rubric.md
```

Evaluation results should be interpreted alongside the test cases and rubric. Passing automated tests does not establish that every natural-language request or substitution is correct.

---

## Design Decisions

### 1. LLMs interpret; tools verify

The language model is responsible for understanding natural-language requests and helping route them through the workflow.

Database facts, filtering, ranking, and statistical calculations remain deterministic.

### 2. Hard constraints are non-negotiable

A recipe that violates an explicitly stated exclusion should not be presented as an eligible match.

Near-matches, if displayed, must be identified separately and their violations explained.

### 3. Evidence is not the same as equivalence

Two ingredients appearing together in related recipes does not prove that one can replace the other.

The system distinguishes explicit substitution evidence from indirect recipe-based evidence.

### 4. Context should preserve relevant constraints

Follow-up messages should refine the active request instead of discarding previously stated restrictions.

### 5. Uncertainty is an acceptable answer

If the dataset does not contain sufficient evidence, the assistant should explain what is missing instead of producing a plausible but unsupported answer.

---

## Limitations and Safety

The project intentionally avoids claiming information that the source data cannot establish.

- Exact nutrition values are not inferred from ingredient lists.
- Cooking times are not invented when unavailable.
- Ingredient quantities are not assumed to be interchangeable.
- Recipe co-occurrence is not proof of substitution equivalence.
- Recipe text alone cannot establish allergy safety.
- Ingredient normalization can have edge cases and should be treated conservatively.
- Conversational session context is process-local unless a persistent session store is configured.
- Dataset coverage depends on the three source JSON files supplied during ingestion.

For allergy-related requests, the application should not replace professional medical guidance or product-label verification.

---

## Project Structure

```text
recipe-intelligence/
│
├── app/
│   ├── main.py
│   │
│   ├── agent/
│   │   ├── state.py
│   │   ├── schemas.py
│   │   ├── nodes.py
│   │   └── graph.py
│   │
│   └── recipe_intelligence/
│       ├── normalization.py
│       ├── db.py
│       ├── ingest.py
│       ├── tools.py
│       └── substitutions.py
│
├── frontend/
│   └── streamlit_app.py
│
├── evaluation/
│   ├── baseline_one_shot.py
│   ├── cases.json
│   ├── evaluate.py
│   ├── rubric.md
│   └── results/
│
├── tests/
│   ├── test_core.py
│   ├── test_evaluation.py
│   ├── test_guardrails.py
│   └── test_substitutions.py
│
├── data/
│   ├── raw/
│   └── processed/
│
├── ingest_data.py
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
└── README.md
```

---

## Future Improvements

Potential extensions include:

- Persistent conversation memory using a dedicated session store.
- More advanced ingredient entity resolution.
- Improved quantity-aware ingredient matching.
- More comprehensive substitution-role reasoning.
- Optional external evidence retrieval with source citations.
- More extensive multi-turn evaluation.
- Docker-based deployment.
- CI workflows for automated testing.

---

## AI Tool Usage Disclosure

AI coding assistants were used as development support for architecture discussion, implementation assistance, debugging, documentation, and test design.

The core engineering decisions, implementation, and evaluation should be understood and explainable by the project author. The application is designed around explicit data retrieval, deterministic computation, and evidence validation rather than relying on generated answers alone.

---

## Author

**Recipe Intelligence — GenAI Intern Assignment**

Built with Python, LangGraph, OpenAI, FastAPI, SQLite, and Streamlit.

