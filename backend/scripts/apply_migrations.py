"""Chạy CHỈ các file migration được chỉ định (idempotent: ADD COLUMN IF NOT EXISTS / ADD VALUE IF NOT EXISTS).

    python scripts/apply_migrations.py 50_goal_gain_weight.sql 51_goal_target_and_reject_reason.sql 52_skip_meal_and_duration_change.sql

DATABASE_URL lấy từ backend/.env (hoặc truyền --url). Script in ra host/db trước khi chạy.
`ALTER TYPE ... ADD VALUE` chạy ở chế độ AUTOCOMMIT nên dùng được với PostgreSQL < 12.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+")
    parser.add_argument("--url")
    args = parser.parse_args()
    url = args.url
    if not url:
        from app.config import settings
        url = settings.DATABASE_URL
    shown = make_url(url)
    print(f"Chạy lên: {shown.host}:{shown.port}/{shown.database}")
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    folder = ROOT.parent / "db" / "migrations"
    with engine.connect() as conn:
        for name in args.files:
            path = folder / name
            if not path.exists():
                print(f"Không thấy {path}")
                return 1
            conn.execute(text(path.read_text(encoding="utf-8")))
            print(f"OK {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
