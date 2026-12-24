# backend/app/services/scoring.py
"""
Attention level — an explicit, inspectable rule instead of keyword matching.

The old approach marked anything mentioning "indemnity" as HIGH and anything
mentioning "illegal" as CRITICAL. Words are not consequences. Here the model
rates each finding on independent dimensions (0–3) and this module — plain
code, unit-tested — turns those into an attention level.

Severity and confidence are deliberately separate: a potentially serious
finding with weak evidence stays visible ("worth a closer look") but is
labelled as uncertain rather than hidden or overstated.

Lexa intentionally does NOT compute a single numeric "contract health score".
Such a number implies a validated methodology that does not exist yet.
"""

DIMENSIONS = (
    "financial_exposure",        # how much money could be at stake for the user
    "scope",                     # how broad: one item vs. everything you do
    "duration",                  # how long it binds: one-off vs. perpetual
    "asymmetry",                 # one-sided vs. mutual
    "breach_consequence",        # what happens if the user doesn't comply
    "enforceability_doubt",      # how uncertain it is that this holds up
)


def clamp_dimensions(raw: dict | None) -> dict[str, int]:
    out = {}
    for dim in DIMENSIONS:
        try:
            out[dim] = max(0, min(3, int((raw or {}).get(dim, 0))))
        except (TypeError, ValueError):
            out[dim] = 0
    return out


def attention_level(dims: dict[str, int], category: str, explicitness: str) -> str:
    """Map severity dimensions → high | review | info."""
    impact = max(dims["financial_exposure"], dims["breach_consequence"])
    reach = dims["scope"] + dims["duration"] + dims["asymmetry"]

    if category == "missing_information" or explicitness == "absent":
        # Absence of a clause is not proof that a disclosure was required.
        # Surface it for review; never escalate on absence alone.
        return "review" if impact >= 2 or reach >= 5 else "info"

    if impact == 3 or (impact >= 2 and reach >= 6) or reach >= 8:
        return "high"
    if impact >= 2 or reach >= 4 or dims["enforceability_doubt"] >= 2:
        return "review"
    return "info"


def confidence_level(model_confidence: str | None, evidence_verified: bool, explicitness: str) -> str:
    level = (model_confidence or "medium").lower()
    if level not in ("high", "medium", "low"):
        level = "medium"
    if explicitness == "absent":
        # "We couldn't find X" is inherently a weaker claim than "X says Y".
        return "low" if level == "low" else "medium"
    if not evidence_verified:
        return "low"
    if explicitness == "implied" and level == "high":
        return "medium"
    return level


ATTENTION_ORDER = {"high": 0, "review": 1, "info": 2}
