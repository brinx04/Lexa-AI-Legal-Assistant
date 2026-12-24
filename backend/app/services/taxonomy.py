# backend/app/services/taxonomy.py
"""
Legal-signal taxonomy — the vocabulary Lexa reads *any* material with.

The question is not "what type of document is this?" but "what rights,
obligations, permissions, restrictions, representations and liabilities does
this information express or imply?". The same taxonomy applies to a lease, a
checkout page, a privacy notice or an HR email.

`plain` is what users see first; `legal` is the professional term, shown
second for those who want it.
"""

CATEGORIES: dict[str, dict[str, str]] = {
    "obligation": {
        "plain": "Something you have to do",
        "legal": "Obligation",
        "hint": "A duty stated directly: pay, notify, maintain, deliver, keep confidential.",
    },
    "conditional_obligation": {
        "plain": "Something you'll have to do if…",
        "legal": "Conditional obligation",
        "hint": "A duty that switches on when something happens (trial ends, you resign, you're late).",
    },
    "implied_obligation": {
        "plain": "Something you may be expected to do",
        "legal": "Implied obligation",
        "hint": "A duty not stated as such but implied by conditions, conduct or wording.",
    },
    "right": {
        "plain": "Something you're entitled to",
        "legal": "Right / entitlement",
        "hint": "Refunds, notice, access, compensation, the ability to exit.",
    },
    "other_party_discretion": {
        "plain": "The other side can change things",
        "legal": "Unilateral discretion",
        "hint": "Rights for one party to amend terms, prices, scope or to suspend, at its discretion.",
    },
    "financial": {
        "plain": "Money you may owe",
        "legal": "Financial exposure",
        "hint": "Fees, charges, deposits, penalties, interest, price changes, hidden costs.",
    },
    "auto_renewal": {
        "plain": "Charges again automatically",
        "legal": "Automatic renewal",
        "hint": "Trials or terms that roll over into paid periods unless cancelled in time.",
    },
    "deadline": {
        "plain": "A date or time limit",
        "legal": "Deadline / time limit",
        "hint": "Notice periods, cancellation windows, claim windows, payment dates.",
    },
    "termination": {
        "plain": "How this ends",
        "legal": "Termination / exit",
        "hint": "Who can end it, how, with what notice, and what it costs; lock-in periods.",
    },
    "restriction": {
        "plain": "Something you can't do",
        "legal": "Restriction / restrictive covenant",
        "hint": "Non-compete, non-solicit, exclusivity, usage limits, moonlighting bans.",
    },
    "waiver": {
        "plain": "A right you may be giving up",
        "legal": "Waiver",
        "hint": "Giving up claims, class actions, statutory rights, or the right to go to court.",
    },
    "liability": {
        "plain": "Who pays if something goes wrong",
        "legal": "Liability / indemnity",
        "hint": "Indemnities, limitation or exclusion of liability, damage responsibility.",
    },
    "consent": {
        "plain": "Something you're agreeing to",
        "legal": "Consent / deemed acceptance",
        "hint": "Agreement by continuing to use, by silence, by clicking, by not objecting.",
    },
    "data_rights": {
        "plain": "What happens to your data",
        "legal": "Data processing",
        "hint": "Collection, sharing with partners, retention, transfers, profiling, marketing.",
    },
    "ip_ownership": {
        "plain": "Who owns what you create",
        "legal": "Intellectual property",
        "hint": "Assignment or licensing of work, content, inventions, personal projects.",
    },
    "dispute": {
        "plain": "Where disagreements get settled",
        "legal": "Dispute resolution / jurisdiction",
        "hint": "Arbitration, governing law, exclusive courts, venues far from the user.",
    },
    "representation": {
        "plain": "Something you're confirming is true",
        "legal": "Representation / warranty",
        "hint": "Statements you vouch for; if untrue they may create liability.",
    },
    "missing_information": {
        "plain": "Something important isn't stated",
        "legal": "Potentially missing disclosure",
        "hint": "Information a reasonable reader would need but cannot find in this material.",
    },
    "contradiction": {
        "plain": "Two parts don't agree",
        "legal": "Inconsistency",
        "hint": "Statements that conflict with each other or with a referenced document.",
    },
}

EXPLICITNESS = {
    "stated": "Stated in the text",
    "implied": "Implied by the wording",
    "absent": "Not found in this material",
}

CATEGORY_KEYS = tuple(CATEGORIES)


def normalize_category(value: str | None) -> str:
    key = (value or "").strip().lower().replace(" ", "_").replace("-", "_")
    return key if key in CATEGORIES else "obligation"


def prompt_reference() -> str:
    """Taxonomy rendered for inclusion in prompts."""
    return "\n".join(f"- {k}: {v['legal']} — {v['hint']}" for k, v in CATEGORIES.items())
