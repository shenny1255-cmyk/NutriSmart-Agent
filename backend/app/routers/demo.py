from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import get_db
from app.services.demo_scenarios import (
    DEMO_ACCOUNTS,
    DEMO_EMAIL,
    DEMO_NAME,
    DEMO_PASSWORD,
    seed_all_demo_scenarios,
)

router = APIRouter(prefix="/demo", tags=["demo"])

__all__ = [
    "router",
    "DEMO_EMAIL",
    "DEMO_PASSWORD",
    "DEMO_NAME",
    "DEMO_ACCOUNTS",
    "seed_demo",
]


@router.post("/seed")
def seed_demo(db: Session = Depends(get_db)):
    """Tạo (hoặc reset) bộ 6 tài khoản demo đa tình huống (dùng chung mật khẩu demo1234)."""
    return seed_all_demo_scenarios(db)
