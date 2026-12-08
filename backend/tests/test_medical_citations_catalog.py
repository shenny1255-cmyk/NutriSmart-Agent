"""Kiểm thử kho tài liệu y khoa nội bộ, ánh xạ quy tắc, rủi ro mục tiêu và seed."""
from app.services import goal_risk, guardrails, source_library


EXPECTED_RULE_TO_DOC = {
    "CALC_BMR_MIFFLIN": "DOC_BMR_1990",
    "CALC_BMI_ASIA": "DOC_BMI_BYT_2022",
    "CALC_MACRO_VN": "DOC_RDA_VN_2016",
    "REC_WEIGHT_LOSS_SAFE": "DOC_WEIGHT_LOSS_CDC",
    "WARN_CALORIE_FLOOR": "DOC_CALORIE_HARVARD",
    "WARN_RAPID_LOSS_RISK": "DOC_VLCD_NIDDK",
    "WARN_WEIGHT_GAIN_SAFE": "DOC_WEIGHT_GAIN_NHS",
    "FOOD_DB_VN": "DOC_FCT_VN_2007",
    "PLAN_HEALTHY_DIET": "DOC_WHO_DIET_394",
    "DISEASE_DIABETES": "DOC_DIABETES_ADA_BYT",
    "DISEASE_HYPERTENSION": "DOC_HTN_DASH_BYT",
    "DISEASE_CVD_LIPID": "DOC_CVD_AHA_2021",
    "DISEASE_GOUT": "DOC_GOUT_ACR_2020",
    "DISEASE_CKD": "DOC_CKD_KDIGO_2024",
    "ALLERGY_BIG9": "DOC_ALLERGY_FAOWHO_2024",
}


def test_all_15_rules_and_docs_resolve_and_match_highlight():
    for rule_code, doc_id in EXPECTED_RULE_TO_DOC.items():
        by_rule = source_library.get_source(rule_code)
        by_doc = source_library.get_source(doc_id)
        assert by_rule is not None, f"Thiếu rule_code {rule_code}"
        assert by_doc is not None, f"Thiếu doc_id {doc_id}"
        assert by_rule["doc_id"] == doc_id
        assert by_rule["highlight"] in by_rule["content"]


def test_every_source_has_metadata_and_exact_highlight():
    for sid, source in source_library.SOURCES.items():
        assert source.get("publisher"), sid
        assert source.get("topics"), sid
        assert source.get("content"), sid
        assert source["highlight"] in source["content"], sid
        if source.get("review_status") == "DOI_CHIEU_NGUON_GOC":
            assert source.get("year"), sid
            assert not source.get("reference"), sid
            assert "http://" not in source["content"] and "https://" not in source["content"], sid


def test_id_for_citation_covers_allergens_floor_and_all_conditions():
    assert guardrails._w("DANGER", "ALLERGEN", "Có đậu phộng")["source_id"] == "ALLERGY_BIG9"
    assert guardrails._w("DANGER", "KCAL_LOW", "Dưới ngưỡng")["source_id"] == "min-energy-intake"
    assert guardrails._w("DANGER", "TARGET_LOW", "Dưới sàn")["source_id"] == "min-energy-intake"

    for phrase, expected in [
        ("Bệnh gout", "cond-gout"),
        ("Đái tháo đường típ 2", "cond-diabetes"),
        ("Tăng huyết áp", "cond-hypertension"),
        ("Rối loạn lipid máu", "cond-lipid"),
        ("Gan nhiễm mỡ", "cond-fatty-liver"),
        ("Bệnh thận mạn", "cond-ckd"),
        ("Trào ngược dạ dày", "cond-gerd"),
        ("Suy giáp", "cond-hypothyroid"),
        ("Cường giáp", "cond-hyperthyroid"),
        ("Hen phế quản", "cond-asthma"),
        ("Bệnh phổi tắc nghẽn mạn tính COPD", "cond-copd"),
        ("Thiếu máu thiếu sắt", "cond-anemia"),
        ("Rối loạn lo âu", "cond-anxiety"),
    ]:
        sid = source_library.id_for_citation(phrase, "CONDITION")
        assert sid == expected, (phrase, sid)
        assert source_library.get_source(sid) is not None


def test_every_source_has_title_author_organization_line():
    for sid, source in source_library.SOURCES.items():
        data = source_library.with_attribution(source)
        assert data["author"] and data["organization"], sid
        assert data["citation_line"] == f"{source['title']} — {data['author']} — {data['organization']}", sid
        assert "mục khuyến nghị" not in data["citation_line"].lower(), sid
    who = source_library.with_attribution(source_library.get_source("PA_ADULT_WEEKLY"))
    assert who["organization"] == "World Health Organization (WHO)"
    bmr = source_library.with_attribution(source_library.get_source("CALC_BMR_MIFFLIN"))
    assert bmr["author"] == "Mifflin MD, St Jeor ST và cộng sự"
    assert bmr["organization"] == "American Journal of Clinical Nutrition"


def test_every_warning_code_has_an_internal_source():
    codes = ["ALLERGEN", "CONDITION", "KCAL_LOW", "KCAL_HIGH", "TARGET_LOW", "LOW_CONFIDENCE", "NO_GROUNDING",
             "INVALID_STRUCTURE", "INVALID_DAY", "INVALID_MEALS", "INVALID_MEAL", "INVALID_EXERCISE",
             "DIRECTIVE_KCAL_MISMATCH", "FOOD_DISLIKE_VIOLATION", "MULTILINGUAL_LIMIT", "UNKNOWN_FUTURE_CODE"]
    for code in codes:
        sid = guardrails._w("WARNING", code, "x")["source_id"]
        assert sid and source_library.get_source(sid), code
    for rule in guardrails.CONDITION_RULES.values():
        sid = guardrails._w("WARNING", "CONDITION", "x", source=rule.source)["source_id"]
        assert source_library.get_source(sid), rule.source
    for sid in ["duration-change", "goal-progress", "checkin-safety", "skipped-meals"]:
        assert source_library.get_source(sid), sid


def test_goal_risk_adds_rapid_loss_source_on_red_while_keeping_legacy():
    red = goal_risk.assess_goal("LOSE_WEIGHT", 80, 70, 4, 175)
    assert red["level"] == "RED"
    assert "WARN_RAPID_LOSS_RISK" in red["sources"]
    assert "weight-loss-rate" in red["sources"]


def test_seed_scientific_sources_is_idempotent_and_approved_by_default():
    from scripts import seed_scientific_sources as seeder

    added = []

    class _Query:
        def __init__(self):
            self._targets = ()

        def filter(self, *args, **kwargs):
            for expr in args:
                right = getattr(expr, "right", None)
                vals = getattr(right, "value", None)
                if isinstance(vals, (list, tuple)):
                    self._targets = set(vals)
            return self

        def first(self):
            for doc in added:
                if doc.source_name in self._targets:
                    return doc
            return None

    class _FakeDB:
        def query(self, model):
            return _Query()

        def add(self, obj):
            added.append(obj)

        def flush(self):
            pass

    db = _FakeDB()
    first_count = seeder.seed(db)
    assert first_count == len(source_library.list_sources())  # gồm cả quy tắc sản phẩm
    assert all(d.status == "APPROVED" and d.approved_at is not None for d in added)
    assert all(d.source_url == "" and "http://" not in d.raw_text and "https://" not in d.raw_text for d in added)
    assert all(len(d.raw_text) >= 350 for d in added)
    second_count = seeder.seed(db)
    assert second_count == 0



def test_the_tai_lieu_noi_bo_ghi_tac_gia_va_to_chuc_goc():
    from app.models import Document

    doc = Document(title="x", source_name="Kho nguồn nội bộ HealthyRoute [duration-change]")
    assert doc.author_name == "HealthyRoute – quy tắc sản phẩm"
    assert doc.source_organization == "HealthyRoute – quy tắc sản phẩm"
    assert Document(title="x", source_name="Bộ Y tế").source_organization is None
