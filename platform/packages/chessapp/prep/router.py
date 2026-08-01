import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from chessapp.shared.database import get_db
from chessapp.prep.line_steps import normalize_step, steps_from_moves
from chessapp.games.models import PrepLine, PrepLineProgress
from chessapp.prep.prep_detail import prep_line_to_detail, prep_line_to_summary
from chessapp.prep.prep_tree import (
    compute_opening_state_for_target,
    compute_opening_state_from_tree,
    linear_steps_to_tree,
    list_training_units_dfs,
    training_unit_label,
    main_line_san,
    normalize_root,
    validate_tree_on_board,
)
from chessapp.games.schemas import (
    OpeningStateResponse,
    PrepLineCreate,
    PrepLineDetail,
    PrepLineSummary,
    PrepLineUpdate,
    PrepOpeningStateRequest,
    PrepPgnImportRequest,
    PrepPgnImportResponse,
    PrepProgressRecord,
    PrepProgressUpdate,
    PrepVariationSummary,
)
from chessapp.prep.services.daily_activity import record_study_activity
from chessapp.prep.services.prep_pgn import apply_tree_to_line, pgn_to_tree, prep_line_to_pgn
from chessapp.prep.services.prep_progress import record_prep_line_result, record_prep_step_result

router = APIRouter(prefix="/api/prep", tags=["prep"])


def _require_client(client_id: str) -> str:
    cid = client_id.strip()
    if not cid:
        raise HTTPException(status_code=400, detail="client_id is required")
    return cid


def _get_owned_line(db: Session, line_id: str, client_id: str) -> PrepLine:
    ln = db.get(PrepLine, line_id)
    if not ln or ln.client_id != client_id:
        raise HTTPException(status_code=404, detail="Prep line not found")
    return ln


def _line_progress(db: Session, client_id: str, prep_line_id: str) -> PrepLineProgress | None:
    return (
        db.query(PrepLineProgress)
        .filter(
            PrepLineProgress.client_id == client_id,
            PrepLineProgress.prep_line_id == prep_line_id,
        )
        .first()
    )


def _tree_from_body(body: PrepLineCreate | PrepLineUpdate) -> dict | None:
    if body.tree is not None:
        return normalize_root(body.tree.model_dump())
    if body.steps:
        return linear_steps_to_tree([normalize_step(s.model_dump()) for s in body.steps])
    if body.moves_san:
        return linear_steps_to_tree(steps_from_moves(body.moves_san))
    return None


@router.get("/lines", response_model=list[PrepLineSummary])
def list_prep_lines(
    client_id: str = Query(...),
    q: str | None = Query(None),
    db: Session = Depends(get_db),
) -> list[PrepLineSummary]:
    cid = _require_client(client_id)
    query = db.query(PrepLine).filter(PrepLine.client_id == cid)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(PrepLine.name.ilike(like))
    lines = query.order_by(PrepLine.updated_at.desc()).all()
    out: list[PrepLineSummary] = []
    for ln in lines:
        prog = _line_progress(db, cid, ln.id)
        out.append(prep_line_to_summary(ln, prog))
    return out


@router.post("/lines", response_model=PrepLineDetail)
def create_prep_line(body: PrepLineCreate, db: Session = Depends(get_db)) -> PrepLineDetail:
    cid = _require_client(body.client_id)
    tree = _tree_from_body(body)
    if tree and (tree.get("children") or []):
        ok, err = validate_tree_on_board(tree, body.starting_fen)
        if not ok:
            raise HTTPException(status_code=400, detail=err)
    line_id = f"prep-{uuid.uuid4().hex[:12]}"
    ln = PrepLine(
        id=line_id,
        client_id=cid,
        name=body.name.strip() or "Untitled line",
        side=body.side,
        starting_fen=body.starting_fen,
        notes=body.notes,
        tags=json.dumps(body.tags),
    )
    if tree is not None:
        ln.set_tree(tree)
    db.add(ln)
    db.commit()
    db.refresh(ln)
    return prep_line_to_detail(ln)


@router.get("/lines/{line_id}", response_model=PrepLineDetail)
def get_prep_line(
    line_id: str,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> PrepLineDetail:
    cid = _require_client(client_id)
    ln = _get_owned_line(db, line_id, cid)
    prog = _line_progress(db, cid, line_id)
    return prep_line_to_detail(ln, prog)


@router.patch("/lines/{line_id}", response_model=PrepLineDetail)
def update_prep_line(
    line_id: str,
    body: PrepLineUpdate,
    db: Session = Depends(get_db),
) -> PrepLineDetail:
    cid = _require_client(body.client_id)
    ln = _get_owned_line(db, line_id, cid)
    if body.name is not None:
        ln.name = body.name.strip() or ln.name
    if body.side is not None:
        s = body.side.lower().strip()
        if s not in ("white", "black"):
            raise HTTPException(status_code=400, detail="side must be white or black")
        ln.side = s
    if body.starting_fen is not None:
        ln.starting_fen = body.starting_fen
    if body.notes is not None:
        ln.notes = body.notes
    if body.tags is not None:
        ln.tags = json.dumps(body.tags)
    tree = _tree_from_body(body)
    if body.tree is not None or body.steps is not None or body.moves_san is not None:
        if tree is None:
            tree = normalize_root({})
        ok, err = validate_tree_on_board(tree, ln.starting_fen)
        if not ok:
            raise HTTPException(status_code=400, detail=err)
        ln.set_tree(tree)
    db.commit()
    db.refresh(ln)
    prog = _line_progress(db, cid, line_id)
    return prep_line_to_detail(ln, prog)


@router.delete("/lines/{line_id}")
def delete_prep_line(
    line_id: str,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    cid = _require_client(client_id)
    ln = _get_owned_line(db, line_id, cid)
    db.delete(ln)
    db.commit()
    return {"status": "deleted"}


@router.post("/pgn/import", response_model=PrepPgnImportResponse)
def import_prep_pgn(body: PrepPgnImportRequest, db: Session = Depends(get_db)) -> PrepPgnImportResponse:
    cid = _require_client(body.client_id)
    tree, err = pgn_to_tree(body.pgn)
    if err:
        raise HTTPException(status_code=400, detail=err)
    ok, val_err = validate_tree_on_board(tree)
    if not ok:
        raise HTTPException(status_code=400, detail=val_err)
    line_id = f"prep-{uuid.uuid4().hex[:12]}"
    ln = PrepLine(
        id=line_id,
        client_id=cid,
        name=body.name.strip() or "Imported prep line",
        side=body.side.lower() if body.side else "white",
        notes=body.notes,
        tags=json.dumps(body.tags),
    )
    apply_tree_to_line(ln, tree)
    db.add(ln)
    db.commit()
    db.refresh(ln)
    return PrepPgnImportResponse(line=prep_line_to_detail(ln))


@router.get("/lines/{line_id}/variations", response_model=list[PrepVariationSummary])
def list_prep_variations(
    line_id: str,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> list[PrepVariationSummary]:
    cid = _require_client(client_id)
    ln = _get_owned_line(db, line_id, cid)
    root = ln.get_tree()
    units = list_training_units_dfs(root)
    if not units:
        return []
    out: list[PrepVariationSummary] = []
    for i, (start_path, target_path) in enumerate(units):
        out.append(
            PrepVariationSummary(
                path=target_path,
                label=training_unit_label(start_path, target_path),
                start_path=start_path,
                is_main=i == 0,
            )
        )
    return out


@router.get("/lines/{line_id}/export.pgn")
def export_prep_pgn(
    line_id: str,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    cid = _require_client(client_id)
    ln = _get_owned_line(db, line_id, cid)
    return PlainTextResponse(prep_line_to_pgn(ln), media_type="application/x-chess-pgn")


@router.post("/lines/{line_id}/state", response_model=OpeningStateResponse)
def prep_opening_state(
    line_id: str,
    body: PrepOpeningStateRequest,
    db: Session = Depends(get_db),
) -> OpeningStateResponse:
    cid = _require_client(body.client_id)
    ln = _get_owned_line(db, line_id, cid)
    root = ln.get_tree()
    if not root.get("children"):
        return OpeningStateResponse(valid=False, error="Line has no moves yet.")
    played = list(body.played_san)
    target = list(body.target_path) if body.target_path else None

    if target:
        if body.start_at_index is not None and body.start_at_index > 0 and not played:
            played = target[: body.start_at_index]
        result = compute_opening_state_for_target(root, ln.side, played, target, ln.starting_fen)
        return OpeningStateResponse(**result)

    if body.start_at_index is not None and body.start_at_index > 0:
        prefix = main_line_san(root)[: body.start_at_index]
        if not played:
            played = prefix
    if body.max_plies is not None and body.max_plies > 0:
        played = played[: body.max_plies]
    pick = (body.opponent_pick or "first").lower()
    if pick not in ("first", "random"):
        pick = "first"
    result = compute_opening_state_from_tree(
        root, ln.side, played, ln.starting_fen, opponent_pick=pick
    )
    return OpeningStateResponse(**result)


@router.post("/progress", response_model=PrepProgressRecord)
def update_prep_progress(
    body: PrepProgressUpdate, db: Session = Depends(get_db)
) -> PrepProgressRecord:
    cid = _require_client(body.client_id)
    ln = _get_owned_line(db, body.prep_line_id, cid)
    if body.step_index is not None and body.step_correct is not None:
        record_prep_step_result(
            db,
            cid,
            body.prep_line_id,
            body.step_index,
            correct=body.step_correct,
        )
    row = record_prep_line_result(
        db,
        cid,
        body.prep_line_id,
        completed=body.completed,
        failed=body.failed,
    )
    if body.step_correct:
        record_study_activity(db, cid, plies=1)
    if body.completed:
        record_study_activity(db, cid, line_completed=True)
    return PrepProgressRecord(
        prep_line_id=row.prep_line_id,
        mastery=row.mastery,
        times_completed=row.times_completed,
        times_failed=row.times_failed,
        current_streak=row.current_streak,
        next_review_at=row.next_review_at,
        last_studied_at=row.last_studied_at,
    )
