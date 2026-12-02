"""Nhật ký thủ công: ghi bữa ăn, buổi vận động, cập nhật cân nặng (task 13)."""
import uuid
from datetime import date, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from app.database import SessionLocal, engine
from app.services.calorie import calories_burned, manual_calories_limit


@pytest.mark.parametrize(
    "payload",
    [
        {"exercise_id": 1, "duration_min": 0},
        {"exercise_id": 1, "duration_min": 601},
        {"exercise_id": 1, "duration_min": 30, "calories_burned": 0},
        {"exercise_id": 1, "duration_min": 30, "calories_burned": 5001},
    ],
)
def test_tu_choi_du_lieu_van_dong_phi_logic(payload):
    from app.schemas import ManualActivityIn

    with pytest.raises(ValidationError):
        ManualActivityIn(**payload)


def _db_up() -> bool:
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


# ---------- Logic thuần: calo tiêu hao theo MET ----------

def test_calo_tieu_hao_theo_cong_thuc_met():
    # MET 8 (chạy bộ), 70kg, 30 phút → 8 × 3.5 × 70 / 200 × 30 = 294 kcal
    assert calories_burned(met=8.0, weight_kg=70, minutes=30) == pytest.approx(294, abs=0.5)


def test_di_bo_nhe_dot_it_calo_hon_chay_bo():
    di_bo = calories_burned(met=3.5, weight_kg=70, minutes=30)
    chay_bo = calories_burned(met=8.0, weight_kg=70, minutes=30)
    assert di_bo < chay_bo


def test_nguoi_nang_hon_dot_nhieu_calo_hon():
    assert calories_burned(met=5, weight_kg=90, minutes=40) > calories_burned(met=5, weight_kg=60, minutes=40)


def test_thieu_du_lieu_thi_tra_ve_0():
    assert calories_burned(met=None, weight_kg=70, minutes=30) == 0
    assert calories_burned(met=8.0, weight_kg=None, minutes=30) == 0
    assert calories_burned(met=8.0, weight_kg=70, minutes=0) == 0


def test_gioi_han_kcal_nhap_tay_dua_tren_met_can_nang_va_thoi_gian():
    expected, maximum = manual_calories_limit(met=3.5, weight_kg=70, minutes=1)
    assert expected == pytest.approx(4.29, abs=0.1)
    assert maximum < 30
    assert 500 > maximum


def test_thieu_can_nang_van_chan_kcal_vuot_nguong_theo_thoi_gian():
    expected, maximum = manual_calories_limit(met=3.5, weight_kg=None, minutes=1)
    assert expected == 0
    assert maximum == 30


# ---------- Tích hợp ----------

pytestmark_db = pytest.mark.skipif(not _db_up(), reason="Cần Postgres để chạy")


@pytest.fixture
def nguoi_dung():
    from app.models import BodyMetricHistory, User, UserProfile

    db = SessionLocal()
    u = User(email=f"diary-{uuid.uuid4().hex[:8]}@test.local", password_hash="x", role="USER")
    db.add(u)
    db.flush()
    db.add(UserProfile(user_id=u.id, full_name="Người ghi nhật ký", gender="MALE", birth_date=date(2000, 1, 1),
                    activity_level=3, goal="LOSE_WEIGHT", daily_calorie_target=2000))
    db.add(BodyMetricHistory(
        user_id=u.id,
        recorded_at=date.today(),
        height_cm=170,
        weight_kg=70,
    ))
    db.commit()

    yield db, u

    db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(u.id)})
    db.commit()
    db.close()


@pytestmark_db
def test_ghi_bua_an_thu_cong_roi_liet_ke_va_xoa(nguoi_dung):
    from app.routers.tracking import them_bua_an, danh_sach_bua_an, xoa_bua_an
    from app.schemas import ManualMealIn

    db, u = nguoi_dung
    ket_qua = them_bua_an(db, u, ManualMealIn(
        food_name="Phở bò", calories_kcal=430, meal_type="BREAKFAST", quantity=2,
    ))
    # 430 kcal × 2 phần
    assert ket_qua.calories_kcal == pytest.approx(860, abs=0.5)
    assert ket_qua.plan_synced is False      # chưa có lộ trình thì không báo đã đồng bộ

    hom_nay = danh_sach_bua_an(db, u, date.today())
    assert [m.food_name for m in hom_nay] == ["Phở bò"]

    xoa_bua_an(db, u, ket_qua.id)
    assert danh_sach_bua_an(db, u, date.today()) == []


@pytestmark_db
def test_khong_tao_trung_mon_da_co_trong_danh_muc(nguoi_dung):
    from app.models import Food
    from app.routers.tracking import them_bua_an
    from app.schemas import ManualMealIn

    db, u = nguoi_dung
    truoc = db.query(Food).filter(Food.name == "Phở bò").count()
    them_bua_an(db, u, ManualMealIn(food_name="Phở bò", calories_kcal=430, meal_type="LUNCH"))
    assert db.query(Food).filter(Food.name == "Phở bò").count() == truoc


@pytestmark_db
def test_ghi_van_dong_tu_dong_tinh_calo_theo_met(nguoi_dung):
    from app.models import Exercise
    from app.routers.tracking import them_van_dong, danh_sach_van_dong
    from app.schemas import ManualActivityIn

    db, u = nguoi_dung
    chay_bo = db.query(Exercise).filter(Exercise.name == "Chạy bộ").first()
    assert chay_bo, "Seed thiếu bài tập 'Chạy bộ'"

    ket_qua = them_van_dong(db, u, ManualActivityIn(exercise_id=chay_bo.id, duration_min=30))
    # MET 8 × 70kg × 30 phút
    assert ket_qua.calories_burned == pytest.approx(294, abs=1)
    assert [a.exercise_name for a in danh_sach_van_dong(db, u, date.today())] == ["Chạy bộ"]


@pytestmark_db
def test_nguoi_dung_tu_nhap_calo_thi_khong_tinh_lai(nguoi_dung):
    from app.models import Exercise
    from app.routers.tracking import them_van_dong
    from app.schemas import ManualActivityIn

    db, u = nguoi_dung
    ex = db.query(Exercise).first()
    ket_qua = them_van_dong(db, u, ManualActivityIn(
        exercise_id=ex.id, duration_min=30, calories_burned=200,
    ))
    assert ket_qua.calories_burned == pytest.approx(200, abs=0.5)


@pytestmark_db
def test_chan_kcal_thiet_bi_phi_logic_so_voi_thoi_gian(nguoi_dung):
    from fastapi import HTTPException
    from app.models import Exercise
    from app.routers.tracking import them_van_dong
    from app.schemas import ManualActivityIn

    db, u = nguoi_dung
    ex = db.query(Exercise).first()
    with pytest.raises(HTTPException) as exc:
        them_van_dong(db, u, ManualActivityIn(
            exercise_id=ex.id, duration_min=1, calories_burned=500,
        ))
    assert exc.value.status_code == 422
    assert "quá cao" in str(exc.value.detail)


@pytestmark_db
def test_cap_nhat_can_nang_ghi_lich_su_va_tinh_lai_bmi(nguoi_dung):
    from app.routers.tracking import cap_nhat_can_nang, lich_su_can_nang
    from app.schemas import WeightIn

    db, u = nguoi_dung
    ket_qua = cap_nhat_can_nang(db, u, WeightIn(weight_kg=68))

    assert float(ket_qua.weight_kg) == pytest.approx(68, abs=0.01)
    # BMI = 68 / 1.7² ≈ 23.53 - tính toán động từ height_cm và weight_kg
    assert float(ket_qua.bmi) == pytest.approx(23.53, abs=0.05) # type: ignore
    lich_su = lich_su_can_nang(db, u, days=30)
    assert [float(r.weight_kg) for r in lich_su] == [pytest.approx(68, abs=0.01)]


@pytestmark_db
def test_ghi_de_khi_can_nang_cap_nhat_hai_lan_trong_ngay(nguoi_dung):
    from app.routers.tracking import cap_nhat_can_nang, lich_su_can_nang
    from app.schemas import WeightIn

    db, u = nguoi_dung
    cap_nhat_can_nang(db, u, WeightIn(weight_kg=68))
    cap_nhat_can_nang(db, u, WeightIn(weight_kg=67.5))

    lich_su = lich_su_can_nang(db, u, days=30)
    assert len(lich_su) == 1
    assert float(lich_su[0].weight_kg) == pytest.approx(67.5, abs=0.01)


@pytestmark_db
def test_lich_su_can_nang_sap_xep_tang_dan_theo_ngay(nguoi_dung):
    from app.routers.tracking import cap_nhat_can_nang, lich_su_can_nang
    from app.schemas import WeightIn

    db, u = nguoi_dung
    cap_nhat_can_nang(db, u, WeightIn(weight_kg=70, recorded_at=date.today() - timedelta(days=5)))
    cap_nhat_can_nang(db, u, WeightIn(weight_kg=69, recorded_at=date.today() - timedelta(days=2)))
    cap_nhat_can_nang(db, u, WeightIn(weight_kg=68))

    ngay = [r.recorded_at for r in lich_su_can_nang(db, u, days=30)]
    assert ngay == sorted(ngay)


@pytestmark_db
def test_dong_bo_cong_don_nhieu_buoi_tap_sang_lo_trinh(nguoi_dung):
    from app.models import ActivityLog, Exercise, NutritionPlan, PlanDailyProgress
    from app.routers.tracking import them_van_dong, xoa_van_dong
    from app.schemas import ManualActivityIn
    from app.services import plan_checkin, plan_progress

    db, u = nguoi_dung
    today = plan_progress.today_vn()
    ex = db.query(Exercise).first()
    assert ex is not None

    day_template = {
        "day": 1,
        "meals": [
            {"type": "Sáng", "name": "Phở", "kcal": 500},
            {"type": "Trưa", "name": "Cơm", "kcal": 650},
            {"type": "Tối", "name": "Canh rau củ [150g]", "kcal": 550},
        ],
        "exercise": {"name": "Chạy bộ", "duration_min": 30, "calories_kcal": 250},
    }
    plan = NutritionPlan(
        user_id=u.id,
        version=1,
        goal="LOSE_WEIGHT",
        daily_kcal_target=1800,
        start_date=today,
        end_date=today + timedelta(days=83),
        status="ACTIVE",
        content={"days": [day_template] * 7},
    )
    db.add(plan)
    db.flush()

    checkin = plan_checkin.start_new_series(
        db, u, plan, today=today, duration_months=3, baseline_weight_kg=70.0
    )
    db.commit()

    # Lần 1: tập 120 kcal (< 250 kcal mục tiêu) -> chưa tick exercise
    log1 = them_van_dong(db, u, ManualActivityIn(exercise_id=ex.id, duration_min=15, calories_burned=120))
    prog = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == today,
    ).first()
    assert prog is None or "exercise" not in (prog.checked_items or [])

    # Lần 2: tập thêm 140 kcal (tổng 260 >= 250 kcal) -> tự động tick exercise
    log2 = them_van_dong(db, u, ManualActivityIn(exercise_id=ex.id, duration_min=20, calories_burned=140))
    prog = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == today,
    ).one()
    assert "exercise" in (prog.checked_items or [])

    # Không tạo log PLAN bù trùng lặp
    plan_logs = db.query(ActivityLog).filter(
        ActivityLog.user_id == u.id,
        ActivityLog.source_type == "PLAN",
    ).count()
    assert plan_logs == 0

    # Xóa lần 2 -> tổng còn 120 < 250 kcal -> tự động bỏ tick exercise
    xoa_van_dong(db, u, log2.id)
    db.refresh(prog)
    assert "exercise" not in (prog.checked_items or [])

    # Cleanup log1
    xoa_van_dong(db, u, log1.id)


def _tao_lo_trinh(db, u, exercise=None):
    """Tạo lộ trình ACTIVE + Đợt OPEN bắt đầu hôm nay, mẫu 7 ngày giống nhau."""
    from app.models import NutritionPlan
    from app.services import plan_checkin, plan_progress

    today = plan_progress.today_vn()
    day_template = {
        "day": 1,
        "meals": [
            {"type": "Sáng", "name": "Phở", "kcal": 500},
            {"type": "Trưa", "name": "Cơm", "kcal": 650},
            {"type": "Tối", "name": "Canh rau củ [150g]", "kcal": 550},
        ],
        "exercise": exercise if exercise is not None
        else {"name": "Chạy bộ", "duration_min": 30, "calories_kcal": 250},
    }
    plan = NutritionPlan(
        user_id=u.id, version=1, goal="LOSE_WEIGHT", daily_kcal_target=1800,
        start_date=today, end_date=today + timedelta(days=83), status="ACTIVE",
        content={"days": [day_template] * 7},
    )
    db.add(plan)
    db.flush()
    checkin = plan_checkin.start_new_series(
        db, u, plan, today=today, duration_months=3, baseline_weight_kg=70.0
    )
    db.commit()
    return plan, checkin, today


def _tien_do(db, checkin, ngay):
    from app.models import PlanDailyProgress
    db.expire_all()
    return db.query(PlanDailyProgress).filter(
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == ngay,
    ).first()


def _log_plan_exercise(db, u):
    from app.models import ActivityLog
    return db.query(ActivityLog).filter(
        ActivityLog.user_id == u.id,
        ActivityLog.source_type == "PLAN",
        ActivityLog.source_item_key == "exercise",
    ).all()


@pytestmark_db
def test_tick_tay_khong_bi_go_khi_ghi_them_buoi_tap_chua_du(nguoi_dung):
    """Người dùng tự tick vận động -> ghi thêm buổi tập nhỏ không được gỡ tick, kcal bù tính lại."""
    from app.models import Exercise
    from app.routers.tracking import them_van_dong, xoa_van_dong
    from app.schemas import ManualActivityIn
    from app.services import plan_progress

    db, u = nguoi_dung
    plan, checkin, today = _tao_lo_trinh(db, u)
    ex = db.query(Exercise).first()

    # Tick tay -> tạo log PLAN bù đủ 250 kcal
    plan_progress.save_progress(db, u, plan.id, today, ["exercise"], today=today)
    db.commit()
    assert [float(a.calories_burned) for a in _log_plan_exercise(db, u)] == [250.0]

    # Ghi thêm 50 kcal (tổng nhật ký 50 < 250) -> vẫn giữ tick, log bù còn 200 (không đếm trùng)
    log = them_van_dong(db, u, ManualActivityIn(exercise_id=ex.id, duration_min=10, calories_burned=50))
    assert "exercise" in (_tien_do(db, checkin, today).checked_items or [])
    assert [float(a.calories_burned) for a in _log_plan_exercise(db, u)] == [200.0]

    # Xóa buổi tập đó -> tick tay vẫn còn, log bù quay về 250
    xoa_van_dong(db, u, log.id)
    assert "exercise" in (_tien_do(db, checkin, today).checked_items or [])
    assert [float(a.calories_burned) for a in _log_plan_exercise(db, u)] == [250.0]

    # Nhật ký đạt đủ 260 kcal -> bỏ log bù, giữ tick
    them_van_dong(db, u, ManualActivityIn(exercise_id=ex.id, duration_min=40, calories_burned=260))
    assert "exercise" in (_tien_do(db, checkin, today).checked_items or [])
    assert _log_plan_exercise(db, u) == []


@pytestmark_db
def test_buoi_tap_ngay_tuong_lai_bi_tu_choi_va_khong_tick_truoc(nguoi_dung):
    from datetime import datetime, time
    from fastapi import HTTPException
    from app.models import ActivityLog, Exercise
    from app.routers.tracking import LOCAL_TIMEZONE, them_van_dong
    from app.schemas import ManualActivityIn
    from app.services import plan_progress

    db, u = nguoi_dung
    _, checkin, today = _tao_lo_trinh(db, u)
    ex = db.query(Exercise).first()
    ngay_mai = today + timedelta(days=1)

    with pytest.raises(HTTPException) as err:
        them_van_dong(db, u, ManualActivityIn(
            exercise_id=ex.id, duration_min=40, calories_burned=300,
            started_at=datetime.combine(ngay_mai, time(8, 0), tzinfo=LOCAL_TIMEZONE),
        ))
    assert err.value.status_code == 422
    db.rollback()
    assert db.query(ActivityLog).filter(ActivityLog.user_id == u.id).count() == 0
    assert _tien_do(db, checkin, ngay_mai) is None

    # Gọi trực tiếp hàm sync cho ngày tương lai cũng không được tick trước
    assert plan_progress.sync_activity_log_with_plan(db, u, ngay_mai) is None
    assert _tien_do(db, checkin, ngay_mai) is None


@pytestmark_db
def test_buoi_tap_23h_khong_mui_gio_tinh_theo_gio_viet_nam(nguoi_dung):
    """started_at không kèm múi giờ được hiểu là giờ VN; tập 23:30 vẫn tính vào đúng ngày."""
    from datetime import datetime, time
    from app.models import Exercise
    from app.routers.tracking import LOCAL_TIMEZONE, them_van_dong
    from app.schemas import ManualActivityIn

    db, u = nguoi_dung
    _, checkin, today = _tao_lo_trinh(db, u)
    ex = db.query(Exercise).first()

    log = them_van_dong(db, u, ManualActivityIn(
        exercise_id=ex.id, duration_min=40, calories_burned=260,
        started_at=datetime.combine(today, time(23, 30)),  # naive
    ))
    assert log.started_at.astimezone(LOCAL_TIMEZONE).date() == today
    assert log.started_at.astimezone(LOCAL_TIMEZONE).hour == 23
    assert "exercise" in (_tien_do(db, checkin, today).checked_items or [])


@pytestmark_db
def test_bai_tap_lo_trinh_kcal_none_hoac_0_khong_crash(nguoi_dung):
    from app.models import Exercise
    from app.routers.tracking import them_van_dong
    from app.schemas import ManualActivityIn

    db, u = nguoi_dung
    # Không kcal, không số phút -> chỉ cần có vận động là đạt
    _, checkin, today = _tao_lo_trinh(db, u, exercise={"name": "Tự do", "calories_kcal": None})
    ex = db.query(Exercise).first()
    them_van_dong(db, u, ManualActivityIn(exercise_id=ex.id, duration_min=10, calories_burned=30))
    assert "exercise" in (_tien_do(db, checkin, today).checked_items or [])


@pytestmark_db
def test_khong_co_lo_trinh_thi_ghi_buoi_tap_binh_thuong(nguoi_dung):
    from app.models import Exercise
    from app.routers.tracking import them_van_dong, xoa_van_dong
    from app.schemas import ManualActivityIn
    from app.services import plan_progress

    db, u = nguoi_dung
    ex = db.query(Exercise).first()
    log = them_van_dong(db, u, ManualActivityIn(exercise_id=ex.id, duration_min=10, calories_burned=30))
    assert plan_progress.sync_activity_log_with_plan(db, u) is None
    xoa_van_dong(db, u, log.id)


@pytestmark_db
def test_muc_tieu_kcal_van_dong_moi_ngay_cho_giao_dien(nguoi_dung):
    """Lộ trình thiếu kcal -> backend ước tính theo MET để UI hiện cùng ngưỡng với logic tick."""
    from app.services import plan_progress

    db, u = nguoi_dung
    plan, _, _ = _tao_lo_trinh(db, u, exercise={"name": "Đi bộ", "duration_min": 30})
    targets = plan_progress.exercise_targets(db, u, plan)
    assert len(targets) == 7
    assert all(t > 0 for t in targets)

    from app.models import NutritionPlan
    plan2 = NutritionPlan(content={"days": [{"exercise": {"name": "Chạy bộ", "calories_kcal": 250}}] * 7})
    assert plan_progress.exercise_targets(db, u, plan2) == [250.0] * 7
    assert plan_progress.exercise_targets(db, u, NutritionPlan(content=None)) == []
