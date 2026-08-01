from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from chessapp.shared.database import get_db
from chessapp.games.schemas import (
    DashboardStatsResponse,
    ProfileLoginRequest,
    ProfileRegisterRequest,
    ProfileResponse,
    StudySettingsUpdate,
)
from chessapp.prep.services.daily_activity import dashboard_stats, get_or_create_settings
from chessapp.study.services.profile import create_profile, get_profile_by_token, link_client_to_profile

router = APIRouter(prefix="/api/profile", tags=["study-profile"])


@router.post("/register", response_model=ProfileResponse)
def register(body: ProfileRegisterRequest, db: Session = Depends(get_db)) -> ProfileResponse:
    if not body.client_id.strip():
        raise HTTPException(status_code=400, detail="client_id required")
    profile = create_profile(db, body.display_name, body.client_id.strip())
    get_or_create_settings(db, profile.primary_client_id)
    return ProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        display_name=profile.display_name,
        token=profile.token,
        primary_client_id=profile.primary_client_id,
    )


@router.post("/login", response_model=ProfileResponse)
def login(body: ProfileLoginRequest, db: Session = Depends(get_db)) -> ProfileResponse:
    profile = get_profile_by_token(db, body.token.strip())
    if not profile:
        raise HTTPException(status_code=401, detail="Invalid token")
    primary = link_client_to_profile(db, profile, body.client_id.strip())
    return ProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        display_name=profile.display_name,
        token=profile.token,
        primary_client_id=primary,
    )


@router.get("/me", response_model=ProfileResponse)
def me(token: str, db: Session = Depends(get_db)) -> ProfileResponse:
    profile = get_profile_by_token(db, token)
    if not profile:
        raise HTTPException(status_code=401, detail="Invalid token")
    return ProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        display_name=profile.display_name,
        token=profile.token,
        primary_client_id=profile.primary_client_id,
    )


@router.get("/dashboard", response_model=DashboardStatsResponse)
def profile_dashboard(client_id: str, db: Session = Depends(get_db)) -> DashboardStatsResponse:
    data = dashboard_stats(db, client_id)
    return DashboardStatsResponse(**data)


@router.patch("/settings")
def update_settings(
    client_id: str, body: StudySettingsUpdate, db: Session = Depends(get_db)
) -> dict[str, int]:
    row = get_or_create_settings(db, client_id)
    row.daily_goal_plies = body.daily_goal_plies
    db.commit()
    return {"daily_goal_plies": row.daily_goal_plies}
