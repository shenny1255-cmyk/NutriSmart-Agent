import random
import unittest
from app.services.program_schedule import split_periods
from app.services.weighted_schedule import make_schedule,meal_key,matches

class CustomProgramTests(unittest.TestCase):
    def test_every_valid_combination(self):
        for months in range(1,13):
            for count in range(months,months*30//7+1):
                periods=split_periods(months,count)
                self.assertEqual(len(periods),count)
                self.assertEqual(sum(periods),months*30)
                self.assertTrue(all(7<=d<=30 for d in periods))
                self.assertLessEqual(max(periods)-min(periods),1)
    def test_invalid(self):
        for m,n in [(0,1),(13,13),(3,2),(3,13),(1,0)]:
            with self.assertRaises(ValueError): split_periods(m,n)
    def test_preferences_and_no_repeat_when_available(self):
        candidates=[{'meals':[{'name':f'{"Yến mạch" if i<7 else "Cơm"} {i} bữa {slot}', 'kcal':600} for slot in range(3)],'exercise':{'name':'Đi bộ' if i%2 else 'Đạp xe','duration_min':30,'calories_kcal':100}} for i in range(30)]
        out=make_schedule(candidates,7,1800,['Yến mạch'],['Đi bộ'],rng=random.Random(10))
        self.assertEqual(out['allocation']['repeated_meals'],0)
        self.assertEqual(out['allocation']['meal_preference_actual'],round(6/21,4))
        self.assertEqual(out['allocation']['exercise_preference_actual'],round(5/7,4))
        self.assertEqual(len(out['days']),7)
    def test_shortage_disclosed(self):
        candidate={'meals':[{'name':f'Cơm {i}','kcal':600} for i in range(3)],'exercise':{'name':'Đi bộ'}}
        out=make_schedule([candidate],30,1800,[],[],rng=random.Random(1))
        self.assertEqual(out['allocation']['repeated_meals'],87)
        self.assertEqual(out['allocation']['meal_preference_target'],0)
    def test_unicode(self):
        self.assertFalse(matches('Cà chua',['Cá']))
        self.assertTrue(matches('米饭 鸡肉',['鸡肉']))
        self.assertEqual(meal_key('Cơm [100g]'),meal_key('Cơm [150g]'))

    def test_persist_15_day_period_program_to_postgres(self):
        import uuid
        from datetime import date, timedelta
        from sqlalchemy import text
        from app.database import SessionLocal, engine
        from app.models import NutritionPlan, User, UserProfile
        from app.security import hash_password
        from app.services import plan_checkin
        from app.services.body_metrics import upsert_body_metric

        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            self.skipTest("Cần PostgreSQL đang chạy")

        db = SessionLocal()
        uid = None
        try:
            tag = uuid.uuid4().hex[:8]
            u = User(
                email=f"prog15_{tag}@nutrismart.vn",
                password_hash=hash_password("Pass1234!"),
                role="USER",
                full_name="Test 15-day period",
            )
            db.add(u)
            db.flush()
            uid = u.id
            prof = db.query(UserProfile).filter(UserProfile.user_id == uid).one()
            prof.gender = "FEMALE"
            prof.birth_date = date(1995, 1, 1)
            prof.activity_level = 2
            prof.goal = "MAINTAIN"
            prof.daily_calorie_target = 1800
            upsert_body_metric(db, uid, height_cm=160.0, weight_kg=55.0)

            today = date.today()
            plan = NutritionPlan(
                user_id=uid,
                version=1,
                goal="MAINTAIN",
                daily_kcal_target=1800,
                start_date=today,
                end_date=today + timedelta(days=89),
                content={"days": [{"meals": [], "exercise": {"name": "Đi bộ"}} for _ in range(7)]},
                status="ACTIVE",
            )
            db.add(plan)
            db.flush()

            # 3 tháng / 6 kỳ -> mỗi kỳ 15 ngày (period_end = start_date + 14), không lỗi CheckViolation
            checkin = plan_checkin.start_new_series(
                db,
                u,
                plan,
                today=today,
                duration_months=3,
                baseline_weight_kg=55.0,
                checkin_count=6,
            )
            db.commit()
            db.refresh(checkin)

            self.assertEqual(checkin.period_end, today + timedelta(days=14))
            self.assertEqual(checkin.due_date, today + timedelta(days=15))
        finally:
            db.rollback()
            if uid is not None:
                db.execute(text("DELETE FROM users WHERE id = :u"), {"u": str(uid)})
                db.commit()
            db.close()

if __name__=='__main__': unittest.main()
