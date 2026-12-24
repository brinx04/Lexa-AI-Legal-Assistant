# backend/app/api/compare.py
"""Cross-document reading: how several of your documents interact."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.serializers import iso
from app.core.db import get_db
from app.core.limiter import limiter
from app.core.limits import accepts_material, charge
from app.core.security import current_user
from app.models.analysis import CrossAnalysis
from app.models.document import DocStatus, Document

router = APIRouter(prefix="/api/v1/compare", tags=["Cross-document"])


class CompareIn(BaseModel):
    document_ids: list[UUID] = Field(..., min_length=2, max_length=5)


def _view(c: CrossAnalysis) -> dict:
    return {
        "id": str(c.id), "status": c.status, "document_ids": c.document_ids, "result": c.result,
        "error": c.error, "created_at": iso(c.created_at), "finished_at": iso(c.finished_at),
    }


@router.post("", dependencies=[Depends(accepts_material)])
@limiter.limit("4/minute")
def start(request: Request, payload: CompareIn, user: str = Depends(current_user), db: Session = Depends(get_db)):
    from app.workers.tasks import run_cross_analysis

    ids = list(dict.fromkeys(payload.document_ids))
    owned = db.query(Document).filter(
        Document.id.in_(ids), Document.user_email == user, Document.status == DocStatus.COMPLETED
    ).count()
    if owned != len(ids) or len(ids) < 2:
        raise HTTPException(status_code=422, detail="Choose at least two of your documents that have finished analysing.")
    charge(db, user, "documents")
    cross = CrossAnalysis(user_email=user, document_ids=[str(i) for i in ids], status="RUNNING")
    db.add(cross)
    db.commit()
    try:
        run_cross_analysis.delay(str(cross.id))
    except Exception:
        cross.status, cross.error = "FAILED", "The processing queue is unavailable. Try again shortly."
        db.commit()
    return _view(cross)


@router.get("")
@limiter.limit("30/minute")
def list_(request: Request, user: str = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(CrossAnalysis).filter(CrossAnalysis.user_email == user).order_by(CrossAnalysis.created_at.desc()).limit(30).all()
    return [_view(c) for c in rows]


@router.get("/{cross_id}")
@limiter.limit("60/minute")
def get(request: Request, cross_id: UUID, user: str = Depends(current_user), db: Session = Depends(get_db)):
    c = db.query(CrossAnalysis).filter(CrossAnalysis.id == cross_id, CrossAnalysis.user_email == user).first()
    if not c:
        raise HTTPException(status_code=404, detail="Not found.")
    return _view(c)
