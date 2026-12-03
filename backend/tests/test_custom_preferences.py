import pytest
from pydantic import ValidationError
from app.schemas import ProfileIn, UserProfileUpdateIn, DocumentCreateIn


def test_preferences_update():
    p = UserProfileUpdateIn(
        food_preferences=['CHICKEN', 'FISH'],
        food_dislikes=['PORK'],
        custom_exercise_preferences=['Đi bộ đường dài'],
    )
    assert p.food_preferences == ['CHICKEN', 'FISH']
    assert p.food_dislikes == ['PORK']
    assert p.custom_exercise_preferences == ['Đi bộ đường dài']
    assert UserProfileUpdateIn().food_preferences is None
    assert UserProfileUpdateIn().food_dislikes is None
    assert UserProfileUpdateIn(food_preferences=[]).food_preferences == []
    with pytest.raises(ValidationError):
        UserProfileUpdateIn(food_preferences=['😀'])
    with pytest.raises(ValidationError):
        UserProfileUpdateIn(food_preferences=['Phở bò tự do'])
    with pytest.raises(ValidationError):
        UserProfileUpdateIn(food_preferences=['CHICKEN', 'CHICKEN'])
    with pytest.raises(ValidationError):
        UserProfileUpdateIn(food_preferences=['BEEF'], food_dislikes=['BEEF'])


def test_article_source_field():
    p = DocumentCreateIn(title='Bài viết', source_name='WHO', content='a'*100, source_url='https://www.who.int/')
    assert p.source_url == 'https://www.who.int/'
