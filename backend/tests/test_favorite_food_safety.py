from app.services import food_preferences as fp, guardrails


def test_direct_allergy_and_condition_preference_filter():
    prefs, reasons = fp.filter_conflicting_preferences(
        ["SHRIMP", "CHICKEN", "RICE"], ["hải sản"], [], conditions=["Gout"])
    assert prefs == ["CHICKEN", "RICE"]
    assert any("Tôm" in r for r in reasons)
    prefs, reasons = fp.filter_conflicting_preferences(["SHRIMP", "RICE"], [], [], conditions=["Gout"])
    assert prefs == ["RICE"] and reasons


def test_broad_group_is_not_entirely_excluded():
    prefs, _ = fp.filter_conflicting_preferences(["FISH"], [], [], conditions=["Gout"])
    assert prefs == ["FISH"]
    p = guardrails.GuardProfile(conditions=("Gout",))
    assert fp.favorite_condition_conflict("cá mòi", prefs, p)
    assert not fp.favorite_condition_conflict("cá hồi hấp", prefs, p)


def test_public_rules_explain_direct_and_partial_risk():
    data = fp.public_preference_risk_rules()
    gout = next(r for r in data["rules"] if "gout" in r["aliases"])
    shrimp = next(h for h in gout["hits"] if h["code"] == "SHRIMP")
    fish = next(h for h in gout["hits"] if h["code"] == "FISH")
    assert shrimp["direct"] and not fish["direct"] and "cá mòi" in fish["examples"]
