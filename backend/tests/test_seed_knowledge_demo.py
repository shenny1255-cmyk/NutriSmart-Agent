"""Script nạp dữ liệu Tri thức phải dùng đúng các tài khoản mà seed demo tạo ra."""
from app.services.demo_scenarios import DEMO_ACCOUNTS
from scripts import seed_knowledge_demo as script

ROLES = {a["email"]: a["role"] for a in DEMO_ACCOUNTS}


def test_expert_account_is_created_by_demo_seed():
    assert ROLES.get(script.EXPERT_EMAIL) == "EXPERT"


def test_correction_cases_belong_to_seeded_users():
    assert {case["user"]: ROLES.get(case["user"]) for case in script.CORRECTIONS} == {
        case["user"]: "USER" for case in script.CORRECTIONS
    }
