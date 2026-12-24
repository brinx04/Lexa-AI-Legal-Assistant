"""
Which findings do readers say are wrong?

    python scripts/feedback_report.py

Counts only. Shows no document text, file names or people.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func  # noqa: E402

import app.models  # noqa: E402, F401
from app.core.db import SessionLocal  # noqa: E402
from app.models.analysis import Finding  # noqa: E402
from app.models.feedback import FindingFeedback  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        shown = dict(db.query(Finding.category, func.count()).group_by(Finding.category).all())
        rows = (
            db.query(Finding.category, FindingFeedback.reason, func.count())
            .join(FindingFeedback, FindingFeedback.finding_id == Finding.id)
            .group_by(Finding.category, FindingFeedback.reason).order_by(func.count().desc()).all()
        )
    if not rows:
        print("Nobody has reported a finding yet.")
    for category, reason, n in rows:
        print(f"{n:4}  of {shown[category]:5} shown  {category:24} {reason}")


if __name__ == "__main__":
    main()
