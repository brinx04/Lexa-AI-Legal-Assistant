from app.services.scoring import attention_level, clamp_dimensions, confidence_level


def dims(**kw):
    return clamp_dimensions(kw)


def test_clamping():
    d = clamp_dimensions({"financial_exposure": 9, "scope": -2, "duration": "2", "asymmetry": None})
    assert d["financial_exposure"] == 3 and d["scope"] == 0 and d["duration"] == 2 and d["asymmetry"] == 0


def test_balanced_standard_term_is_informational():
    assert attention_level(dims(scope=1, duration=1), "obligation", "stated") == "info"


def test_severe_financial_exposure_is_high():
    assert attention_level(dims(financial_exposure=3), "financial", "stated") == "high"


def test_broad_long_one_sided_restriction_is_high():
    assert attention_level(dims(scope=3, duration=3, asymmetry=2), "restriction", "stated") == "high"


def test_moderate_items_need_review():
    assert attention_level(dims(financial_exposure=2), "financial", "stated") == "review"
    assert attention_level(dims(enforceability_doubt=2), "restriction", "stated") == "review"


def test_absence_never_escalates_to_high():
    assert attention_level(dims(financial_exposure=3, scope=3, duration=3), "missing_information", "absent") == "review"
    assert attention_level(dims(), "missing_information", "absent") == "info"


def test_keywords_alone_do_not_drive_severity():
    # v1 marked anything mentioning "indemnity" HIGH. A mutual, capped indemnity scores low here.
    assert attention_level(dims(financial_exposure=1, asymmetry=0, scope=1), "liability", "stated") == "info"


def test_confidence_is_separate_from_severity():
    assert confidence_level("high", evidence_verified=False, explicitness="stated") == "low"
    assert confidence_level("high", evidence_verified=True, explicitness="implied") == "medium"
    assert confidence_level("high", evidence_verified=False, explicitness="absent") == "medium"
    assert confidence_level("weird", evidence_verified=True, explicitness="stated") == "medium"
