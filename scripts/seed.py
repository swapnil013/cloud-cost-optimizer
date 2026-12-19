"""Reset DB, seed demo users, load sample estate for org_northwind only."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings
from app.db import Base, SessionLocal, engine, init_db
from app.services.workspace import load_sample_estate

DEMO_ORG = "org_northwind"


def main() -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.drop_all(bind=engine)
    init_db()
    db = SessionLocal()
    try:
        result = load_sample_estate(db, DEMO_ORG)
        print(result["message"])
        print(f"Jobs: {result['jobs']}")
        print(f"Alerts: {result['alerts']}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
