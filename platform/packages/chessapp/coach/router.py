from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from chessapp.shared.config import settings as _settings
from chessapp.shared.database import get_db


def openai_api_key() -> str | None:
    return _settings().openai_api_key

from chessapp.coach.store import (
    create_session,
    delete_session,
    get_session,
    list_sessions,
    messages_to_api,
    replace_messages,
)
from chessapp.coach.board_context import prepare_messages_for_coach
from chessapp.coach.service import coach_chat_turn

router = APIRouter(tags=["coach"])


class BoardContext(BaseModel):
    fen: str = Field(..., min_length=10, max_length=200)
    moves_san: list[str] = Field(default_factory=list)
    label: str | None = Field(None, max_length=120)


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=16_000)
    board_context: BoardContext | None = None


class ChatRequest(BaseModel):
    client_id: str = Field(..., min_length=1, max_length=128)
    messages: list[ChatMessage] = Field(..., min_length=1, max_length=40)
    session_id: str | None = Field(None, max_length=36)


class ChatResponseMessage(BaseModel):
    role: str
    content: str


class ChatToolCall(BaseModel):
    name: str
    status: str


class TranspositionPeer(BaseModel):
    id: str
    title: str


class OpeningTheoryHit(BaseModel):
    id: str | None = None
    title: str | None = None
    eco_codes: list[str] = []
    match_kind: str | None = None
    score: float | None = None
    line: str | list[str] | None = None
    source: str | None = None
    also_reachable_via: list[TranspositionPeer] = []
    parent_context: str | None = None


class GameBoardPosition(BaseModel):
    ply: int
    fen: str
    san: str | None = None
    tag: str | None = None
    best_uci: str | None = None
    played_uci: str | None = None


class CoachGameBoard(BaseModel):
    mode: Literal["game"] = "game"
    game_id: int
    title: str
    orientation: Literal["white", "black"] = "white"
    pgn: str | None = None
    opening_name: str | None = None
    result: str | None = None
    positions: list[GameBoardPosition] | None = None
    critical_plies: list[int] | None = None


class CoachLineBoard(BaseModel):
    mode: Literal["line"] = "line"
    line_id: str
    title: str
    starting_fen: str
    moves_san: list[str] = Field(default_factory=list)
    side: Literal["white", "black"] = "white"
    interactive: bool = True
    played_count: int | None = None


class ChatResponse(BaseModel):
    session_id: str
    message: ChatResponseMessage
    tool_calls: list[ChatToolCall] = []
    boards: list[CoachGameBoard | CoachLineBoard] = []
    opening_theory_hits: list[OpeningTheoryHit] = []


class ChatSessionSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int


class ChatSessionDetail(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    messages: list[dict[str, Any]]


class ChatSessionListResponse(BaseModel):
    sessions: list[ChatSessionSummary]


def _parse_board(raw: dict[str, Any]) -> CoachGameBoard | CoachLineBoard:
    mode = raw.get("mode")
    if mode == "line":
        return CoachLineBoard(
            line_id=str(raw["line_id"]),
            title=str(raw.get("title") or "Line"),
            starting_fen=str(raw.get("starting_fen") or ""),
            moves_san=list(raw.get("moves_san") or []),
            side=raw.get("side") if raw.get("side") in ("white", "black") else "white",
            interactive=bool(raw.get("interactive", True)),
            played_count=raw.get("played_count"),
        )
    positions = None
    if raw.get("positions"):
        positions = [
            GameBoardPosition(
                ply=int(p["ply"]),
                fen=str(p["fen"]),
                san=p.get("san"),
                tag=p.get("tag"),
                best_uci=p.get("best_uci"),
                played_uci=p.get("played_uci"),
            )
            for p in raw["positions"]
            if isinstance(p, dict) and "ply" in p and "fen" in p
        ]
    return CoachGameBoard(
        game_id=int(raw["game_id"]),
        title=str(raw.get("title") or f"Game {raw['game_id']}"),
        orientation=raw.get("orientation")
        if raw.get("orientation") in ("white", "black")
        else "white",
        pgn=raw.get("pgn"),
        opening_name=raw.get("opening_name"),
        result=raw.get("result"),
        positions=positions or None,
        critical_plies=list(raw["critical_plies"]) if raw.get("critical_plies") else None,
    )


def _boards_to_dict(boards: list[CoachGameBoard | CoachLineBoard]) -> list[dict[str, Any]]:
    return [b.model_dump() for b in boards]


@router.get("/sessions", response_model=ChatSessionListResponse)
def list_chat_sessions(
    client_id: str = Query(..., min_length=1, max_length=128),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ChatSessionListResponse:
    cid = client_id.strip()
    rows = list_sessions(db, cid, limit=limit)
    return ChatSessionListResponse(
        sessions=[
            ChatSessionSummary(
                id=s.id,
                title=s.title,
                created_at=s.created_at.isoformat(),
                updated_at=s.updated_at.isoformat(),
                message_count=len(s.messages) if s.messages else 0,
            )
            for s in rows
        ]
    )


@router.get("/sessions/{session_id}", response_model=ChatSessionDetail)
def get_chat_session(
    session_id: str,
    client_id: str = Query(..., min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> ChatSessionDetail:
    session = get_session(db, client_id.strip(), session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return ChatSessionDetail(
        id=session.id,
        title=session.title,
        created_at=session.created_at.isoformat(),
        updated_at=session.updated_at.isoformat(),
        messages=messages_to_api(session),
    )


@router.delete("/sessions/{session_id}", status_code=204)
def remove_chat_session(
    session_id: str,
    client_id: str = Query(..., min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> None:
    if not delete_session(db, client_id.strip(), session_id):
        raise HTTPException(status_code=404, detail="Chat session not found")
    db.commit()


@router.post("", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatResponse:
    if not openai_api_key():
        raise HTTPException(
            status_code=503,
            detail="Coach chat is not configured (set OPENAI_API_KEY on the trainer backend).",
        )

    cid = body.client_id.strip()
    session = None
    if body.session_id:
        session = get_session(db, cid, body.session_id.strip())
        if session is None:
            raise HTTPException(status_code=404, detail="Chat session not found")
    else:
        session = create_session(db, cid)

    api_messages = [m.model_dump() for m in body.messages]
    try:
        result = await coach_chat_turn(
            prepare_messages_for_coach(api_messages),
            client_id=cid,
            raw_messages=api_messages,
            session_id=session.id,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        msg = str(e)
        if "timeout" in msg.lower() or "timed out" in msg.lower():
            raise HTTPException(
                status_code=504,
                detail="Coach timed out. Try a simpler question or use Games for full analysis.",
            ) from e
        raise HTTPException(status_code=502, detail=f"Chat failed: {e}") from e

    msg = result.get("message") or {}
    tool_calls = [
        ChatToolCall(name=t.get("name", ""), status=t.get("status", "ok"))
        for t in (result.get("tool_calls") or [])
    ]
    opening_theory_hits = []
    for raw in result.get("opening_theory_hits") or []:
        if isinstance(raw, dict):
            try:
                opening_theory_hits.append(OpeningTheoryHit(**raw))
            except Exception:
                continue
    boards: list[CoachGameBoard | CoachLineBoard] = []
    for raw in result.get("boards") or []:
        if isinstance(raw, dict) and raw.get("mode") in ("game", "line"):
            try:
                boards.append(_parse_board(raw))
            except (KeyError, TypeError, ValueError):
                continue

    stored: list[dict[str, Any]] = list(api_messages)
    assistant_row: dict[str, Any] = {
        "role": msg.get("role", "assistant"),
        "content": msg.get("content", ""),
    }
    if boards:
        assistant_row["boards"] = _boards_to_dict(boards)
    if tool_calls:
        assistant_row["tool_calls"] = [t.model_dump() for t in tool_calls]
    stored.append(assistant_row)

    replace_messages(db, session, stored)
    db.commit()
    db.refresh(session)

    return ChatResponse(
        session_id=session.id,
        message=ChatResponseMessage(
            role=assistant_row["role"],
            content=assistant_row["content"],
        ),
        tool_calls=tool_calls,
        boards=boards,
        opening_theory_hits=opening_theory_hits,
    )
