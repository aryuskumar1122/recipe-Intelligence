"""Optional qualitative one-shot LLM baseline; no retrieval or recipe tools are used."""
import argparse
import json
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

PROMPTS = [
    "How many recipes are in the supplied recipe collection?",
    "I have eggs and bread. Find recipes, require cheese, and exclude peanuts.",
    "What can replace butter? Cite supporting recipe IDs from the collection.",
    "I have eggs, bread and butter. Also exclude peanuts. Now require cheese too.",
]

SYSTEM = (
    "You are a recipe assistant. You have NOT been given a recipe dataset, database, "
    "or retrieval tools. Do not pretend to know dataset counts, recipe IDs, or "
    "collection-specific evidence. State when the information is unavailable."
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one-shot no-retrieval LLM baseline.")
    parser.add_argument("--output", default="evaluation/results/one_shot_baseline.json")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"))
    args = parser.parse_args()

    client = OpenAI()
    rows = []
    for prompt in PROMPTS:
        response = client.chat.completions.create(
            model=args.model,
            messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
            ],
        )
        rows.append({
            "prompt": prompt,
            "answer": response.choices[0].message.content or "",
        })

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "model": args.model,
                "baseline": "one-shot LLM; no retrieval/tools",
                "results": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved baseline answers to {out}")


if __name__ == "__main__":
    main()
