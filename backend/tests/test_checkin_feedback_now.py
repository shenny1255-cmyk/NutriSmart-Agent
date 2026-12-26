"""Gửi check-in xong phải sinh nhận xét AI ngay, không đợi job 30 phút."""
from datetime import date, timedelta

from app.services import llm, plan_checkin
from test_expert_medical_assistance import medical_api  # noqa: F401
from test_training_energy import api_program  # noqa: F401


def _submit(client, checkin):
    return client.post(f"/api/v1/plans/checkins/{checkin.id}/submit", json={
        "actual_weight_kg": 70, "actual_activity_level": 3, "adherence_pct": 80,
    })


def test_gui_checkin_sinh_nhan_xet_ngay(medical_api, monkeypatch):  # noqa: F811
    db, _, _, checkin, client = medical_api
    monkeypatch.setattr(llm, "chat", lambda *a, **k: "Bạn đang đi đúng hướng.")
    today = date.today()
    checkin.start_date, checkin.period_end = today - timedelta(days=14), today - timedelta(days=1)
    checkin.due_date, checkin.grace_until = today, today + timedelta(days=3)
    db.commit()

    res = _submit(client, checkin)

    assert res.status_code == 200, res.text
    db.refresh(checkin)
    assert checkin.feedback_status == "COMPLETED"
    assert checkin.ai_feedback == "Bạn đang đi đúng hướng."


def test_bao_cao_mo_lai_trong_luc_ai_chay_khong_bi_ghi_de(medical_api, monkeypatch):  # noqa: F811
    db, user, _, checkin, _ = medical_api
    checkin.status, checkin.feedback_status = "OPEN", "NOT_REQUESTED"
    db.commit()
    calls = []
    monkeypatch.setattr(llm, "chat", lambda *a, **k: calls.append(1) or "cũ")

    plan_checkin.process_feedback_now(db.get_bind(), checkin.id)

    db.refresh(checkin)
    assert not calls and checkin.ai_feedback is None
