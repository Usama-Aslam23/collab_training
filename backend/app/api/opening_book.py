"""HTTP access to the opening service (`get_opening_data`) for reuse outside game payloads."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.opening import OpeningInfo
from app.services.opening import get_opening_service

router = APIRouter(prefix="/api/opening", tags=["opening"])


@router.get("", response_model=OpeningInfo, response_model_by_alias=True)
async def get_opening_data(position: str, db: Session = Depends(get_db)) -> OpeningInfo:
    """
    `position`: FEN, or comma-separated UCI moves from the standard start (e.g. `e2e4,e7e5`).
    """
    svc = get_opening_service(db)
    info = await svc.get_opening_data(position)
    db.commit()
    return info
