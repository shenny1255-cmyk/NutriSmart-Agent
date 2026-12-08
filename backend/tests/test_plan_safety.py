"""Bộ test hồi quy Pha 0 — An toàn lộ trình & Đồng thời (TDD)."""
from __future__ import annotations

import json
import threading
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.main import app
from app.models import (
    Exercise,
    MedicalCondition,
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    User,
    UserMedicalCondition,
    UserProfile,
)
from app.security import create_access_token, hash_password
from app.services.body_metrics import upsert_body_metric


def _db_up() -> bool:
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        return True
    except Exception:
        return False


pytestmark_db = pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL")


def _cleanup_user(db, uid):
    db.rollback()
    db.execute(text("DELETE FROM audit_logs WHERE actor_id = :u"), {"u": str(uid)})
    db.execute(text("DELETE FROM users WHERE id = :u"), {"u": str(uid)})
    db.commit()


def _create_user(
    db,
    *,
    gender="FEMALE",
    birth_date=date(1996, 1, 1),
    height_cm=155.0,
    weight_kg=55.0,
    activity_level=1,
    goal="LOSE_WEIGHT",
    custom_conditions=None,
    custom_allergens=None,
):
    tag = uuid.uuid4().hex[:8]
    u = User(
        email=f"p0_{tag}@nutrismart.vn",
        password_hash=hash_password("Pass1234!"),
        role="USER",
        full_name="Test Phase0",
    )
    db.add(u)
    db.flush()
    prof = db.query(UserProfile).filter(UserProfile.user_id == u.id).one()
    prof.gender = gender
    prof.birth_date = birth_date
    prof.activity_level = activity_level
    prof.goal = goal
    prof.custom_conditions = custom_conditions or []
    prof.custom_allergens = custom_allergens or []
    upsert_body_metric(db, u.id, height_cm=height_cm, weight_kg=weight_kg)
    db.commit()
    return u, create_access_token(str(u.id))


def _valid_day(kcal_per_meal: int = 450, ex_name: str = "Đi bộ", ex_min: int = 30, ex_kcal: int = 120):
    return {
        "meals": [
            {"type": "Sáng", "name": "Cháo thịt băm [200g cháo gạo, 70g thịt heo nạc]", "kcal": kcal_per_meal},
            {"type": "Trưa", "name": "Cơm trắng [150g cơm] + Thịt heo luộc [100g] + Rau muống [150g]", "kcal": kcal_per_meal + 100},
            {"type": "Tối", "name": "Đậu hũ sốt cà [150g đậu hũ, 50g cà chua] + Cơm trắng [150g]", "kcal": kcal_per_meal - 100},
        ],
        "exercise": {"name": ex_name, "duration_min": ex_min, "calories_kcal": ex_kcal},
    }


def _valid_7_days(**kw):
    return {"days": [_valid_day(**kw) for _ in range(7)]}


# 1. Nữ 30 tuổi, 155 cm, 55 kg, hệ số 1.2, LOSE_WEIGHT: tính ~949, nâng sàn 1200, đăng ký & tạo lộ trình được
def test_nu_949_nang_len_san_1200_va_resolve_calorie_target():
    from app.services.calorie import resolve_calorie_target

    # Tuổi 30 -> sinh năm hiện tại - 30
    today = date.today()
    birth = date(today.year - 30, today.month, min(today.day, 28))
    target = resolve_calorie_target(
        gender="FEMALE",
        birth_date=birth,
        height_cm=155.0,
        weight_kg=55.0,
        activity_multiplier=1.2,
        goal="LOSE_WEIGHT",
    )
    assert target == 1200


# 2. Cảnh báo bệnh thận theo từ khóa vẫn là WARNING; chỉ BLOCK bằng quy tắc có phiên bản & đã duyệt
def test_canh_bao_benh_than_van_la_warning_va_chi_block_voi_quy_tac_da_duyet():
    from app.services.guardrails import GuardProfile, validate_plan_for_activation

    prof = GuardProfile(
        gender="FEMALE",
        conditions=("Bệnh thận mạn",),
        daily_kcal_target=1500,
    )
    content = _valid_7_days(kcal_per_meal=500)
    content["days"][0]["meals"][1]["name"] = "Canh chua muối mặn [150g]"

    # Không có quy tắc BLOCK đã duyệt -> hợp lệ, cảnh báo từ khóa giữ ở WARNING
    ok, reasons, _ = validate_plan_for_activation(content, prof, target_kcal=1500)
    assert ok is True
    assert reasons == []

    # Có quy tắc giả lập đã duyệt & có phiên bản -> BLOCK
    fake_rules = [
        {
            "version": 1,
            "approved": True,
            "condition": "Bệnh thận mạn",
            "forbidden_keywords": ["muối mặn"],
            "code": "CONDITION_RULE_BLOCK",
            "message": "Bệnh thận mạn: hạn chế thực phẩm nhiều muối.",
        }
    ]
    ok2, reasons2, _ = validate_plan_for_activation(
        content, prof, target_kcal=1500, approved_condition_rules=fake_rules
    )
    assert ok2 is False
    assert any(r["code"] == "CONDITION_RULE_BLOCK" for r in reasons2)


# 3. Người có bệnh nền: HIIT và bài không khớp danh mục thay bằng "Đi bộ", không gọi thêm AI; thiếu "Đi bộ" -> không kích hoạt
def test_benh_nen_thay_hiit_va_bai_khong_khop_bang_di_bo_va_thieu_di_bo_thi_chan():
    from app.services.guardrails import GuardProfile, validate_plan_for_activation

    prof = GuardProfile(gender="MALE", conditions=("Tăng huyết áp",), daily_kcal_target=1800)
    catalog = [
        {"name": "Đi bộ", "met": 3.5},
        {"name": "HIIT", "met": 8.0},
    ]
    content = _valid_7_days(kcal_per_meal=600, ex_name="HIIT", ex_min=25, ex_kcal=250)
    content["days"][1]["exercise"]["name"] = "Nhảy múa tự do không có trong DB"

    ok, reasons, sanitized = validate_plan_for_activation(
        content, prof, target_kcal=1800, exercises_catalog=catalog, weight_kg=70.0
    )
    assert ok is True, reasons
    assert sanitized is not None
    assert sanitized["days"][0]["exercise"]["name"] == "Đi bộ"
    assert sanitized["days"][0]["exercise"]["duration_min"] == 25
    assert sanitized["days"][0]["exercise"]["calories_kcal"] > 0
    assert sanitized["days"][1]["exercise"]["name"] == "Đi bộ"

    # Thiếu "Đi bộ" trong danh mục -> không kích hoạt
    ok_missing, reasons_missing, _ = validate_plan_for_activation(
        content, prof, target_kcal=1800, exercises_catalog=[{"name": "HIIT", "met": 8.0}], weight_kg=70.0
    )
    assert ok_missing is False
    assert reasons_missing


# 4. Fallback: dị ứng bò, gà, trứng hoặc thủy sản khi AI lỗi -> không chứa dị nguyên hoặc job FAILED
@pytest.mark.parametrize("allergen", ["Thịt bò", "Thịt gà", "Trứng", "Thủy sản"])
def test_fallback_tranh_di_nguyen_bo_ga_trung_thuy_san(allergen):
    from app.services.guardrails import GuardProfile, check_plan, validate_plan_for_activation
    from app.services.plan_generator import fallback_content

    prof = GuardProfile(gender="FEMALE", allergens=(allergen,), daily_kcal_target=1500)
    fb = fallback_content(1500, profile=prof)
    ok, reasons, _ = validate_plan_for_activation(fb, prof, target_kcal=1500)
    assert ok is True, reasons
    dangers = [w for w in check_plan(fb, prof) if w["level"] == "DANGER"]
    assert dangers == []
    # Không chứa món "Salad" mơ hồ
    for d in fb["days"]:
        for m in d["meals"]:
            assert "salad" not in m["name"].lower()


def test_fallback_da_dang_7_ngay_khong_lap_y_het():
    from app.services.guardrails import GuardProfile
    from app.services.plan_generator import fallback_content

    prof = GuardProfile(gender="MALE", allergens=(), daily_kcal_target=1800)
    fb = fallback_content(1800, profile=prof)
    breakfasts = {d["meals"][0]["name"] for d in fb["days"]}
    lunches = {d["meals"][1]["name"] for d in fb["days"]}
    dinners = {d["meals"][2]["name"] for d in fb["days"]}
    assert len(breakfasts) >= 3
    assert len(lunches) >= 3
    assert len(dinners) >= 3


# 5. Một ngày lỗi được sinh lại đúng ngày, không đổi ngày khác; test thiếu, trùng và sai day_index
def test_sinh_lai_dung_ngay_loi_va_chan_thieu_trung_sai_day_index(monkeypatch):
    from app.services import plan_generator

    good_7 = _valid_7_days(kcal_per_meal=500)["days"]
    bad_day2 = _valid_day(kcal_per_meal=200)  # tổng 600 < 1200 sàn -> ngày 2 lỗi
    initial_7 = [good_7[0], bad_day2, *good_7[2:]]

    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: initial_7)

    # Case A: LLM trả đúng day_index=[2] -> chỉ ngày 2 đổi, các ngày khác giữ nguyên
    fixed_day2 = _valid_day(kcal_per_meal=500)
    fixed_day2["meals"][0]["name"] = "Cháo yến mạch [60g yến mạch, 250ml nước]"
    orig_partial = plan_generator._llm_partial_days
    monkeypatch.setattr(
        plan_generator,
        "_llm_partial_days",
        lambda *a, **kw: {2: fixed_day2},
    )
    res = plan_generator.generate_content_with_repair(
        profile_data={"gender": "FEMALE", "conditions": [], "allergens": [], "goal": "MAINTAIN"},
        target=1500,
        exercises_catalog=[{"name": "Đi bộ", "met": 3.5}],
    )
    # Vận động do quy tắc xếp lịch quyết định; thực đơn các ngày không lỗi phải giữ nguyên.
    assert res["days"][0]["meals"] == good_7[0]["meals"]
    assert res["days"][1]["meals"][0]["name"] == "Cháo yến mạch [60g yến mạch, 250ml nước]"
    assert res["days"][2]["meals"] == good_7[2]["meals"]

    # Case B: _llm_partial_days nhận JSON thiếu / trùng / sai day_index -> trả None (fallback)
    monkeypatch.setattr(plan_generator, "_llm_partial_days", orig_partial)
    for bad_payload in (
        json.dumps({"days": [{"day_index": 3, **fixed_day2}]}),  # sai day_index
        json.dumps({"days": [{"day_index": 2, **fixed_day2}, {"day_index": 2, **fixed_day2}]}),  # trùng
        json.dumps({"days": []}),  # thiếu
    ):
        monkeypatch.setattr(plan_generator.llm, "chat", lambda *a, **kw: bad_payload)
        assert plan_generator._llm_partial_days("prompt", [2]) is None


# 6. Hạn chung 600 giây bằng đồng hồ giả + kiểm tra thật pg_stat_activity không có idle in transaction khi gọi AI
@pytestmark_db
def test_han_chung_600s_bang_dong_ho_gia_va_khong_giu_db_khi_goi_ai(monkeypatch):
    import time
    from app.database import engine
    from app.services import plan_generator, plan_jobs

    db = SessionLocal()
    u, _ = _create_user(db)
    uid = u.id
    # Đóng kết nối setup để không tự tạo idle in transaction trước khi đo pg_stat_activity
    db.commit()
    db.close()
    try:
        t_now = [1000.0]
        monkeypatch.setattr(time, "monotonic", lambda: t_now[0])

        captured_timeouts = []
        idle_tx_counts = []

        def fake_llm_days(prompt, timeout=None, user=None, deadline_monotonic=None):
            captured_timeouts.append((timeout, deadline_monotonic))
            with engine.connect() as obs:
                cnt = obs.execute(
                    text(
                        "SELECT COUNT(*) FROM pg_stat_activity "
                        "WHERE datname = current_database() "
                        "  AND pid <> pg_backend_pid() "
                        "  AND state = 'idle in transaction'"
                    )
                ).scalar_one()
                idle_tx_counts.append(int(cnt))
            # Nhảy đồng hồ vượt 600s -> kết quả AI quá hạn phải bị bỏ
            t_now[0] += 605.0
            late_days = _valid_7_days(kcal_per_meal=450)["days"]
            late_days[0]["meals"][0]["name"] = "Món quá hạn 605s [200g]"
            return late_days

        monkeypatch.setattr(plan_generator, "_llm_days", fake_llm_days)

        job = plan_jobs.PlanJob(
            id=uuid.uuid4().hex,
            user_id=uid,
            target_kcal=1200,
            duration_months=3,
            expected_active_plan_id=None,
            baseline_weight_kg=55.0,
        )
        plan_jobs._jobs[job.id] = job
        plan_jobs._run(job.id)

        assert idle_tx_counts == [0]
        assert captured_timeouts[0][0] <= 420.0
        assert captured_timeouts[0][1] is not None
        assert job.status == "DONE"

        db_check = SessionLocal()
        try:
            saved = db_check.query(NutritionPlan).filter(NutritionPlan.user_id == uid).one()
            assert "Món quá hạn 605s" not in json.dumps(saved.content, ensure_ascii=False)
        finally:
            db_check.close()
    finally:
        db_clean = SessionLocal()
        try:
            _cleanup_user(db_clean, uid)
        finally:
            db_clean.close()


# 7. Thêm dị ứng khi AI đang chạy -> job FAILED
@pytestmark_db
def test_them_di_ung_khi_ai_dang_chay_thi_job_failed(monkeypatch):
    from app.services import plan_generator, plan_jobs

    db = SessionLocal()
    u, tok = _create_user(db, custom_allergens=[])
    try:
        entered_ai = threading.Event()
        proceed_ai = threading.Event()

        def slow_ai(*a, **kw):
            entered_ai.set()
            assert proceed_ai.wait(timeout=5)
            return _valid_7_days(kcal_per_meal=450)["days"]

        monkeypatch.setattr(plan_generator, "_llm_days", slow_ai)
        monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)

        client = TestClient(app)
        r = client.post(
            "/api/v1/plans/generate",
            headers={"Authorization": f"Bearer {tok}"},
            json={"height_cm": 155.0, "weight_kg": 55.0, "duration_months": 3, "target_weight_kg": 52, "goal_weeks": 12},
        )
        assert r.status_code == 202, r.text
        job_id = r.json()["job_id"]

        assert entered_ai.wait(timeout=5)
        # User thêm dị ứng trong lúc AI đang chạy ngoài transaction
        r_upd = client.put(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tok}"},
            json={"custom_allergens": [{"name": "Thịt heo"}]},
        )
        assert r_upd.status_code == 200, r_upd.text
        proceed_ai.set()

        # Đợi job kết thúc
        for _ in range(50):
            st = client.get(f"/api/v1/plans/generate/{job_id}", headers={"Authorization": f"Bearer {tok}"}).json()
            if st["status"] in ("DONE", "FAILED"):
                break
            threading.Event().wait(0.05)

        assert st["status"] == "FAILED"
        assert db.query(NutritionPlan).filter(NutritionPlan.user_id == u.id).count() == 0
    finally:
        _cleanup_user(db, u.id)
        db.close()


# 8. Đồng thời khi job đang lưu: 2 session + Event + pg_stat_activity (kiểm tra đủ cả 2 thứ tự)
@pytestmark_db
def test_them_di_ung_dung_luc_job_dang_luu_hai_session(monkeypatch):
    from app.database import engine
    from app.services import plan_generator, plan_jobs

    def _wait_for_lock_contention(timeout_s: float = 5.0) -> bool:
        done = threading.Event()
        deadline = __import__("time").monotonic() + timeout_s
        while __import__("time").monotonic() < deadline:
            with engine.connect() as obs:
                cnt = obs.execute(
                    text(
                        "SELECT COUNT(*) FROM pg_stat_activity "
                        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                    )
                ).scalar_one()
                if cnt > 0:
                    return True
            done.wait(0.01)
        return False

    # Thứ tự 1: Hồ sơ giữ khóa users FOR UPDATE trước, job chờ khóa rồi hồ sơ lưu dị ứng -> job FAILED
    db1 = SessionLocal()
    db2 = SessionLocal()
    u, _ = _create_user(db1, custom_allergens=[])
    db1.commit()
    try:
        ai_done = threading.Event()

        def fake_days(*a, **kw):
            try:
                return _valid_7_days(kcal_per_meal=450)["days"]
            finally:
                ai_done.set()

        monkeypatch.setattr(plan_generator, "_llm_days", fake_days)
        monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)
        u_locked = db2.query(User).filter(User.id == u.id).with_for_update(of=User).one()
        job = plan_jobs.PlanJob(
            id=uuid.uuid4().hex,
            user_id=u.id,
            target_kcal=1200,
            duration_months=3,
            expected_active_plan_id=None,
            baseline_weight_kg=55.0,
        )
        plan_jobs._jobs[job.id] = job
        t = threading.Thread(target=plan_jobs._run, args=(job.id,))
        t.start()

        assert ai_done.wait(timeout=5)
        assert _wait_for_lock_contention(5.0)
        u_locked.profile.custom_allergens = [{"name": "Thịt heo"}]
        db2.commit()
        t.join(timeout=10)

        assert job.status == "FAILED"
        assert db1.query(NutritionPlan).filter(NutritionPlan.user_id == u.id).count() == 0
    finally:
        db2.rollback()
        db2.close()
        _cleanup_user(db1, u.id)
        db1.close()

    # Thứ tự 2: Job giữ khóa users và lưu plan trước khi hồ sơ thêm dị ứng -> lần đọc sau phải bị chặn
    db_a = SessionLocal()
    db_b = SessionLocal()
    u2, tok2 = _create_user(db_a, custom_allergens=[])
    db_a.commit()
    try:
        orig_persist = plan_generator.persist_generated_plan
        persisted_in_c = threading.Event()
        allow_commit_c = threading.Event()
        updater_started = threading.Event()

        def paused_persist(*args, **kwargs):
            plan = orig_persist(*args, **kwargs)
            persisted_in_c.set()
            assert allow_commit_c.wait(timeout=5)
            return plan

        monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: _valid_7_days(kcal_per_meal=450)["days"])
        monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)
        monkeypatch.setattr(plan_generator, "persist_generated_plan", paused_persist)

        job2 = plan_jobs.PlanJob(
            id=uuid.uuid4().hex,
            user_id=u2.id,
            target_kcal=1200,
            duration_months=3,
            expected_active_plan_id=None,
            baseline_weight_kg=55.0,
        )
        plan_jobs._jobs[job2.id] = job2
        t_job = threading.Thread(target=plan_jobs._run, args=(job2.id,))
        t_job.start()
        assert persisted_in_c.wait(timeout=5)

        def update_profile_concurrently():
            updater_started.set()
            u_p = db_b.query(User).filter(User.id == u2.id).with_for_update(of=User).one()
            u_p.profile.custom_allergens = [{"name": "Thịt heo"}]
            db_b.commit()

        t_prof = threading.Thread(target=update_profile_concurrently)
        t_prof.start()
        assert updater_started.wait(timeout=5)
        assert _wait_for_lock_contention(5.0)
        allow_commit_c.set()

        t_job.join(timeout=10)
        t_prof.join(timeout=10)

        assert job2.status == "DONE"
        client = TestClient(app)
        res = client.get("/api/v1/plans/active", headers={"Authorization": f"Bearer {tok2}"})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["blocked"] is True
        assert body["block_reason_code"] == "ALLERGEN"
        assert body["content"] is None
    finally:
        db_b.rollback()
        db_b.close()
        _cleanup_user(db_a, u2.id)
        db_a.close()


# 9. Mục tiêu kcal thay đổi KHÔNG làm lộ trình cũ bị khóa vì +/-20%
@pytestmark_db
def test_muc_tieu_kcal_thay_doi_khong_khoa_lo_trinh_cu_vi_20_phan_tram():
    from app.services.guardrails import GuardProfile, validate_plan_for_activation

    prof = GuardProfile(gender="FEMALE", daily_kcal_target=2500)
    # Thực đơn 1350 kcal/ngày (>= 1200 sàn, dù lệch >20% so với 2500) -> khi ĐỌC (check_deviation=False) vẫn hợp lệ!
    content = _valid_7_days(kcal_per_meal=450)
    ok_read, reasons_read, _ = validate_plan_for_activation(content, prof, target_kcal=2500, check_deviation=False)
    assert ok_read is True, reasons_read

    # Khi TẠO (check_deviation=True) -> bị chặn vì lệch >20%
    ok_create, reasons_create, _ = validate_plan_for_activation(content, prof, target_kcal=2500, check_deviation=True)
    assert ok_create is False
    assert any(r["code"] == "KCAL_DEVIATION" for r in reasons_create)


# 10. Lộ trình không an toàn: mọi đường vào ở mục 6 bị chặn, GET không ghi DB, Nhật ký vẫn dùng được, tạo lại được lộ trình mới
@pytestmark_db
def test_lo_trinh_khong_an_toan_chan_moi_duong_va_tao_lai_duoc(monkeypatch):
    from app.services import plan_generator

    db = SessionLocal()
    u, tok = _create_user(db, custom_allergens=[])
    try:
        # Tạo sẵn lộ trình chứa thịt bò
        plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="LOSE_WEIGHT",
            daily_kcal_target=1350,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=13),
            status="ACTIVE",
            content=_valid_7_days(kcal_per_meal=450),
        )
        plan.content["days"][0]["meals"][0]["name"] = "Phở bò [150g bánh phở, 80g thịt bò]"
        db.add(plan)
        db.flush()
        # User thêm dị ứng thịt bò -> lộ trình cũ trở nên không an toàn
        u.profile.custom_allergens = [{"name": "Thịt bò"}]
        db.commit()

        client = TestClient(app)
        h = {"Authorization": f"Bearer {tok}"}

        # GET /plans/active trả 200, blocked=True, content=None, KHÔNG tự tạo series/checkin
        r_act = client.get("/api/v1/plans/active", headers=h)
        assert r_act.status_code == 200, r_act.text
        body = r_act.json()
        assert body["blocked"] is True
        assert body["content"] is None
        assert body["exercise_targets"] == []
        assert db.query(PlanCheckinSeries).filter(PlanCheckinSeries.user_id == u.id).count() == 0

        # Tiến độ ngày bị chặn
        r_prog = client.put(
            f"/api/v1/plans/{plan.id}/days/{date.today()}/progress",
            headers=h,
            json={"checked_items": ["meal:0"]},
        )
        assert r_prog.status_code == 409

        # Gia hạn bị chặn
        assert client.post("/api/v1/plans/programs/current/extend", headers=h, json={"additional_months": 1}).status_code == 409

        # Nhật ký vẫn dùng được bình thường (ghi cân nặng)
        r_diary = client.put("/api/v1/tracking/weight", headers=h, json={"weight_kg": 54.5})
        assert r_diary.status_code == 200

        # Tạo lại lộ trình mới (không có thịt bò) để thoát trạng thái bị chặn
        monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: _valid_7_days(kcal_per_meal=450)["days"])
        monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)
        r_gen = client.post(
            "/api/v1/plans/generate",
            headers=h,
            json={
                "height_cm": 155.0,
                "weight_kg": 54.5,
                "duration_months": 3,
                "confirm_recreate": True, "target_weight_kg": 52, "goal_weeks": 12,
                "expected_active_plan_id": str(plan.id),
            },
        )
        assert r_gen.status_code == 202, r_gen.text
    finally:
        _cleanup_user(db, u.id)
        db.close()


# 11. APPLY_ADJUSTMENT chạy nền (202), lỗi/mất job -> decision vẫn NULL và thử lại được; CONTINUE/reopen khi job chạy -> FAILED
@pytestmark_db
def test_apply_adjustment_nen_va_chan_khi_continue_hoac_reopen(monkeypatch):
    from app.services import plan_checkin, plan_generator

    db = SessionLocal()
    u, tok = _create_user(db)
    try:
        plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="LOSE_WEIGHT",
            daily_kcal_target=1500,
            start_date=date.today() - timedelta(days=14),
            end_date=date.today() - timedelta(days=1),
            status="ACTIVE",
            content=_valid_7_days(kcal_per_meal=500),
        )
        db.add(plan)
        db.flush()
        checkin = plan_checkin.start_new_series(
            db, u, plan, today=date.today() - timedelta(days=14), duration_months=3, baseline_weight_kg=55.0
        )
        checkin.status = "COMPLETED"
        checkin.recommendation = "ADJUST_PLAN"
        checkin.recommendation_reason = "Cần điều chỉnh."
        checkin.proposed_kcal_target = 1350
        checkin.completed_at = datetime.now(timezone.utc)
        db.commit()

        entered_ai = threading.Event()
        proceed_ai = threading.Event()

        def slow_ai(*a, **kw):
            entered_ai.set()
            assert proceed_ai.wait(timeout=5)
            return _valid_7_days(kcal_per_meal=450)["days"]

        monkeypatch.setattr(plan_generator, "_llm_days", slow_ai)
        monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)

        client = TestClient(app)
        h = {"Authorization": f"Bearer {tok}"}
        r_dec = client.post(
            f"/api/v1/plans/checkins/{checkin.id}/decision",
            headers=h,
            json={"action": "APPLY_ADJUSTMENT"},
        )
        assert r_dec.status_code == 202, r_dec.text
        job_id = r_dec.json()["job_id"]

        assert entered_ai.wait(timeout=5)
        # Trong lúc job ADJUSTMENT đang chạy, decision vẫn phải là NULL
        db.expire_all()
        chk_mid = db.query(PlanCheckin).filter(PlanCheckin.id == checkin.id).one()
        assert chk_mid.decision is None

        # User bấm CONTINUE hoặc reopen trong lúc job đang chạy -> job phải FAILED
        r_cont = client.post(
            f"/api/v1/plans/checkins/{checkin.id}/decision",
            headers=h,
            json={"action": "CONTINUE"},
        )
        assert r_cont.status_code == 200
        proceed_ai.set()

        for _ in range(50):
            st = client.get(f"/api/v1/plans/generate/{job_id}", headers=h).json()
            if st["status"] in ("DONE", "FAILED"):
                break
            threading.Event().wait(0.05)

        assert st["status"] == "FAILED"
    finally:
        _cleanup_user(db, u.id)
        db.close()


# 11. Ghi bữa ăn thủ công vẫn tự tick khi tạo lại chương trình mới trong cùng ngày (Đợt cũ CANCELLED period=2, Đợt mới OPEN period=1)
@pytestmark_db
def test_ghi_bua_an_tu_dong_tick_sau_khi_tao_lai_chuong_trinh_cung_ngay():
    from app.models import PlanDailyProgress
    from app.routers import tracking
    from app.schemas import ManualMealIn
    from app.services import plan_checkin, plan_progress

    db = SessionLocal()
    u, _ = _create_user(db, gender="MALE", height_cm=170.0, weight_kg=68.0, goal="LOSE_WEIGHT")
    try:
        today = plan_progress.today_vn()
        content = _valid_7_days(kcal_per_meal=600)

        # Chương trình 1 đã tới Đợt 2 (period_number=2) phủ ngày today
        p1 = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="LOSE_WEIGHT",
            daily_kcal_target=1800,
            start_date=today - timedelta(days=14),
            end_date=today + timedelta(days=69),
            status="REVISED",
            content=content,
        )
        db.add(p1)
        db.flush()
        old_series = PlanCheckinSeries(
            user_id=u.id,
            goal="LOSE_WEIGHT",
            status="CLOSED",
            started_at=today - timedelta(days=14),
            duration_months=3,
            planned_end_date=today + timedelta(days=69),
            closed_at=today,
        )
        db.add(old_series)
        db.flush()
        old_p2 = PlanCheckin(
            series_id=old_series.id,
            user_id=u.id,
            plan_id=p1.id,
            period_number=2,
            start_date=today,
            period_end=today + timedelta(days=13),
            due_date=today + timedelta(days=14),
            grace_until=today + timedelta(days=17),
            baseline_weight_kg=68.0,
            expected_weight_min_kg=66.64,
            expected_weight_max_kg=67.66,
            target_kcal_snapshot=1800,
            goal_snapshot="LOSE_WEIGHT",
            prediction_rule_version="weight-range-v1",
            status="OPEN",
        )
        db.add(old_p2)
        db.flush()

        # Tạo lại chương trình 2 trong cùng ngày -> start_new_series hủy Đợt 2 cũ thành CANCELLED và mở Đợt 1 mới (OPEN)
        p2 = NutritionPlan(
            user_id=u.id,
            version=2,
            goal="LOSE_WEIGHT",
            daily_kcal_target=1800,
            start_date=today,
            end_date=today + timedelta(days=83),
            status="ACTIVE",
            content=content,
        )
        db.add(p2)
        db.flush()
        new_c1 = plan_checkin.start_new_series(db, u, p2, today=today, baseline_weight_kg=68.0)
        db.commit()

        db.refresh(old_p2)
        assert old_p2.status == "CANCELLED"
        assert new_c1.period_number == 1
        assert new_c1.status == "OPEN"

        # Ghi thủ công Bữa trưa (Bún bò Huế)
        test_food = f"Bún bò Huế Test {u.id.hex[:6]}"
        out = tracking.them_bua_an(
            db,
            u,
            ManualMealIn(
                food_name=test_food,
                calories_kcal=480,
                meal_type="LUNCH",
                quantity=1,
                log_date=today,
            ),
        )
        assert out.plan_synced is True

        prog = (
            db.query(PlanDailyProgress)
            .filter(
                PlanDailyProgress.checkin_id == new_c1.id,
                PlanDailyProgress.progress_date == today,
            )
            .one()
        )
        assert "meal:1" in (prog.checked_items or [])
    finally:
        _cleanup_user(db, u.id)
        db.execute(text("DELETE FROM foods WHERE name = :fn"), {"fn": test_food})
        db.commit()
        db.close()


# 12. QA #1: Dị ứng ẩn tra bảng món -> nguyên liệu (match_dishes) bị chặn cả khi TẠO và khi ĐỌC
@pytest.mark.parametrize(
    ("allergen", "dish_name"),
    [
        ("Tôm", "Gỏi cuốn"),
        ("Hải sản", "Bánh xèo"),
        ("Đậu phộng", "Gỏi gà bắp cải"),
    ],
)
@pytestmark_db
def test_qa1_chan_di_ung_an_qua_bang_mon_khi_tao_va_khi_doc(allergen, dish_name):
    from app.services.guardrails import GuardProfile, validate_plan_for_activation

    prof = GuardProfile(gender="FEMALE", allergens=(allergen,), daily_kcal_target=1500)
    content = _valid_7_days(kcal_per_meal=500)
    content["days"][0]["meals"][1]["name"] = dish_name

    # Chặn khi TẠO
    ok, reasons, sanitized = validate_plan_for_activation(content, prof, target_kcal=1500)
    assert ok is False
    assert sanitized is None
    assert any(r["code"] == "ALLERGEN" for r in reasons)

    # Chặn khi ĐỌC (GET /api/v1/plans/active blocked=true)
    db = SessionLocal()
    u, tok = _create_user(db, custom_allergens=[{"name": allergen}])
    try:
        plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="LOSE_WEIGHT",
            daily_kcal_target=1500,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=83),
            status="ACTIVE",
            content=content,
        )
        db.add(plan)
        db.commit()

        client = TestClient(app)
        res = client.get("/api/v1/plans/active", headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["blocked"] is True
        assert body["block_reason_code"] == "ALLERGEN"
        assert body["content"] is None
        assert body["exercise_targets"] == []
    finally:
        _cleanup_user(db, u.id)
        db.close()


# 13. QA #2: Người có bệnh nền tự nhập đọc lộ trình cũ có HIIT -> chặn không còn HIIT hay mục tiêu 500 kcal
@pytestmark_db
def test_qa2_benh_nen_tu_nhap_chan_hiit_tren_moi_duong_doc():
    from app.services import plan_checkin, plan_progress

    db = SessionLocal()
    u, tok = _create_user(
        db,
        gender="MALE",
        height_cm=170.0,
        weight_kg=70.0,
        custom_conditions=[{"name": "Tăng huyết áp"}],
    )
    try:
        today = plan_progress.today_vn()
        content = _valid_7_days(kcal_per_meal=600, ex_name="HIIT", ex_min=45, ex_kcal=500)
        plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="LOSE_WEIGHT",
            daily_kcal_target=1800,
            start_date=today,
            end_date=today + timedelta(days=83),
            status="ACTIVE",
            content=content,
        )
        db.add(plan)
        db.flush()
        plan_checkin.start_new_series(db, u, plan, today=today, baseline_weight_kg=70.0)
        db.commit()

        client = TestClient(app)
        h = {"Authorization": f"Bearer {tok}"}

        r_act = client.get("/api/v1/plans/active", headers=h)
        assert r_act.status_code == 200, r_act.text
        body = r_act.json()
        assert body["blocked"] is True
        assert body["block_reason_code"] == "EXERCISE_UNSAFE"
        assert body["content"] is None
        assert body["exercise_targets"] == []

        assert client.get(f"/api/v1/plans/{plan.id}/days/{today}/progress", headers=h).status_code == 409
        assert client.put(
            f"/api/v1/plans/{plan.id}/days/{today}/progress",
            headers=h,
            json={"checked_items": ["exercise"]},
        ).status_code == 409
        assert plan_progress.mobile_exercise_status(db, u, today, 500.0) is None
        assert plan_progress.sync_activity_log_with_plan(db, u, today) is None
    finally:
        _cleanup_user(db, u.id)
        db.close()
