"""Text normalization and alias resolution for MediFind (Phase 4)."""

from __future__ import annotations

import re

# Common abbreviations & bilingual synonyms observed in IRPD + customer queries
DEFAULT_TERM_ALIASES: dict[str, str] = {
    "pcm": "paracetamol",
    "amox": "amoxicillin",
    "asam mefenamat": "mefenamic acid",
    "tab": "tablet",
    "tb": "tablet",
    "kapl": "tablet",
    "kaplet": "tablet",
    "kaps": "capsule",
    "kapsul": "capsule",
    "cap": "capsule",
    "caps": "capsule",
    "syr": "syrup",
    "sirup": "syrup",
    "salep": "cream",
    "krim": "cream",
    "inh": "inhaler",
    "inj": "injection",
}


def normalize_text(
    query: str,
    custom_aliases: dict[str, str] | None = None,
) -> str:
    """Normalize a raw customer medicine query.

    Steps:
    1. Lowercase and strip surrounding whitespace.
    2. Convert comma decimals (e.g. '0,5' -> '0.5') and remove noise punctuation.
    3. Standardize dosage spacing (e.g. '500 mg' -> '500mg', '2.5 %' -> '2.5%').
    4. Expand known abbreviations and Indonesian/English form aliases.
    """
    if not query:
        return ""

    text = query.lower().strip()

    # Convert European/Indonesian decimal commas between digits: 0,5 -> 0.5
    text = re.sub(r"(\d),(\d)", r"\1.\2", text)

    # Keep alphanumeric, spaces, dots, slashes, and percent signs
    text = re.sub(r"[^a-z0-9\s./%]", " ", text)

    # Collapse multiple spaces
    text = re.sub(r"\s+", " ", text).strip()

    # Standardize unit spacing: "500 mg" -> "500mg", "2.5 %" -> "2.5%"
    text = re.sub(
        r"\b(\d+(?:\.\d+)?)\s*(mg\b|mcg\b|g\b|gr\b|ml\b|%)",
        lambda m: f"{m.group(1)}{'g' if m.group(2) == 'gr' else m.group(2)}",
        text,
    )

    # Multi-word phrase alias replacement first
    merged_aliases = dict(DEFAULT_TERM_ALIASES)
    if custom_aliases:
        merged_aliases.update({k.lower(): v.lower() for k, v in custom_aliases.items()})

    for phrase, target in merged_aliases.items():
        if " " in phrase and phrase in text:
            text = re.sub(rf"\b{re.escape(phrase)}\b", target, text)

    # Token-level alias expansion
    tokens = text.split()
    expanded = [merged_aliases.get(tok, tok) for tok in tokens]
    return " ".join(expanded)
