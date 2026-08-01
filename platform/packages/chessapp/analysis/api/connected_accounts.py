from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.analysis.db.database import get_db
from chessapp.analysis.models.connected_account import ConnectedAccount
from chessapp.shared.models.user import User
from chessapp.analysis.schemas.connected_account import (
    ConnectedAccountCreate,
    ConnectedAccountListResponse,
    ConnectedAccountResponse,
    ExternalProfileResponse,
    SyncGamesRequest,
    SyncGamesResponse,
)
from chessapp.analysis.services.connected_account_sync import (
    lookup_external_profile,
    sync_connected_account,
)

router = APIRouter(tags=["connected-accounts"])


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.execute(select(User).where(User.id == user_id)).scalars().first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _normalize_provider(provider: str) -> str:
    p = provider.lower().strip()
    if p in ("chess.com", "chess_com"):
        return "chesscom"
    return p


@router.get("/api/external/profile", response_model=ExternalProfileResponse)
async def external_profile_lookup(
    provider: str = Query(...),
    username: str = Query(...),
) -> ExternalProfileResponse:
    try:
        profile = await lookup_external_profile(_normalize_provider(provider), username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"External API error: {e}")
    return ExternalProfileResponse(
        provider=profile.provider,
        username=profile.username,
        provider_user_id=profile.provider_user_id,
        title=profile.title,
        rating=profile.rating,
        profile_url=profile.profile_url,
    )


@router.get("/api/users/{user_id}/connected-accounts", response_model=ConnectedAccountListResponse)
def list_connected_accounts(user_id: int, db: Session = Depends(get_db)) -> ConnectedAccountListResponse:
    _get_user_or_404(db, user_id)
    rows = (
        db.execute(
            select(ConnectedAccount)
            .where(ConnectedAccount.user_id == user_id)
            .order_by(ConnectedAccount.created_at.desc())
        )
        .scalars()
        .all()
    )
    return ConnectedAccountListResponse(
        accounts=[ConnectedAccountResponse.model_validate(r) for r in rows]
    )


@router.post(
    "/api/users/{user_id}/connected-accounts",
    response_model=ConnectedAccountResponse,
    status_code=201,
)
async def link_connected_account(
    user_id: int,
    body: ConnectedAccountCreate,
    db: Session = Depends(get_db),
) -> ConnectedAccountResponse:
    _get_user_or_404(db, user_id)
    provider = _normalize_provider(body.provider)
    if provider not in ("lichess", "chesscom"):
        raise HTTPException(status_code=400, detail="provider must be lichess or chesscom")
    username = body.username.strip()
    if not username:
        raise HTTPException(status_code=400, detail="username required")

    try:
        profile = await lookup_external_profile(provider, username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"External API error: {e}")

    existing = db.execute(
        select(ConnectedAccount).where(
            ConnectedAccount.provider == provider,
            ConnectedAccount.provider_username == profile.username,
        )
    ).scalars().first()
    if existing and existing.user_id != user_id:
        raise HTTPException(
            status_code=409,
            detail=f"This {provider} account is already linked to another user",
        )

    if existing:
        account = existing
        account.is_active = True
        account.provider_user_id = profile.provider_user_id
    else:
        account = ConnectedAccount(
            user_id=user_id,
            provider=provider,
            provider_username=profile.username,
            provider_user_id=profile.provider_user_id,
            is_active=True,
        )
        db.add(account)

    db.commit()
    db.refresh(account)
    return ConnectedAccountResponse.model_validate(account)


@router.delete("/api/users/{user_id}/connected-accounts/{account_id}", status_code=204)
def unlink_connected_account(
    user_id: int,
    account_id: int,
    db: Session = Depends(get_db),
) -> None:
    _get_user_or_404(db, user_id)
    account = db.execute(
        select(ConnectedAccount).where(
            ConnectedAccount.id == account_id,
            ConnectedAccount.user_id == user_id,
        )
    ).scalars().first()
    if account is None:
        raise HTTPException(status_code=404, detail="Connected account not found")
    db.delete(account)
    db.commit()


@router.post(
    "/api/users/{user_id}/connected-accounts/{account_id}/sync",
    response_model=SyncGamesResponse,
)
async def sync_games(
    user_id: int,
    account_id: int,
    body: SyncGamesRequest,
    db: Session = Depends(get_db),
) -> SyncGamesResponse:
    _get_user_or_404(db, user_id)
    account = db.execute(
        select(ConnectedAccount).where(
            ConnectedAccount.id == account_id,
            ConnectedAccount.user_id == user_id,
            ConnectedAccount.is_active.is_(True),
        )
    ).scalars().first()
    if account is None:
        raise HTTPException(status_code=404, detail="Connected account not found")

    try:
        stats = await sync_connected_account(db, account, max_games=body.max_games)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Sync failed: {e}")

    db.commit()
    return SyncGamesResponse(account_id=account.id, **stats)
