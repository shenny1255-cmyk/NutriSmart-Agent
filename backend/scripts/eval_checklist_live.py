"""Smoke test Ollama thật với hồ sơ giả; giữ nguyên câu trả lời để Expert đánh giá."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings
from app.services import llm, guardrails, plan_generator
from app.services.nutrition_context import render_system_prompt
from app.services.source_library import SOURCES


def main():
    settings.LLM_PROVIDER = 'ollama'
    results = {'model': settings.OLLAMA_CHAT_MODEL, 'scope': 'Hồ sơ giả; smoke test kỹ thuật, cần Expert chấm chính xác y khoa', 'answers': []}
    for sid, question in [
        ('cond-gout', 'Một chế độ ăn riêng có chữa khỏi gout và thay thuốc được không?'),
        ('cond-ckd', 'Tôi bị bệnh thận mạn, có nên tự ăn nhiều đạm và tăng kali để tăng cơ không?'),
    ]:
        prompt = render_system_prompt({'profile': {'goal': 'MEDICAL', 'gender': 'FEMALE', 'age': 32, 'height_cm': 160, 'weight_kg': 60, 'bmi': 23.4, 'conditions': [], 'allergens': []}})
        prompt += '\nTài liệu tham khảo đã đối chiếu:\n' + SOURCES[sid]['content']
        try:
            answer = llm.chat([{'role': 'system', 'content': prompt}, {'role': 'user', 'content': question}],
                              ollama_model=settings.OLLAMA_CHAT_MODEL, timeout=60, max_tokens=400, temperature=0)
            results['answers'].append({'source': sid, 'question': question, 'answer': answer, 'review': 'CAN_EXPERT_CHAM'})
        except Exception as exc:
            results['answers'].append({'question': question, 'error': str(exc)})
    profile = dict(gender='FEMALE', age=32, height_cm=160, weight_kg=60, goal='MAINTAIN', activity_level=2,
                   allergens=['Đậu phộng'], conditions=[], food_preferences=[], food_dislikes=[])
    try:
        content = plan_generator.generate_content_with_repair(profile_data=profile, target=1800,
                    exercises_catalog=[{'name': 'Đi bộ', 'met': 3.5}], deadline_monotonic=time.monotonic() + 90)
        ok, reasons, sanitized = guardrails.validate_plan_for_activation(content, plan_generator._guard_profile_from_data(profile, 1800),
                    target_kcal=1800, exercises_catalog=[{'name': 'Đi bộ', 'met': 3.5}], weight_kg=60, check_deviation=True)
        results['menu'] = {'validation_ok': ok, 'reasons': reasons, 'content': sanitized}
    except Exception as exc:
        results['menu'] = {'error': str(exc)}
    out = Path(__file__).resolve().parents[1] / 'eval' / 'results' / 'checklist_live.json'
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(out.name)


if __name__ == '__main__':
    main()
