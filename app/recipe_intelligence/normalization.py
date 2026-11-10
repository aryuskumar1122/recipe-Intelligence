"""Conservative ingredient-name normalization.

Strips quantities, measurement units, parenthetical notes, and preparation adjectives
while preserving distinct ingredient identities (e.g., 'rice vinegar' vs 'rice',
'peanut butter' vs 'peanuts').
"""
import re

_UNITS = {
    "cup", "cups", "tablespoon", "tablespoons", "tbsp",
    "teaspoon", "teaspoons", "tsp", "ounce", "ounces", "oz",
    "pound", "pounds", "lb", "lbs", "gram", "grams", "g", "kg",
    "ml", "liter", "liters", "clove", "cloves", "can", "cans",
    "package", "packages", "slice", "slices", "small", "large",
    "medium", "pinch", "dash", "quart", "quarts", "pint", "pints",
}

_PREP = {
    "chopped", "minced", "diced", "sliced", "grated", "shredded",
    "crushed", "divided", "softened", "melted", "beaten", "peeled",
    "seeded", "drained", "rinsed", "optional", "finely", "roughly",
    "coarsely", "freshly", "lightly",
}

_ALIASES = {
    "scallions": "green onion",
    "spring onions": "green onion",
    "green onions": "green onion",
    "chilli": "chili",
    "chillies": "chili",
    "capsicum": "bell pepper",
    "confectioners sugar": "powdered sugar",
    "icing sugar": "powdered sugar",
}

_UNIT_RE = re.compile(
    r"\b(?:" + "|".join(map(re.escape, sorted(_UNITS, key=len, reverse=True))) + r")\b"
)
_PREP_RE = re.compile(
    r"\b(?:" + "|".join(map(re.escape, sorted(_PREP, key=len, reverse=True))) + r")\b"
)
_NUMBER_RE = re.compile(r"\b\d+(?:\s+\d+/\d+|[./]\d+)?\b|\b\d+/\d+\b")
_NOISE_RE = re.compile(r"\b(?:of|and|or|to taste|for garnish|as needed|advertisement)\b")
_NONWORD_RE = re.compile(r"[^a-z\s-]")
_SPACE_RE = re.compile(r"\s+")
_PARENS_RE = re.compile(r"\([^)]*\)")


def normalize_ingredient(value: str) -> str:
    """Return a clean, lowercase canonical ingredient name from a raw ingredient line."""
    s = (value or "").lower().replace("’", "'")
    s = _PARENS_RE.sub(" ", s)
    s = _NUMBER_RE.sub(" ", s)
    s = _UNIT_RE.sub(" ", s)
    s = _PREP_RE.sub(" ", s)
    s = _NOISE_RE.sub(" ", s)
    s = _NONWORD_RE.sub(" ", s)
    s = _SPACE_RE.sub(" ", s).strip(" -")
    return _ALIASES.get(s, s)
