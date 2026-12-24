"""The scores can only be trusted if the scorer is right."""
import json
from pathlib import Path

import pytest

from app.services.taxonomy import CATEGORIES
from evals.scoring import norm, overall, score

TEXT = "1. The tenant pays a deposit of $900.\n2. Either party may end this lease with 60 days of notice. 3. The law of Goa applies."


def finding(quote, category="financial", attention="info", verified=True):
    return {"title": quote[:20], "category": category, "attention": attention, "evidence": [{"quote": quote, "verified": verified}]}


def case(**item):
    return {"text": TEXT, "expected": [{"id": "x", "categories": ["financial"], **item}]}


PASSAGE = {"passages": ["The tenant pays a deposit of $900."]}


@pytest.mark.parametrize("item", [PASSAGE, {"quote_contains": "deposit of $900"}])
def test_found_filed_elsewhere_and_missed(item):
    assert score(case(**item), [finding("the tenant pays a  DEPOSIT of $900")], {})["hits"] == ["x"]
    assert score(case(**item), [finding("The tenant pays a deposit of $900.", "right")], {})["other_category"] == [{"id": "x", "called": "right"}]
    assert score(case(**item), [finding("The law of Goa applies.")], {})["misses"] == ["x"]


def test_unverified_quotes_and_neighbours_do_not_count():
    assert score(case(**PASSAGE), [finding("The tenant pays a deposit of $900.", verified=False)], {})["misses"] == ["x"]
    assert score(case(**PASSAGE), [finding("of $900. 2. Either party may end this lease with 60 days of notice.")], {})["misses"] == ["x"]


def test_false_alarms_need_a_limit_set_by_the_case():
    alarms = [finding("The law of Goa applies.", attention="high")] * 3
    assert score(case(**PASSAGE), alarms, {})["false_alarms"] is None
    assert score(case(**PASSAGE) | {"max_high": 1}, alarms, {})["false_alarms"] == 2


def test_totals_count_items_and_report_failures():
    good = score(case(**PASSAGE), [finding("The tenant pays a deposit of $900.")], {"verified_signals": 3, "dropped_unverified": 1})
    bad = score(case(**PASSAGE), [], {"window_failures": 1})
    total = overall([good, bad, {"case": "c", "error": "no answer"}])
    assert (total["recall"], total["dropped_share"], total["failed_cases"], total["incomplete_cases"]) == (0.5, 0.25, 1, 1)


@pytest.mark.parametrize("path", sorted((Path(__file__).parents[1] / "evals").glob("c*/*.json")), ids=lambda p: p.stem)
def test_every_case_can_be_scored(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    text = norm(data["text"])
    assert data["expected"]
    for item in data["expected"]:
        assert set(item["categories"]) <= set(CATEGORIES), item["id"]
        # An expected passage that isn't in the text could never be found.
        assert any(norm(p) in text for p in item.get("passages", [item.get("quote_contains")])), item["id"]
