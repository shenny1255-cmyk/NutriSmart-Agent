"""Cảnh báo hành vi bỏ bữa đã khai báo; ngưỡng là quy tắc ứng dụng, không phải chẩn đoán."""
from datetime import datetime,timedelta,timezone
from app.models import MealLog,PlanDailyProgress

MEALS={'BREAKFAST':0,'LUNCH':1,'DINNER':2}


def evaluate(events):
    streak=0;previous=None;maximum=0
    for (day,slot),skipped in sorted(events.items()):
        if slot not in (0,1,2):
            continue
        index=day.toordinal()*3+slot
        streak=(streak+1 if previous==index-1 else 1) if skipped else 0
        maximum=max(maximum,streak);previous=index
    level='RED' if streak>=4 else 'ORANGE' if streak>=3 else 'NONE'
    message=('Tạm khóa bỏ thêm bữa: bạn đã ghi nhận ít nhất 4 bữa chính liên tiếp bị bỏ. Hãy ăn theo kế hoạch phù hợp và liên hệ chuyên viên nếu khó ăn hoặc không thể duy trì bữa ăn.' if level=='RED' else
             'Bạn đã ghi nhận 3 bữa chính liên tiếp bị bỏ. Hãy kiểm tra việc ăn uống và trao đổi với chuyên viên; bỏ thêm một bữa liên tiếp sẽ chuyển sang cảnh báo đỏ.' if level=='ORANGE' else '')
    return {'level':level,'blocked':level=='RED','consecutive_skips':streak,'maximum_streak':maximum,
            'message':message,'policy_type':'APP_SAFETY_RULE','source_ids':['skipped-meals','skip-hypoglycemia'],
            'medical_note':'Nếu dùng insulin hoặc thuốc có nguy cơ hạ đường huyết, bỏ hoặc trì hoãn bữa có thể làm đường huyết giảm. Khi có triệu chứng, làm theo hướng dẫn điều trị của bạn; lú lẫn nặng, co giật hoặc bất tỉnh cần cấp cứu.',
            'policy_note':'Ngưỡng 3 bữa cam / 4 bữa đỏ là quy tắc an toàn của ứng dụng, không phải ngưỡng chẩn đoán y khoa. Không có dữ liệu không được coi là bỏ bữa. Bữa phụ không tính vào chuỗi bữa chính.'}


def events_for(db,user,today):
    events={}
    rows=db.query(PlanDailyProgress).filter(PlanDailyProgress.user_id==user.id,PlanDailyProgress.progress_date<=today).all()
    for row in rows:
        for key in row.skipped_items or []:
            if key in ('meal:0','meal:1','meal:2'):
                events[(row.progress_date,int(key[-1]))]=True
    # Nhật ký thực phẩm là bằng chứng đã ăn, kể cả khi dấu bỏ bữa cũ còn tồn tại.
    meals=db.query(MealLog).filter(MealLog.user_id==user.id,MealLog.log_date<=today,MealLog.calories_kcal>0,MealLog.meal_type.in_(tuple(MEALS))).all()
    for meal in meals:
        events[(meal.log_date,MEALS[str(meal.meal_type)])]=False
    return events


def status(db,user,*,today=None):
    today=today or datetime.now(timezone(timedelta(hours=7))).date()
    return evaluate(events_for(db,user,today))
