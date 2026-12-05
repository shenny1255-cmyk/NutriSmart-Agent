"""Randomized scheduling from safety-validated, goal-oriented AI candidates.

Preference proportions are allocation targets, not medical priorities. Never
manufacture kcal or substitute an unchecked favorite; report pool shortages.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import random
import re
import unicodedata


def norm(value):
    value = unicodedata.normalize('NFC', str(value).casefold())
    return ' '.join(re.findall(r'[^\W_]+', value, flags=re.UNICODE))


def meal_key(name):
    # Quantities alone must not turn a repeated dish into a new dish.
    return norm(re.sub(r'\[[^\]]*\]', '', str(name)))


def matches(name, prefs):
    pref_list = [str(p).strip() for p in (prefs or ()) if str(p).strip()]
    if not pref_list:
        return False
    from app.services import food_preferences

    codes = [p for p in pref_list if p in food_preferences.FOOD_PREFERENCE_BY_CODE]
    if codes and food_preferences.match_food_codes(name, codes):
        return True
    free_terms = [p for p in pref_list if p not in food_preferences.FOOD_PREFERENCE_BY_CODE]
    if free_terms:
        text = ' ' + norm(name) + ' '
        return any(len(p) >= 2 and (' ' + p + ' ') in text for p in map(norm, free_terms) if p)
    return False


def make_schedule(candidates, days, target, food_preferences=(), exercise_preferences=(), previous_meals=(), rng=None):
    if not 7 <= days <= 360 or not candidates:
        raise ValueError('Không đủ dữ liệu để tạo lộ trình.')
    rng = rng or random.SystemRandom()
    pools = [dict(), dict(), dict()]
    exercises = {}
    for day in candidates:
        for i, meal in enumerate(day['meals']):
            key = meal_key(meal['name'])
            if key:
                pools[i].setdefault(key, meal)
        ex = day['exercise']
        exercises.setdefault(norm(ex['name']), ex)
    if not all(pools) or not exercises:
        raise ValueError('Danh mục món ăn hoặc vận động trống.')
    food_preferences = list(food_preferences or [])
    exercise_preferences = list(exercise_preferences or [])
    # Tính một lần mỗi tên trong yêu cầu; không chuẩn hóa lại hàng trăm nghìn tổ hợp.
    food_match = {name: matches(name, food_preferences) for name in {m['name'] for day in candidates for m in day['meals']}}
    exercise_match = {ex['name']: matches(ex['name'], exercise_preferences) for ex in exercises.values()}
    food_flags = [True] * (round(days * 3 * .3) if food_preferences else 0)
    food_flags += [False] * (days * 3 - len(food_flags))
    ex_flags = [True] * (round(days * .7) if exercise_preferences else 0)
    ex_flags += [False] * (days - len(ex_flags))
    rng.shuffle(food_flags); rng.shuffle(ex_flags)
    used = Counter({meal_key(x): 1 for x in previous_meals})
    ex_used = Counter()
    output, repeat_count, food_hits, exercise_hits = [], 0, 0, 0
    minimum_candidate_kcal = min(sum(float(m['kcal']) for m in cand['meals']) for cand in candidates)
    for d in range(days):
        options = []
        # Random candidates, preferring unused meals before repeats. Keep original portion/kcal.
        for i, pool in enumerate(pools):
            items = list(pool.items()); rng.shuffle(items)
            flag = food_flags[d * 3 + i]
            items.sort(key=lambda kv: (used[kv[0]], bool(food_preferences) and food_match[kv[1]['name']] != flag))
            options.append(items[:10])
        combos = []
        for a in options[0]:
            for b in options[1]:
                for c in options[2]:
                    trio = (a,b,c)
                    if len({x[0] for x in trio}) != 3: continue
                    kcal = sum(float(x[1]['kcal']) for x in trio)
                    if not target * .8 <= kcal <= target * 1.2: continue
                    if kcal < minimum_candidate_kcal: continue
                    combos.append((trio, (sum(used[x[0]] for x in trio), sum(bool(food_preferences) and food_match[x[1]['name']] != food_flags[d*3+i] for i,x in enumerate(trio)), abs(kcal-target))))
        if not combos:
            # Use intact validated days when recombining cannot satisfy the calorie band.
            for cand in candidates:
                trio = tuple((meal_key(m['name']), m) for m in cand['meals'])
                combos.append((trio,(sum(used[x[0]] for x in trio),sum(bool(food_preferences) and food_match[x[1]['name']] != food_flags[d*3+i] for i,x in enumerate(trio)),0)))
        rng.shuffle(combos)
        trio = min(combos, key=lambda x:x[1])[0]
        meals = []
        for key, m in trio:
            repeat_count += int(used[key] > 0)
            used[key] += 1
            food_hits += int(food_match[m['name']])
            meals.append(deepcopy(m))
        exs = list(exercises.items()); rng.shuffle(exs)
        ex_key, ex = min(exs, key=lambda kv: (bool(exercise_preferences) and exercise_match[kv[1]['name']] != ex_flags[d], bool(output) and norm(output[-1]['exercise']['name']) == kv[0], ex_used[kv[0]]))
        ex_used[ex_key] += 1
        exercise_hits += int(exercise_match[ex['name']])
        output.append({'meals': meals, 'exercise': deepcopy(ex)})
    return {'schedule_version': 1, 'days': output, 'allocation': {
        'meal_preference_target': .3 if food_preferences else 0,
        'exercise_preference_target': .7 if exercise_preferences else 0,
        'meal_preference_actual': round(food_hits/(days*3),4),
        'exercise_preference_actual': round(exercise_hits/days,4),
        'meal_preference_slots': sum(food_flags), 'exercise_preference_slots': sum(ex_flags),
        'repeated_meals': repeat_count, 'unique_meal_pool': len(set().union(*(set(p) for p in pools))),
    }}
