"""CLI utility to ingest the three Recipe Box JSON files into SQLite."""
import argparse
import json
from recipe_intelligence.ingest import ingest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest the three recipe JSON datasets (epi, fn, ar) into SQLite."
    )
    parser.add_argument("--raw-dir", default="data/raw", help="Directory containing raw JSON files")
    parser.add_argument("--db", default="data/processed/recipes.db", help="Output SQLite database path")
    parser.add_argument("--replace", action="store_true", help="Clear existing tables before ingesting")
    args = parser.parse_args()

    summary = ingest(args.raw_dir, args.db, args.replace)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
