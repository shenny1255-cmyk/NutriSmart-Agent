"""Tác vụ nền sinh và điều chỉnh lộ trình; tách hoàn toàn lúc gọi AI khỏi transaction DB."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone, timedelta
from types import SimpleNamespace

from app.database import SessionLocal
from app.config import settings
from app.models import (
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    User,
    UserAllergen,
    UserMedicalCondition,
)
from app.services import guardrails, llm, plan_access, plan_checkin, plan_generator
from app.services.body_metrics import latest_body_metric
from app.services.nutrition_context import gather_context, tracking_summary

log = logging.getLogger("nutrismart.plan_jobs")

PLAN_JOB_DEADLINE_SECONDS = 600.0


@dataclass
class PlanJob:
    id: str
    user_id: uuid.UUID
    job_type: str = "GENERATE"   # "GENERATE" | "ADJUSTMENT"
    target_id: uuid.UUID | None = None
    status: str = "QUEUED"
    plan_id: uuid.UUID | None = None
    plan_status: str | None = None
    next_checkin_id: uuid.UUID | None = None
    error: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    target_kcal: int | None = None
    duration_months: int = 3
    checkin_count: int | None = None
    expected_active_plan_id: uuid.UUID | None = None
    profile_data: dict | None = None
    baseline_weight_kg: float | None = None
    target_weight_kg: float | None = None
    goal_weeks: int | None = None
    goal_risk_level: str | None = None
    risk_accepted: bool = False
    note: str | None = None
    expected_recommendation: str | None = None
    expected_proposed_kcal: int | None = None


_jobs: dict[str, PlanJob] = {}
_user_jobs: dict[uuid.UUID, str] = {}
_lock = threading.Lock()


def profile_version_token(
    db,
    user: User,
    active_plan_id: uuid.UUID | None,
) -> str:
    """Dấu phiên bản hồ sơ + lộ trình đang chạy (không gồm cân nặng, không dùng updated_at)."""
    info = user.profile
    cond_ids = sorted(
        int(r[0])
        for r in db.query(UserMedicalCondition.condition_id)
        .filter(UserMedicalCondition.user_id == user.id)
        .all()
    )
    all_ids = sorted(
        int(r[0])
        for r in db.query(UserAllergen.allergen_id)
        .filter(UserAllergen.user_id == user.id)
        .all()
    )
    custom_conds = sorted(
        str(x).strip().lower()
        for x in (getattr(info, "custom_conditions", None) or [])
        if str(x).strip()
    )
    custom_alls = sorted(
        str(x.get("name", "") if isinstance(x, dict) else x).strip().lower()
        for x in (getattr(info, "custom_allergens", None) or [])
        if str(x.get("name", "") if isinstance(x, dict) else x).strip()
    )
    payload = {
        "goal": str(getattr(info, "goal", "") or ""),
        "gender": str(getattr(info, "gender", "") or ""),
        "activity_level_id": getattr(info, "activity_level_id", None),
        "condition_ids": cond_ids,
        "custom_conditions": custom_conds,
        "allergen_ids": all_ids,
        "custom_allergens": custom_alls,
        "food_preferences": sorted(str(x) for x in (getattr(info, "food_preferences", None) or [])),
        "food_dislikes": sorted(str(x) for x in (getattr(info, "food_dislikes", None) or [])),
        "food_items": [sorted(i.get("code", "") for i in (getattr(info, f, None) or []))
                       for f in ("food_favorite_items", "food_dislike_items")],
        "exercise_preferences": sorted(str(x) for x in (getattr(info, "exercise_preferences", None) or [])),
        "custom_exercise_preferences": sorted(str(x) for x in (getattr(info, "custom_exercise_preferences", None) or [])),
        "active_plan_id": str(active_plan_id) if active_plan_id else None,
    }
    from app.services import medical_records
    payload['medical_records_version'] = medical_records.version_token(db, user)
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _fail_job(job: PlanJob, code: str, message: str) -> None:
    with _lock:
        job.status = "FAILED"
        job.error_code = code
        job.error_message = message
        job.error = message


def _run(job_id: str) -> None:
    with _lock:
        job = _jobs[job_id]
        job.status = "RUNNING"

    deadline = time.monotonic() + min(PLAN_JOB_DEADLINE_SECONDS, settings.PLAN_JOB_BUDGET_SECONDS)

    try:
        # --- PHA A: Đọc snapshot + dấu phiên bản rồi ĐÓNG hẳn kết nối DB trước khi gọi AI ---
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == job.user_id).first()  # type: ignore
            if not user or not user.profile:
                _fail_job(job, "PROFILE_INCOMPLETE", "Chưa có hồ sơ sức khỏe.")
                return
            active = (
                db.query(NutritionPlan)
                .filter(NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE")  # type: ignore
                .order_by(NutritionPlan.version.desc())  # type: ignore
                .first()
            )
            actual_active_id = active.id if active else None
            if actual_active_id != job.expected_active_plan_id:
                _fail_job(job, "PLAN_CHANGED", "Lộ trình hiện tại đã thay đổi; vui lòng tải lại trang.")
                return

            program_days = job.duration_months * 30 if job.checkin_count is not None else None
            if job.job_type == "ADJUSTMENT":
                program_days = None
                checkin = db.query(PlanCheckin).filter(
                    PlanCheckin.id == job.target_id, PlanCheckin.user_id == user.id  # type: ignore
                ).first()
                if not checkin or checkin.status != "COMPLETED" or checkin.decision is not None:
                    _fail_job(job, "CHECKIN_CHANGED", "Kỳ check-in đã thay đổi trạng thái; không thể áp dụng điều chỉnh.")
                    return

            if job.job_type == "ADJUSTMENT":
                series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()
                if getattr(series, "period_days", None):
                    program_days = sum(plan_checkin.period_lengths(series)[checkin.period_number:])
                    if program_days < 7:
                        _fail_job(job, "FINAL_PERIOD", "Chương trình đã đến đợt cuối.")
                        return
            approved_directive = plan_access.valid_active_directive(db, user.id)
            expected_directive_id = str(approved_directive.id) if approved_directive else None
            expected_token = profile_version_token(db, user, actual_active_id)
            profile_data = dict(job.profile_data) if job.profile_data else dict(gather_context(db, user).get("profile") or {})
            from app.services import medical_records
            from app.services import reviewed_health
            reviewed_health.merge_into_generation(db, user, profile_data)
            if approved_directive:
                # Chỉ dùng nội dung đã được EXPERT xác nhận, không dùng OCR thô.
                profile_data["medical_guidelines"] = {
                    "guideline_notes": approved_directive.guideline_notes,
                    "macro_reference_notes": approved_directive.macro_reference_notes,
                    "source_reference": approved_directive.source_reference,
                }
            metric = latest_body_metric(db, user.id)
            if profile_data.get("weight_kg") is None and metric and metric.weight_kg is not None:
                profile_data["weight_kg"] = float(metric.weight_kg)
            target_kcal = job.target_kcal or int(user.profile.daily_calorie_target or 2000)
            tracking = tracking_summary(db, user.id)
            latest = (
                db.query(NutritionPlan)
                .filter(NutritionPlan.user_id == user.id)  # type: ignore
                .order_by(NutritionPlan.version.desc())  # type: ignore
                .first()
            )
            previous = plan_generator.previous_meal_names(latest.content) if latest is not None else []
            exercises_catalog = plan_generator.load_exercises_catalog(db)
            force_med_local = llm._requires_local_for_medical(user, db=db)
            user_ref = SimpleNamespace(
                id=user.id,
                _force_medical_local=force_med_local,
                profile=SimpleNamespace(
                    ai_local_only=bool(getattr(user.profile, "ai_local_only", False)),
                    full_name=getattr(user.profile, "full_name", None),
                ),
            )
        except Exception:  # noqa: BLE001
            log.exception("Lỗi đọc snapshot cho job %s", job_id)
            _fail_job(job, "SNAPSHOT_ERROR", "Không thể khởi tạo dữ liệu tạo lộ trình.")
            return
        finally:
            db.close()

        # --- PHA B: Gọi AI ngoài transaction & KHÔNG giữ kết nối DB ---
        try:
            generator = plan_generator.generate_program_content if program_days else plan_generator.generate_content_with_repair
            content = generator(
                **({"program_days": program_days} if program_days else {}),
                profile_data=profile_data,
                target=target_kcal,
                note=job.note,
                tracking=tracking,
                previous_meals=previous,
                exercises_catalog=exercises_catalog,
                user=user_ref,
                deadline_monotonic=deadline,
            )
        except ValueError as exc:
            log.warning("Job %s không tạo được thực đơn an toàn: %s", job_id, exc)
            _fail_job(job, "SAFETY_VALIDATION_FAILED", str(exc))
            return
        except Exception:  # noqa: BLE001
            log.exception("Lỗi sinh nội dung ở job %s", job_id)
            _fail_job(job, "GENERATION_FAILED", "Không thể tạo thực đơn an toàn lúc này. Vui lòng thử lại.")
            return

        # --- PHA C: Transaction cuối ngắn - khóa users FOR UPDATE, đọc lại từ DB, kiểm tra lại rồi lưu ---
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == job.user_id).with_for_update(of=User).first()  # type: ignore
            if not user or not user.profile:
                _fail_job(job, "PROFILE_INCOMPLETE", "Chưa có hồ sơ sức khỏe.")
                return
            db.refresh(user)

            # Kiểm tra lại quyền duyệt y tế ở transaction cuối (chống thu hồi duyệt khi AI đang chạy)
            access = plan_access.get_plan_access(db, user)
            if not access["can_generate"]:
                _fail_job(
                    job,
                    access["reason_code"] or "MEDICAL_REVIEW_REQUIRED",
                    access["message"] or "Không đủ điều kiện phê duyệt y tế để kích hoạt lộ trình.",
                )
                return
            directive = plan_access.valid_active_directive(db, user.id)
            if (str(directive.id) if directive else None) != expected_directive_id:
                _fail_job(job, "DIRECTIVE_CHANGED", "Chỉ định đã thay đổi trong khi AI xử lý. Cần tạo lại nháp.")
                return
            if (
                directive is not None
                and directive.approved_kcal_target is not None
                and int(directive.approved_kcal_target) != int(target_kcal)
            ):
                _fail_job(
                    job,
                    "DIRECTIVE_CHANGED",
                    "Mức calo chỉ định vừa được cập nhật; vui lòng tạo lại lộ trình mới.",
                )
                return

            active = (
                db.query(NutritionPlan)
                .filter(NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE")  # type: ignore
                .with_for_update()
                .first()
            )
            actual_active_id = active.id if active else None
            if actual_active_id != job.expected_active_plan_id:
                _fail_job(job, "PLAN_CHANGED", "Lộ trình hiện tại đã thay đổi; vui lòng tải lại trang.")
                return

            fresh_token = profile_version_token(db, user, actual_active_id)
            if fresh_token != expected_token:
                _fail_job(
                    job,
                    "PROFILE_CHANGED",
                    "Hồ sơ sức khỏe hoặc dị ứng/bệnh nền vừa thay đổi trong lúc tạo lộ trình. Vui lòng thử lại.",
                )
                return

            fresh_profile = guardrails.profile_from_user(user)
            fresh_metric = latest_body_metric(db, user.id)
            fresh_weight = float(fresh_metric.weight_kg) if fresh_metric and fresh_metric.weight_kg is not None else None
            fresh_catalog = plan_generator.load_exercises_catalog(db)
            ok, reasons, sanitized = guardrails.validate_plan_for_activation(
                content,
                fresh_profile,
                target_kcal=target_kcal,
                exercises_catalog=fresh_catalog,
                weight_kg=fresh_weight,
                check_deviation=True,
                allow_exercise_fallback=content.get("schedule_version") != 1,
            )
            if not ok or sanitized is None:
                msg = "; ".join(r["message"] for r in reasons) if reasons else "Thực đơn không đạt kiểm tra an toàn."
                _fail_job(job, "SAFETY_VALIDATION_FAILED", msg)
                return

            today = date.today()
            if job.job_type == "ADJUSTMENT":
                checkin = (
                    db.query(PlanCheckin)
                    .filter(PlanCheckin.id == job.target_id, PlanCheckin.user_id == user.id)  # type: ignore
                    .with_for_update()
                    .first()
                )
                if not checkin or checkin.status != "COMPLETED" or checkin.decision is not None:
                    _fail_job(job, "CHECKIN_CHANGED", "Kỳ check-in đã được xử lý hoặc mở lại trước khi hoàn tất.")
                    return
                if (
                    checkin.recommendation != job.expected_recommendation
                    or checkin.proposed_kcal_target != job.expected_proposed_kcal
                ):
                    _fail_job(job, "CHECKIN_CHANGED", "Đề xuất điều chỉnh đã thay đổi; vui lòng thử lại.")
                    return
                series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()  # type: ignore
                if checkin.period_number >= len(plan_checkin.period_lengths(series)):
                    _fail_job(job, "FINAL_PERIOD", "Chương trình đã đến Đợt cuối; không thể áp dụng thêm điều chỉnh.")
                    return

                sanitized = dict(sanitized)
                if expected_directive_id:
                    sanitized['medical_directive_id'] = expected_directive_id
                sanitized['program_config'] = {
                    'medical_records_version': medical_records.version_token(db, user),
                    'medical_document_ids': profile_data['medical_records']['document_ids'],
                    'adjustment_checkin_id': str(checkin.id),
                    'expected_active_plan_id': str(actual_active_id),
                    'expected_recommendation': job.expected_recommendation,
                    'expected_proposed_kcal': job.expected_proposed_kcal,
                }
                plan = plan_generator.persist_generated_plan(
                    db, user, content=sanitized, target=target_kcal,
                    goal=str(user.profile.goal), parent_plan_id=actual_active_id,
                    status='PENDING_EXPERT_REVIEW',
                    end_date=series.planned_end_date, record_weight=True,
                )
                db.flush()
                db.commit()
                with _lock:
                    job.status = 'DONE'
                    job.plan_id = plan.id
                    job.plan_status = 'PENDING_EXPERT_REVIEW'
            else:
                target_plan_status = "PENDING_EXPERT_REVIEW"
                sanitized = dict(sanitized)
                if expected_directive_id:
                    sanitized["medical_directive_id"] = expected_directive_id
                sanitized["program_config"] = {
                    'medical_records_version': medical_records.version_token(db, user),
                    "medical_document_ids": profile_data['medical_records']['document_ids'],
                    "duration_months": job.duration_months,
                    "expected_active_plan_id": str(actual_active_id) if actual_active_id else None,
                    "checkin_count": job.checkin_count,
                    "baseline_weight_kg": job.baseline_weight_kg,
                    "target_weight_kg": job.target_weight_kg,
                    "goal_weeks": job.goal_weeks,
                    "goal_risk_level": job.goal_risk_level,
                    "risk_accepted": job.risk_accepted,
                }
                end_date = today + timedelta(days=job.duration_months * 30 - 1) if job.checkin_count is not None else plan_checkin.program_end_date(today, job.duration_months)
                plan = plan_generator.persist_generated_plan(
                    db,
                    user,
                    content=sanitized,
                    target=target_kcal,
                    goal=str(profile_data.get("goal") or user.profile.goal),
                    status=target_plan_status,
                    start_date=today,
                    end_date=end_date,
                    record_weight=(job.profile_data is None),
                )
                db.flush()
                db.commit()
                with _lock:
                    job.status = "DONE"
                    job.plan_id = plan.id
                    job.plan_status = target_plan_status
        except Exception:  # noqa: BLE001 - không trả exception thô cho người dùng
            db.rollback()
            log.exception("Lỗi transaction cuối ở job %s", job_id)
            _fail_job(job, "SAVE_FAILED", "Không thể lưu lộ trình do xung đột dữ liệu. Vui lòng thử lại.")
        finally:
            db.close()
    finally:
        with _lock:
            if _user_jobs.get(job.user_id) == job_id:
                del _user_jobs[job.user_id]


def enqueue(
    user_id: uuid.UUID,
    *,
    job_type: str = "GENERATE",
    target_id: uuid.UUID | None = None,
    target_kcal: int | None = None,
    duration_months: int = 3,
    checkin_count: int | None = None,
    expected_active_plan_id: uuid.UUID | None = None,
    profile_data: dict | None = None,
    baseline_weight_kg: float | None = None,
    note: str | None = None,
    expected_recommendation: str | None = None,
    expected_proposed_kcal: int | None = None,
    target_weight_kg: float | None = None,
    goal_weeks: int | None = None,
    goal_risk_level: str | None = None,
    risk_accepted: bool = False,
) -> PlanJob:
    with _lock:
        existing_id = _user_jobs.get(user_id)
        if existing_id:
            existing = _jobs[existing_id]
            same_request = (
                existing.job_type == job_type
                and existing.target_id == target_id
                and existing.target_kcal == target_kcal
                and existing.duration_months == duration_months
                and existing.checkin_count == checkin_count
                and existing.expected_active_plan_id == expected_active_plan_id
                and existing.baseline_weight_kg == baseline_weight_kg
            )
            if same_request:
                return existing
            raise RuntimeError("Đang có một tác vụ xử lý lộ trình khác đang chạy. Vui lòng đợi hoàn tất.")

        job = PlanJob(
            id=uuid.uuid4().hex,
            user_id=user_id,
            job_type=job_type,
            target_id=target_id,
            target_kcal=target_kcal,
            duration_months=duration_months,
            checkin_count=checkin_count,
            expected_active_plan_id=expected_active_plan_id,
            profile_data=profile_data,
            baseline_weight_kg=baseline_weight_kg,
            target_weight_kg=target_weight_kg,
            goal_weeks=goal_weeks,
            goal_risk_level=goal_risk_level,
            risk_accepted=risk_accepted,
            note=note,
            expected_recommendation=expected_recommendation,
            expected_proposed_kcal=expected_proposed_kcal,
        )
        _jobs[job.id] = job
        _user_jobs[user_id] = job.id
    worker = threading.Thread(target=_run, args=(job.id,), daemon=True)
    try:
        worker.start()
    except Exception:
        with _lock:
            _jobs.pop(job.id, None)
            if _user_jobs.get(user_id) == job.id:
                _user_jobs.pop(user_id, None)
        raise
    return job


def get(job_id: str, user_id: uuid.UUID) -> PlanJob | None:
    with _lock:
        job = _jobs.get(job_id)
        if job and job.user_id == user_id:
            return job
        return None
