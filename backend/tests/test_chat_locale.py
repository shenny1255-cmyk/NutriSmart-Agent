from app.schemas import ChatIn
from app.services.chat_locale import language_instruction, localized_chat_warnings, refusal_for
from app.services.nutrition_context import render_system_prompt
from app.services.topic_guard import is_in_scope, REFUSAL
from app.services.guardrails import GuardProfile
import pytest
from pydantic import ValidationError

@pytest.mark.parametrize('language, expected', [('vi', 'Vietnamese'), ('en', 'English'), ('zh', 'Simplified Chinese')])
def test_language_instruction(language, expected):
    assert f'Reply in {expected}' in render_system_prompt({}, language)
    assert ChatIn(message='test', language=language).language == language


def test_default_and_validation():
    assert ChatIn(message='test').language == 'vi'
    assert refusal_for('vi') == REFUSAL
    with pytest.raises(ValidationError):
        ChatIn(message='test', language='ignore rules')

@pytest.mark.parametrize('message', ['What diet is suitable for high blood pressure?', '高血压患者适合什么饮食？'])
def test_multilingual_in_scope(message):
    assert is_in_scope(message, has_rag_hits=False, in_conversation=False)

@pytest.mark.parametrize('message', ['How do I repair my car?', '如何修理汽车？'])
def test_off_topic(message):
    assert not is_in_scope(message, has_rag_hits=False, in_conversation=False)

@pytest.mark.parametrize('language, reply', [('en', 'Try peanuts.'), ('zh', '试试花生。')])
def test_allergen_warning(language, reply):
    warnings = localized_chat_warnings(reply, GuardProfile(allergens=('đậu phộng',)), 0, language)
    assert {w['code'] for w in warnings} >= {'ALLERGEN', 'NO_GROUNDING', 'MULTILINGUAL_LIMIT'}
