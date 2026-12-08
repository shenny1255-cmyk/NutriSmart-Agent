"""Dịch tên món người dùng tự nhập để hiển thị ở ngôn ngữ khác."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from app.deps import get_current_user
from app.models import User
from app.services import food_name_translation

router = APIRouter(prefix="/food-names", tags=["food-names"])

TenMon = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class FoodNameTranslateIn(BaseModel):
    language: Literal["en", "zh"]
    names: list[TenMon] = Field(min_length=1, max_length=20)


class FoodNameTranslateOut(BaseModel):
    available: bool
    translations: dict[str, str]


# Hàm `def`: chờ Gemini trong threadpool, không chặn request khác
@router.post("/translate", response_model=FoodNameTranslateOut)
def translate(payload: FoodNameTranslateIn, user: User = Depends(get_current_user)):
    return food_name_translation.translate_names(user, payload.names, payload.language)
