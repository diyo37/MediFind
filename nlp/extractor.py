"""Medicine attribute extraction using regex and optional spaCy EntityRuler (Phase 4)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from nlp.normalizer import normalize_text

# Regex patterns for pharmaceutical attributes
STRENGTH_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?(?:mg\b|mcg\b|g\b|ml\b|%)(?:/\d+(?:\.\d+)?(?:ml\b|mg\b))?",
    re.IGNORECASE,
)

DOSAGE_FORM_MAP: dict[str, str] = {
    "tablet": "Tablet",
    "capsule": "Capsule",
    "syrup": "Syrup",
    "cream": "Cream",
    "inhaler": "Inhaler",
    "injection": "Injection",
    "drops": "Drops",
    "suppository": "Suppository",
    "supp": "Suppository",
}

RELEASE_TYPE_MAP: dict[str, str] = {
    "sr": "Sustained Release",
    "er": "Extended Release",
    "xr": "Extended Release",
    "cr": "Controlled Release",
    "dr": "Delayed Release",
    "retard": "Sustained Release",
    "sustained": "Sustained Release",
    "extended": "Extended Release",
    "delayed": "Delayed Release",
}


@dataclass
class ExtractedQuery:
    """Structured representation of a normalized medicine search query."""

    raw_query: str
    normalized_query: str
    name_query: str
    strength: str | None
    dosage_form: str | None
    release_type: str | None


def _build_optional_spacy_nlp():
    """Build an optional spaCy EntityRuler pipeline if spaCy is installed."""
    try:
        import spacy
    except ImportError:
        return None

    nlp = spacy.blank("en")
    ruler = nlp.add_pipe("entity_ruler")
    patterns = [
        {"label": "DOSAGE_FORM", "pattern": form}
        for form in DOSAGE_FORM_MAP
    ] + [
        {"label": "RELEASE_TYPE", "pattern": rel}
        for rel in RELEASE_TYPE_MAP
    ]
    ruler.add_patterns(patterns)
    return nlp


_SPACY_NLP = _build_optional_spacy_nlp()


def extract_attributes(raw_query: str) -> ExtractedQuery:
    """Normalize query and extract strength, dosage_form, release_type, and clean name."""
    normalized = normalize_text(raw_query)

    strength: str | None = None
    dosage_form: str | None = None
    release_type: str | None = None

    # 1. Extract strength via regex
    strength_match = STRENGTH_PATTERN.search(normalized)
    if strength_match:
        strength = strength_match.group(0).lower()

    # 2. Optional spaCy EntityRuler pass for form/release
    if _SPACY_NLP is not None:
        doc = _SPACY_NLP(normalized)
        for ent in doc.ents:
            if ent.label_ == "DOSAGE_FORM" and dosage_form is None:
                dosage_form = DOSAGE_FORM_MAP.get(ent.text.lower())
            elif ent.label_ == "RELEASE_TYPE" and release_type is None:
                release_type = RELEASE_TYPE_MAP.get(ent.text.lower())

    # 3. Regex/token fallback for dosage_form and release_type
    tokens = normalized.split()
    remaining_tokens: list[str] = []
    for tok in tokens:
        if strength and tok == strength:
            continue
        if tok in DOSAGE_FORM_MAP:
            dosage_form = dosage_form or DOSAGE_FORM_MAP[tok]
            continue
        if tok in RELEASE_TYPE_MAP:
            release_type = release_type or RELEASE_TYPE_MAP[tok]
            continue
        remaining_tokens.append(tok)

    name_query = " ".join(remaining_tokens).strip() or normalized

    return ExtractedQuery(
        raw_query=raw_query,
        normalized_query=normalized,
        name_query=name_query,
        strength=strength,
        dosage_form=dosage_form,
        release_type=release_type,
    )
