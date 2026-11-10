"""Dataset ingestion pipeline for the three Recipe Box JSON files."""
import json
import re
from pathlib import Path
from .db import connect
from .normalization import normalize_ingredient

FILES = {
    "epi": "recipes_raw_nosource_epi.json",
    "fn": "recipes_raw_nosource_fn.json",
    "ar": "recipes_raw_nosource_ar.json",
}


def split_steps(instructions: str) -> list[str]:
    """Split instruction text into steps using newline segmentation with sentence fallback."""
    chunks = [
        line.strip()
        for line in (instructions or "").replace("\r", "\n").split("\n")
        if line.strip()
    ]
    if len(chunks) <= 1:
        chunks = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", instructions or "")
            if sentence.strip()
        ]
    return chunks


def ingest(raw_dir: str | Path, db_path: str | Path, replace: bool = False) -> dict:
    """Ingest all three JSON files into SQLite with stable '<source>:<id>' identifiers."""
    raw_dir = Path(raw_dir)
    con = connect(db_path)

    if replace:
        con.execute("DELETE FROM ingredients")
        con.execute("DELETE FROM recipes")

    counts = {}
    for source, filename in FILES.items():
        path = raw_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing dataset file: {path}")

        with path.open(encoding="utf-8") as f:
            records = json.load(f)

        recipe_rows = []
        ingredient_rows = []

        for source_id, item in records.items():
            if not isinstance(item, dict):
                continue
            recipe_id = f"{source}:{source_id}"
            title = str(item.get("title") or "Untitled recipe").strip()
            instructions = str(item.get("instructions") or "")
            steps = split_steps(instructions)

            recipe_rows.append((
                recipe_id,
                source,
                str(source_id),
                title,
                instructions,
                len(steps),
                json.dumps(item, ensure_ascii=False),
            ))

            for pos, raw in enumerate(item.get("ingredients") or []):
                raw_str = str(raw).strip()
                if raw_str:
                    norm = normalize_ingredient(raw_str)
                    if norm:
                        ingredient_rows.append((recipe_id, pos, raw_str, norm))

        con.executemany(
            """
            INSERT INTO recipes (
                id, source, source_id, title, instructions, instruction_steps, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                source = excluded.source,
                source_id = excluded.source_id,
                title = excluded.title,
                instructions = excluded.instructions,
                instruction_steps = excluded.instruction_steps,
                raw_json = excluded.raw_json
            """,
            recipe_rows,
        )
        con.execute("DELETE FROM ingredients WHERE recipe_id LIKE ?", (f"{source}:%",))
        con.executemany(
            """
            INSERT INTO ingredients (recipe_id, position, raw_text, normalized_name)
            VALUES (?, ?, ?, ?)
            """,
            ingredient_rows,
        )
        con.commit()
        counts[source] = len(recipe_rows)

    con.close()
    return {"sources": counts, "total": sum(counts.values())}
