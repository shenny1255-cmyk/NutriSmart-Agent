from copy import deepcopy
import pytest
from app.services import plan_generator, guardrails
from app.config import settings


@pytest.mark.parametrize('name,kcal,allergens,expected',[
    ('Táo [100g]',80,[],4),
    ('Sữa bò [100g]',80,['Sữa bò'],3),
    ('Táo [100g]',500,[],3),
])
def test_generated_snack_is_optional_or_omitted_if_unsafe(monkeypatch,name,kcal,allergens,expected):
    day={'meals':[{'type':slot,'name':f'Cơm gà {slot} [150g]','kcal':600}
                  for slot in ['Sáng','Trưa','Tối']],
         'exercise':{'name':'Đi bộ','duration_min':30,'calories_kcal':100},
         'snack':{'type':'Phụ','name':name,'kcal':kcal}}
    monkeypatch.setattr(settings,'PLAN_PROGRAM_MAX_BATCHES',1)
    monkeypatch.setattr(plan_generator,'generate_content_with_repair',lambda **kw:{'days':[deepcopy(day) for _ in range(7)]})
    # Kiểm tra riêng việc chọn bữa phụ; lớp kiểm tra kích hoạt được kiểm thử bằng DB thật ở file integration.
    monkeypatch.setattr(guardrails,'validate_plan_for_activation',lambda content,*args,**kw:(True,[],content))
    result=plan_generator.generate_program_content(program_days=30,profile_data={'gender':'FEMALE','allergens':allergens},target=1800)
    assert all(len(entry['meals'])==expected for entry in result['days'])
    if expected==4:
        assert all(entry['meals'][3]['optional'] is True for entry in result['days'])
