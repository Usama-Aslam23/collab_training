"""Persist coach chat sessions per study client_id."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from chessapp.games.models import CoachChatMessage, CoachChatSession

MAX_TITLE_LEN = 120


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def title_from_first_message(text: str) -> str:
    line = " ".join(text.strip().split())
    if len(line) <= MAX_TITLE_LEN:
        return line or "New chat"
    return line[: MAX_TITLE_LEN - 1] + "…"


def list_sessions(db: Session, client_id: str, *, limit: int = 50) -> list[CoachChatSession]:
    stmt = (
        select(CoachChatSession)
        .where(CoachChatSession.client_id == client_id)
        .options(selectinload(CoachChatSession.messages))
        .order_by(CoachChatSession.updated_at.desc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().unique().all())


def get_session(db: Session, client_id: str, session_id: str) -> CoachChatSession | None:
    stmt = (
        select(CoachChatSession)
        .where(
            CoachChatSession.id == session_id,
            CoachChatSession.client_id == client_id,
        )
        .options(selectinload(CoachChatSession.messages))
    )
    return db.execute(stmt).scalars().first()


def create_session(db: Session, client_id: str, title: str | None = None) -> CoachChatSession:
    session = CoachChatSession(
        id=str(uuid.uuid4()),
        client_id=client_id,
        title=title or "New chat",
    )
    db.add(session)
    db.flush()
    return session


def delete_session(db: Session, client_id: str, session_id: str) -> bool:
    session = get_session(db, client_id, session_id)
    if session is None:
        return False
    db.delete(session)
    return True


def replace_messages(
    db: Session,
    session: CoachChatSession,
    messages: list[dict[str, Any]],
) -> None:
    db.execute(delete(CoachChatMessage).where(CoachChatMessage.session_id == session.id))
    for i, m in enumerate(messages):
        boards = m.get("boards")
        board_context = m.get("board_context")
        tool_calls = m.get("tool_calls")
        db.add(
            CoachChatMessage(
                session_id=session.id,
                role=m["role"],
                content=m["content"],
                boards_json=json.dumps(boards) if boards else None,
                board_context_json=json.dumps(board_context) if board_context else None,
                tool_calls_json=json.dumps(tool_calls) if tool_calls else None,
                sort_order=i,
            )
        )
    session.updated_at = _utcnow()
    first_user = next((m for m in messages if m.get("role") == "user"), None)
    if first_user and (session.title == "New chat" or not session.title.strip()):
        session.title = title_from_first_message(str(first_user.get("content") or ""))


def messages_to_api(session: CoachChatSession) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in session.messages:
        row: dict[str, Any] = {"role": m.role, "content": m.content}
        if m.boards_json:
            try:
                boards = json.loads(m.boards_json)
                if boards:
                    row["boards"] = boards
            except json.JSONDecodeError:
                pass
        if m.board_context_json:
            try:
                board_context = json.loads(m.board_context_json)
                if board_context:
                    row["board_context"] = board_context
            except json.JSONDecodeError:
                pass
        if m.tool_calls_json and m.role == "assistant":
            try:
                tool_calls = json.loads(m.tool_calls_json)
                if tool_calls:
                    row["tool_calls"] = tool_calls
            except json.JSONDecodeError:
                pass
        out.append(row)
    return out
