"""Personalization utilities for user heat‑risk guidance.

This module defines a small evidence‑backed guidance matrix for health
conditions and medication categories.  Each entry maps a key to a tuple of
(guidance_text, evidence_confidence).

The ``interpret_profile`` function looks up the user's health_conditions and
medication_context lists, assembles the guidance strings and returns both the
messages and the weakest evidence confidence level among the items used.

No numeric weighting is performed – the output is purely advisory text.
"""

from typing import List, Tuple, Dict, Optional

# Evidence matrix – in a production system this would be populated from a
# curated knowledge base.  Each entry maps a condition/medication to a guidance
# string and a confidence label ("HIGH", "MEDIUM", "LOW").
HEALTH_GUIDANCE: Dict[str, Tuple[str, str]] = {
    "CVD": (
        "People with cardiovascular disease should stay well‑hydrated, avoid"
        " outdoor activity during peak heat, and monitor pulse if feeling"
        " unwell.",
        "HIGH",
    ),
    "COPD": (
        "Individuals with chronic obstructive pulmonary disease may experience"
        " worsened breathing in high heat; keep indoor environments cool and"
        " use inhalers as prescribed.",
        "MEDIUM",
    ),
    "diuretic": (
        "Diuretic medications increase fluid loss; ensure adequate water"
        " intake and monitor for signs of dehydration.",
        "HIGH",
    ),
    "beta_blocker": (
        "Beta‑blockers can blunt heart‑rate response to heat; avoid strenuous"
        " activity and stay in shaded areas.",
        "MEDIUM",
    ),
    # Additional entries can be added here following the same pattern.
}

def _lookup(key: str) -> Tuple[str, str]:
    """Return guidance and confidence for *key*.

    Raises ``RuntimeError`` if the key is missing – this enforces that every
    used health condition or medication has a verified evidence source.
    """
    if key not in HEALTH_GUIDANCE:
        raise RuntimeError(f"Missing evidence for '{key}'. Add to HEALTH_GUIDANCE.")
    return HEALTH_GUIDANCE[key]

def interpret_profile(
    health_conditions: Optional[List[str]],
    medication_context: Optional[List[str]],
) -> Tuple[List[str], str]:
    """Generate guidance strings and overall confidence.

    The overall confidence is the *lowest* confidence among all matched items.
    If no items are provided, the function returns an empty guidance list and
    ``"HIGH"`` (no specific evidence required).
    """
    guidance: List[str] = []
    confidences: List[str] = []

    for cond in health_conditions or []:
        text, conf = _lookup(cond)
        guidance.append(text)
        confidences.append(conf)

    for med in medication_context or []:
        text, conf = _lookup(med)
        guidance.append(text)
        confidences.append(conf)

    order = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    if confidences:
        lowest = min(confidences, key=lambda c: order.get(c, 0))
    else:
        lowest = "HIGH"
    return guidance, lowest
