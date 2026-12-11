"""Đổi lịch tập bằng chênh lệch năng lượng, giữ mục tiêu nền đã bao gồm PAL.

Ngân sách vận động thường là mốc tham chiếu của ứng dụng, không phải phép đo TDEE.
Không dùng log buổi tập để cộng lần hai vào mức cần nạp.
"""
from copy import deepcopy
from datetime import timedelta
import re

from app.models import Exercise, MealLog, NutritionPlan, PlanCheckin, PlanCheckinSeries, PlanDailyProgress, TrainingProgram
from app.services import calorie, guardrails, plan_access, training, training_tracking
from app.services.body_metrics import latest_body_metric


def net_kcal(met, weight, minutes):
    return max(0, float(met) - 1) * 3.5 * float(weight) / 200 * float(minutes)


def replacement_target(base, normal_week, selected_week, *, floor):
    target = max(floor, round(base + (selected_week - normal_week) / 7))
    return target, target - base


def scale_day(day, target):
    result = deepcopy(day)
    meals = result.get('meals') or []
    main = [m for m in meals if not m.get('optional') and not re.search('phụ|snack', m.get('type', ''), re.I)]
    total = sum(float(m.get('kcal') or 0) for m in main)
    if total <= 0:
        return result
    ratio = target / total
    for meal in main:
        meal['kcal'] = round(float(meal.get('kcal') or 0) * ratio)
        for field in ('protein_g', 'carb_g', 'fat_g', 'fiber_g', 'grams', 'serving_gram'):
            if isinstance(meal.get(field), (int, float)):
                meal[field] = round(meal[field] * ratio, 1)
        meal['name'] = re.sub(r'(\d+(?:[.,]\d+)?)\s*g\b', lambda m: f'{round(float(m[1].replace(",", ".")) * ratio, 1):g}g', meal.get('name', ''))
        for component in meal.get('components') or []:
            component['grams'] = round(float(component['grams']) * ratio, 1)
        for field, value in (meal.get('nutrition') or {}).items():
            if isinstance(value, (int, float)):
                meal['nutrition'][field] = round(value * ratio, 1)
        meal['portion_factor'] = round(float(meal.get('portion_factor') or 1) * ratio, 4)
    if main:
        main[-1]['kcal'] += target - sum(m['kcal'] for m in main)
    return result


def normal_budget(db, user, plan, weight):
    days = ((plan.content or {}).get('days') or []) if plan else []
    if not days:
        from app.services import exercise_schedule
        from app.services.nutrition_context import gather_context
        catalog = [{'name': e.name, 'met': float(e.met_value or 0)} for e in db.query(Exercise).all()]
        days = [{'exercise': item} for item in exercise_schedule.build(gather_context(db, user)['profile'], catalog, 7)['days']]
    total = 0
    from app.services.plan_progress import _resolve_exercise_data
    for day in [days[i % len(days)] for i in range(7)]:
        _, minutes, gross = _resolve_exercise_data(db, user, day)
        total += max(0, gross - net_kcal(2, weight, minutes))
    return round(total, 2)


def week_meta(db, user, program):
    if not program or not program.enabled:
        return None
    info = training_tracking.profile(db, user)
    week = training.build_week(program.settings, info['goal'], training.risks_from(info['conditions']), info['weight'], bool(info['conditions']))
    return {'mode': 'ADVANCED', 'sources': ['pa-moh-vn', 'pa-who', 'pa-strength'],
            'train_days_per_week': len(week), 'weekly_minutes': sum(d['minutes'] for d in week),
            'weekly_kcal': sum(d['kcal'] for d in week), 'favorites': [],
            'mix': training.mix_summary(week, training.form_weights(program.settings)),
            'notes': ['Luyện tập nâng cao đang thay thế vận động thường.',
                      f"Trình độ: {dict(beginner='mới tập', intermediate='trung cấp', advanced='thành thạo')[program.settings['level']]}. Theo dõi từng hiệp của từng bài.",
                      'Kcal là ước tính theo bài tập, thời lượng và cân nặng; không cộng lại vào phần còn cần nạp.']}


def _update_plan(db, user, plan, series, today, target, state):
    content = deepcopy(plan.content or {})
    days = content.get('days') or []
    if not days:
        return
    rows = db.query(PlanDailyProgress).filter(PlanDailyProgress.plan_id == plan.id).all()
    touched = {row.progress_date for row in rows if any(key.startswith('meal:') for key in (row.checked_items or [])) or row.skipped_items}
    touched.update(d for (d,) in db.query(MealLog.log_date).filter(MealLog.user_id == user.id, MealLog.log_date >= plan.start_date).distinct())
    anchor = plan.start_date if content.get('schedule_version') == 1 else (series.started_at if series else plan.start_date)
    end = series.planned_end_date if series else plan.end_date
    # Trải lịch thực tế để thay ngày chưa ghi, không đổi thực đơn của ngày đã qua.
    schedule = []
    for offset in range((end - plan.start_date).days + 1):
        pdate = plan.start_date + timedelta(days=offset)
        day = deepcopy(days[(pdate - anchor).days % len(days)])
        if pdate >= today and pdate not in touched:
            day = scale_day(day, target)
        schedule.append(day)
    meta = content.get('meta') or {}
    history = list(meta.get('energy_history') or [])
    if not history:
        history.append({'date': plan.start_date.isoformat(), 'target': int(plan.daily_kcal_target)})
    history = [h for h in history if h['date'] != today.isoformat()]
    history.append({'date': today.isoformat(), 'target': target})
    state['meal_effective_from'] = (today + timedelta(days=1) if today in touched else today).isoformat()
    content.update(days=schedule, schedule_version=1, meta={**meta, 'energy_history': history, 'training_energy': state})
    plan.content = content
    plan.daily_kcal_target = target


def apply(db, user, program, today, *, rebase=False):
    """Caller khóa user trước; cùng transaction với thay thiết lập, không commit riêng."""
    metric = latest_body_metric(db, user.id)
    info = user.profile
    if not metric or not metric.weight_kg or not info or not info.daily_calorie_target:
        program.energy_state = {'status': 'MISSING_PROFILE', 'message': 'Cần cân nặng và hồ sơ calo để tính lại nhu cầu.'}
        return
    weight = float(metric.weight_kg)
    plan = db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id, NutritionPlan.status == 'ACTIVE').order_by(NutritionPlan.version.desc()).first()
    old = program.energy_state or {}
    current = int(info.daily_calorie_target)
    same_base = not rebase and current == old.get('applied_target')
    base = int(old['base_target']) if same_base else current
    normal = float(old['normal_week_net_kcal']) * weight / float(old.get('weight_kg') or weight) if same_base else normal_budget(db, user, plan, weight)
    selected = normal
    if program.enabled:
        context = training_tracking.profile(db, user)
        week = training.build_week(program.settings, context['goal'], training.risks_from(context['conditions']), weight, bool(context['conditions']))
        selected = sum(net_kcal(training.exercise_data(m)['met'], weight, training.move_minutes(m))
                       for day in week for m in day['exercises'])
    target, delta = replacement_target(base, normal, selected, floor=guardrails.min_kcal_for(str(info.gender)))
    state = {'status': 'APPLIED', 'mode': 'ADVANCED' if program.enabled else 'NORMAL',
             'base_target': base, 'previous_target': current, 'proposed_target': target, 'weight_kg': weight,
             'applied_target': target, 'delta_kcal': delta, 'normal_week_net_kcal': normal,
             'selected_week_net_kcal': round(selected, 2), 'effective_date': today.isoformat(),
             'method': 'NET_WEEKLY_REPLACEMENT_V1',
             'message': 'Mức cần nạp đã tính theo chênh lệch lịch tập mới và vận động thường, bình quân 7 ngày. Không cộng thêm kcal Nhật ký.'}
    directive = plan_access.valid_active_directive(db, user.id)
    controlled = str(info.goal) == 'MEDICAL' or (directive and directive.approved_kcal_target is not None) or plan_access.is_under_medical_control(db, user)
    if controlled:
        state.update(status='EXPERT_REVIEW_REQUIRED', applied_target=current,
                     message='Có chỉ định y tế: giữ mức đã duyệt. Mức đề xuất theo lịch tập cần Expert xem lại trước khi áp dụng.')
        if target == current:
            state.update(status='DIRECTIVE_RETAINED', message='Giữ mức cần nạp theo chỉ định đang áp dụng; lịch tập này không tạo thêm điều chỉnh kcal.')
        if target != current:
            from app.models import MedicalReview
            pending = db.query(MedicalReview).filter(MedicalReview.user_id == user.id, MedicalReview.status == 'PENDING').first()
            submitted = dict(pending.user_submitted or {}) if pending else {}
            submitted['training_energy'] = f"Đổi lịch tập: mức đang áp dụng {current} kcal/ngày; đề xuất {target} kcal/ngày. Cần đối chiếu chỉ định trước khi áp dụng."
            review = plan_access.create_or_update_pending_review(db, user, trigger_type='PROFILE_CHANGED', user_submitted=submitted, allow_replace_pending=False)
            if review:
                state['review_id'] = str(review.id)
                state['message'] += ' Đã chuyển yêu cầu vào hàng đợi chuyên viên.'
        program.energy_state = state
        return
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.user_id == user.id, PlanCheckinSeries.status == 'ACTIVE').first()
    if plan:
        db.query(NutritionPlan.id).filter(NutritionPlan.id == plan.id).with_for_update().one()
        # Check-in hoặc Expert có thể đổi target riêng: giữ mức nền của chính phiên bản đó.
        plan_old = ((plan.content or {}).get('meta') or {}).get('training_energy') or {}
        plan_base = int(plan_old['plan_base_target']) if plan_old.get('applied_target') == plan.daily_kcal_target else int(plan.daily_kcal_target) - (int(old.get('delta_kcal') or 0) if plan.daily_kcal_target == old.get('applied_target') else 0)
        plan_target = max(guardrails.min_kcal_for(str(info.gender)), plan_base + delta)
        state.update(plan_base_target=plan_base, applied_target=plan_target, proposed_target=plan_target)
        _update_plan(db, user, plan, series, today, plan_target, state)
        target = plan_target
    info.daily_calorie_target = target
    program.energy_state = state
    db.flush()


def target_on(db, user, day, fallback):
    row = db.query(NutritionPlan).join(PlanCheckin, PlanCheckin.plan_id == NutritionPlan.id).filter(
        PlanCheckin.user_id == user.id, PlanCheckin.start_date <= day, PlanCheckin.period_end >= day).order_by(PlanCheckin.created_at.desc()).first()
    history = (((row.content or {}).get('meta') or {}).get('energy_history') or []) if row else []
    return next((h['target'] for h in reversed(history) if h['date'] <= day.isoformat()), int(row.daily_kcal_target) if row else fallback)


def summary_targets(db, user, rows):
    if not rows:
        return
    periods = db.query(NutritionPlan, PlanCheckin.start_date, PlanCheckin.period_end).join(PlanCheckin, PlanCheckin.plan_id == NutritionPlan.id).filter(
        PlanCheckin.user_id == user.id, PlanCheckin.start_date <= max(r['day'] for r in rows),
        PlanCheckin.period_end >= min(r['day'] for r in rows)).order_by(PlanCheckin.created_at.desc()).all()
    for row in rows:
        plan = next((p for p, start, end in periods if start <= row['day'] <= end), None)
        history = (((plan.content or {}).get('meta') or {}).get('energy_history') or []) if plan else []
        fallback = int(plan.daily_kcal_target) if plan else row['daily_calorie_target']
        target = next((h['target'] for h in reversed(history) if h['date'] <= row['day'].isoformat()), fallback)
        row['daily_calorie_target'] = target
        row['kcal_remaining'] = float(target) - float(row['kcal_intake']) if target is not None else None


def preview_target(db, user, base):
    """Tạo nháp mới theo hồ sơ: chỉ đề xuất, không áp target của nháp vào hồ sơ."""
    program = db.get(TrainingProgram, user.id)
    metric = latest_body_metric(db, user.id)
    if not program or not program.enabled or not metric or not metric.weight_kg or plan_access.is_under_medical_control(db, user):
        return base
    old = program.energy_state or {}
    plan = db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id, NutritionPlan.status == 'ACTIVE').first()
    weight = float(metric.weight_kg)
    normal = float(old['normal_week_net_kcal']) * weight / float(old.get('weight_kg') or weight) if old.get('normal_week_net_kcal') is not None else normal_budget(db, user, plan, weight)
    context = training_tracking.profile(db, user)
    week = training.build_week(program.settings, context['goal'], training.risks_from(context['conditions']), weight, bool(context['conditions']))
    selected = sum(net_kcal(training.exercise_data(m)['met'], weight, training.move_minutes(m))
                   for d in week for m in d['exercises'])
    return replacement_target(base, normal, selected, floor=guardrails.min_kcal_for(str(user.profile.gender)))[0]


def tag_draft(db, user, content, target):
    program = db.get(TrainingProgram, user.id)
    state = (program.energy_state or {}) if program else {}
    if not program or not program.enabled or state.get('status') != 'APPLIED':
        return content
    delta = preview_target(db, user, target) - target
    return {**content, 'meta': {**(content.get('meta') or {}), 'training_energy': {
        **state, 'base_target': target - delta, 'plan_base_target': target - delta,
        'delta_kcal': delta, 'applied_target': target, 'proposed_target': target,
    }}}


def adopt_approved_plan(db, user, plan):
    """Nhận mốc của bản đã được duyệt, để lần đổi lịch sau không cộng lại delta cũ."""
    program = db.get(TrainingProgram, user.id)
    state = ((plan.content or {}).get('meta') or {}).get('training_energy')
    if program and program.enabled and state:
        delta = int(state.get('delta_kcal') or 0)
        target = int(plan.daily_kcal_target)
        program.energy_state = {**state, 'base_target': target - delta, 'plan_base_target': target - delta,
                                'applied_target': target, 'previous_target': target, 'proposed_target': target}


def adopt_directive(db, user, target):
    program = db.get(TrainingProgram, user.id)
    old = (program.energy_state or {}) if program else {}
    if program and old.get('status') == 'EXPERT_REVIEW_REQUIRED':
        delta = round((float(old['selected_week_net_kcal']) - float(old['normal_week_net_kcal'])) / 7)
        program.energy_state = {**old, 'status': 'DIRECTIVE_RETAINED', 'base_target': int(target) - delta,
                                'applied_target': int(target), 'proposed_target': int(target), 'delta_kcal': delta,
                                'message': 'Mức cần nạp theo lịch tập đã được chuyên viên xem lại và chỉ định.'}
