from copy import deepcopy
import random
import pytest
from app.services import plan_generator as generator, weighted_schedule
from app.config import settings


def candidates(count=28):
    return [{'meals':[{'name':f'{"Yến mạch" if day < 7 else "Cơm"} {day} bữa {slot}', 'kcal':600} for slot in range(3)], 'exercise':{'name':'Đi bộ' if day % 2 else 'Đạp xe', 'duration_min':30,'calories_kcal':100}} for day in range(count)]


def test_preference_matching_is_per_candidate_not_per_combination(monkeypatch):
    original=weighted_schedule.matches
    calls=[]
    def counted(name,prefs):
        calls.append(name)
        return original(name,prefs)
    monkeypatch.setattr(weighted_schedule,'matches',counted)
    result=weighted_schedule.make_schedule(candidates(),90,1800,['Yến mạch'],['Đi bộ'],rng=random.Random(10))
    assert len(result['days']) == 90
    assert len(calls) <= 86
    assert all(sum(m['kcal'] for m in day['meals']) == 1800 for day in result['days'])


def orchestrate(monkeypatch, fallback=False):
    calls=[]
    def batch(**kwargs):
        calls.append(kwargs)
        return {'days':candidates(7),'meta':{'fallback_used':fallback}}
    monkeypatch.setattr(generator,'generate_content_with_repair',batch)
    monkeypatch.setattr(generator.time,'monotonic',lambda:100.)
    monkeypatch.setattr(weighted_schedule,'make_schedule',lambda days,count,*a,**kw: {'days':deepcopy(days[:1])*count,'schedule_version':1})
    monkeypatch.setattr(generator.guardrails,'validate_plan_for_activation',lambda content,*a,**kw:(True,[],content))
    monkeypatch.setattr(settings,'PLAN_PROGRAM_MAX_BATCHES',2)
    result=generator.generate_program_content(program_days=90,profile_data={},target=1800,deadline_monotonic=340.)
    return calls,result


def test_long_program_limits_batches_and_splits_existing_time_budget(monkeypatch):
    calls,result=orchestrate(monkeypatch)
    assert len(calls) == 2
    assert calls[0]['deadline_monotonic'] == 220.
    assert calls[1]['deadline_monotonic'] <= 340.
    assert len(result['days']) == 90


def test_offline_ai_does_not_retry_whole_fallback_batches(monkeypatch):
    calls,result=orchestrate(monkeypatch,fallback=True)
    assert len(calls) == 1
    assert result['meta']['fallback_used'] is True


def test_shorter_generation_still_rejects_unsafe_candidates(monkeypatch):
    unsafe=candidates(7)
    for day in unsafe:
        day['meals'][0]['name']='Đậu phộng rang [100g đậu phộng]'
    monkeypatch.setattr(generator,'generate_content_with_repair',lambda **kwargs:{'days':unsafe,'meta':{}})
    with pytest.raises(ValueError):
        generator.generate_program_content(program_days=90,profile_data={'gender':'FEMALE','allergens':['Đậu phộng']},target=1800)
