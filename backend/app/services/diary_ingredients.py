"""Định lượng nguyên liệu nhật ký bằng dữ liệu tham chiếu tại backend."""
from app.services import portion, plan_meals

FIELDS = ('energy_kcal', 'protein_g', 'carb_g', 'fat_g', 'fiber_g')


def calculate(items):
    components = []
    for item in items:
        name = item['name'].strip()
        ref = portion.component_reference(name)
        if ref is None:
            raise ValueError(f'Chưa có dữ liệu tham chiếu cho nguyên liệu: {name}. Vui lòng chọn tên trong danh sách.')
        row, factor = ref
        per = {key: None if row.get(key) is None else round(float(row[key]) * factor, 3) for key in FIELDS}
        components.append({'name': name, 'grams': item['grams'], 'per_100g': per})
    totals = {}
    for key in FIELDS:
        values = [c['per_100g'][key] for c in components]
        totals[key] = round(sum((value or 0) * c['grams'] / 100 for c, value in zip(components, values)), 2) if all(v is not None for v in values) else None
    if totals['energy_kcal'] is None or totals['energy_kcal'] > 99999:
        raise ValueError('Tổng năng lượng của bữa ăn không hợp lệ.')
    return components, totals


def initial_components(name):
    return [{'name': name, 'grams': grams} for name, grams in plan_meals._components(name)]


def ingredient_names():
    import json
    data = json.loads(portion.MAP_PATH.read_text(encoding='utf-8'))
    return sorted({name for item in data['items'] for name in [item['fct_name'], *item.get('aliases', [])]})
