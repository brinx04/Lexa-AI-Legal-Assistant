# backend/app/agents/schemas.py
"""
Structured-output contracts for each model stage.

Kept deliberately flat (str / int / list / nested model) because provider
schema support for unions and free-form dicts is uneven. Enumerations are
plain strings normalised in code.
"""
from pydantic import BaseModel, Field


# ── Stage 1: understand the material ─────────────────────────────────────────
class Party(BaseModel):
    name: str = ""
    role: str = ""
    is_likely_reader: bool = False


class KeyFact(BaseModel):
    label: str = ""
    value: str = ""
    segment: int = -1


class ContextOut(BaseModel):
    material_kind: str = Field("", description="What this is, in plain words, e.g. 'subscription checkout page', 'job offer email'.")
    purpose: str = ""
    summary: str = Field("", description="120–200 word plain-English briefing for a non-lawyer.")
    parties: list[Party] = []
    reader_position: str = Field("", description="Whose perspective the analysis takes, e.g. 'the subscriber'.")
    jurisdiction: str = Field("", description="Governing law/region if stated or strongly implied; empty if unknown.")
    jurisdiction_basis: str = Field("", description="'stated in S12', 'inferred from currency and addresses', or ''.")
    key_dates: list[KeyFact] = []
    amounts: list[KeyFact] = []
    referenced_documents: list[str] = Field([], description="Other documents this material relies on but which are not included.")


# ── Stage 2: detect legal signals (map over windows) ─────────────────────────
class Signal(BaseModel):
    category: str
    explicitness: str = Field("stated", description="stated | implied")
    title: str = Field(..., description="What happens to the reader, in plain English, with amount and time limit when stated. No alarm words.")
    segment: int = Field(..., description="Segment number S{n} that contains the quote.")
    quote: str = Field(..., description="Verbatim quote from that segment, 8–60 words.")
    bound_party: str = Field("", description="Who must do / bears this.")
    trigger: str = ""
    action: str = ""
    consequence: str = ""
    deadline: str = Field("", description="Time limit exactly as written; empty if none is stated.")
    amount: str = ""
    confidence: str = Field("medium", description="high | medium | low")


class SignalsOut(BaseModel):
    signals: list[Signal] = []


# ── Stage 3a: assess consequences ────────────────────────────────────────────
class Severity(BaseModel):
    financial_exposure: int = 0
    scope: int = 0
    duration: int = 0
    asymmetry: int = 0
    breach_consequence: int = 0
    enforceability_doubt: int = 0


class Relation(BaseModel):
    index: int
    relation: str = Field("", description="modifies | depends_on | conflicts_with | same_topic")


class Assessment(BaseModel):
    index: int = Field(..., description="Index of the signal being assessed.")
    plain_explanation: str = ""
    why_it_matters: str = ""
    unclear: list[str] = []
    questions: list[str] = []
    severity: Severity = Severity()
    confidence: str = "medium"
    legal_note: str = ""
    related: list[Relation] = []


class AssessOut(BaseModel):
    assessments: list[Assessment] = []


# ── Stage 3b: gaps & contradictions across the whole material ────────────────
class Gap(BaseModel):
    category: str = Field("missing_information", description="missing_information | contradiction")
    title: str
    plain_explanation: str = ""
    why_it_matters: str = ""
    questions: list[str] = []
    severity: Severity = Severity()
    confidence: str = "medium"
    segment: int = -1
    quote: str = ""
    other_segment: int = -1
    other_quote: str = ""


class GapsOut(BaseModel):
    gaps: list[Gap] = []


# ── Ask Lexa ─────────────────────────────────────────────────────────────────
class ChatCitation(BaseModel):
    segment: int
    quote: str


class ChatOut(BaseModel):
    answer: str
    citations: list[ChatCitation] = []
    found_in_document: bool = True


# ── Cross-document ───────────────────────────────────────────────────────────
class CrossItem(BaseModel):
    kind: str = Field("conflict", description="conflict | dependency | gap | overlap")
    title: str
    explanation: str = ""
    questions: list[str] = []
    attention: str = "review"
    refs: list[str] = Field([], description="References like 'D1:S4'.")
    quotes: list[str] = []


class CrossOut(BaseModel):
    overview: str = ""
    items: list[CrossItem] = []
