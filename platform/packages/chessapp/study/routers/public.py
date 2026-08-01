import chess
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from chessapp.shared.database import get_db
from chessapp.games.line_steps import compute_opening_state_from_steps, flatten_steps
from chessapp.games.models import Course, Line, LineProgress, MoveProgress
from chessapp.games.schemas import (
    AnalyzePgnRequest,
    CourseDetail,
    CourseSummary,
    LineDetail,
    LineSummary,
    MatchedLineSummary,
    MoveWeakness,
    OpeningGapAnalysisResponse,
    OpeningGapItem,
    OpeningStateRequest,
    OpeningStateResponse,
    ProgressRecord,
    ProgressUpdate,
    ReviewItem,
    StatsResponse,
    TryMoveRequest,
    TryMoveResponse,
)
from chessapp.prep.services.daily_activity import record_study_activity
from chessapp.study.line_detail import line_to_detail
from chessapp.study.pgn_export import course_to_pgn, line_to_pgn
from chessapp.study.services.move_progress import due_weak_steps, record_step_result, weak_steps
from chessapp.study.services.opening_gaps import analyze_pgn_gaps
from chessapp.study.services.progress import due_reviews, record_progress

router = APIRouter(prefix="/api", tags=["study"])


def _line_summary(ln: Line) -> LineSummary:
    return LineSummary(
        id=ln.id,
        name=ln.name,
        move_count=len(ln.moves_list()),
        sort_order=ln.sort_order,
        chapter=ln.chapter or "",
        default_learn_depth=ln.default_learn_depth,
    )


@router.get("/courses", response_model=list[CourseSummary])
def list_courses(
    q: str | None = Query(None),
    tag: str | None = Query(None),
    db: Session = Depends(get_db),
) -> list[CourseSummary]:
    query = db.query(Course).filter(Course.published.is_(True))
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(
            func.lower(Course.title).like(like) | func.lower(Course.description).like(like)
        )
    courses = query.order_by(Course.title).all()
    out: list[CourseSummary] = []
    for c in courses:
        tags = c.tag_list()
        if tag and tag not in tags:
            continue
        lines = c.lines
        total_moves = sum(len(ln.moves_list()) for ln in lines)
        out.append(
            CourseSummary(
                id=c.id,
                title=c.title,
                description=c.description,
                side=c.side,
                tags=tags,
                difficulty=c.difficulty,
                line_count=len(lines),
                total_moves=total_moves,
            )
        )
    return out


@router.get("/courses/{course_id}", response_model=CourseDetail)
def get_course(course_id: str, db: Session = Depends(get_db)) -> CourseDetail:
    c = db.query(Course).options(joinedload(Course.lines)).filter(Course.id == course_id).first()
    if not c or (not c.published):
        raise HTTPException(status_code=404, detail="Course not found")
    return CourseDetail(
        id=c.id,
        title=c.title,
        description=c.description,
        side=c.side,
        tags=c.tag_list(),
        difficulty=c.difficulty,
        lines=[_line_summary(ln) for ln in sorted(c.lines, key=lambda x: x.sort_order)],
    )


@router.get("/courses/{course_id}/export.pgn")
def export_course_pgn(course_id: str, db: Session = Depends(get_db)) -> PlainTextResponse:
    c = db.query(Course).options(joinedload(Course.lines)).filter(Course.id == course_id).first()
    if not c or not c.published:
        raise HTTPException(status_code=404, detail="Course not found")
    pgn = course_to_pgn(c)
    return PlainTextResponse(pgn, media_type="application/x-chess-pgn")


@router.get("/lines/{line_id}/export.pgn")
def export_line_pgn(line_id: str, db: Session = Depends(get_db)) -> PlainTextResponse:
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == line_id).first()
    if not ln or not ln.course.published:
        raise HTTPException(status_code=404, detail="Line not found")
    return PlainTextResponse(line_to_pgn(ln, ln.course), media_type="application/x-chess-pgn")


@router.get("/lines/{line_id}", response_model=LineDetail)
def get_line(line_id: str, db: Session = Depends(get_db)) -> LineDetail:
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == line_id).first()
    if not ln or not ln.course.published:
        raise HTTPException(status_code=404, detail="Line not found")
    return line_to_detail(ln)


@router.post("/opening/state", response_model=OpeningStateResponse)
def opening_state(body: OpeningStateRequest, db: Session = Depends(get_db)) -> OpeningStateResponse:
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == body.line_id).first()
    if not ln or not ln.course.published:
        raise HTTPException(status_code=404, detail="Line not found")
    steps = ln.get_steps()
    played = list(body.played_san)
    if body.start_at_index is not None and body.start_at_index > 0:
        prefix = flatten_steps(steps)[: body.start_at_index]
        if not played:
            played = prefix
    max_plies = body.max_plies
    if max_plies is None and body.mode == "learn" and ln.default_learn_depth:
        max_plies = ln.default_learn_depth
    result = compute_opening_state_from_steps(
        steps, ln.course.side, played, ln.starting_fen, max_plies=max_plies
    )
    return OpeningStateResponse(**result)


@router.get("/moves/weak", response_model=list[MoveWeakness])
def list_weak_moves(
    client_id: str = Query(...),
    line_id: str | None = Query(None),
    db: Session = Depends(get_db),
) -> list[MoveWeakness]:
    if line_id:
        rows = due_weak_steps(db, client_id, line_id) or weak_steps(db, client_id, line_id)
    else:
        rows = (
            db.query(MoveProgress)
            .filter(MoveProgress.client_id == client_id, MoveProgress.times_failed > 0)
            .order_by(MoveProgress.mastery.asc())
            .limit(50)
            .all()
        )
    out: list[MoveWeakness] = []
    for r in rows:
        ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == r.line_id).first()
        if not ln or not ln.course.published:
            continue
        out.append(
            MoveWeakness(
                line_id=r.line_id,
                line_name=ln.name,
                course_id=ln.course_id,
                course_title=ln.course.title,
                step_index=r.step_index,
                mastery=r.mastery,
                times_failed=r.times_failed,
                next_review_at=r.next_review_at,
            )
        )
    return out


@router.post("/moves/try", response_model=TryMoveResponse)
def try_move(body: TryMoveRequest) -> TryMoveResponse:
    try:
        board = chess.Board(body.fen)
    except ValueError as e:
        return TryMoveResponse(legal=False, error=f"Invalid FEN: {e}")

    if body.move_san:
        try:
            m = board.parse_san(body.move_san)
        except ValueError as e:
            return TryMoveResponse(legal=False, error=str(e))
    elif body.move_uci:
        try:
            m = chess.Move.from_uci(body.move_uci)
        except ValueError as e:
            return TryMoveResponse(legal=False, error=str(e))
    else:
        return TryMoveResponse(legal=False, error="Provide move_san or move_uci")

    if m not in board.legal_moves:
        return TryMoveResponse(legal=False, error="Illegal move")

    san = board.san(m)
    board.push(m)
    return TryMoveResponse(legal=True, fen_after=board.fen(), san_played=san)


@router.get("/progress", response_model=list[ProgressRecord])
def list_progress(client_id: str = Query(...), db: Session = Depends(get_db)) -> list[ProgressRecord]:
    rows = (
        db.query(LineProgress)
        .filter(LineProgress.client_id == client_id)
        .order_by(LineProgress.last_studied_at.desc().nullslast())
        .all()
    )
    out: list[ProgressRecord] = []
    for r in rows:
        ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == r.line_id).first()
        if not ln:
            continue
        out.append(
            ProgressRecord(
                line_id=r.line_id,
                line_name=ln.name,
                course_id=ln.course_id,
                course_title=ln.course.title,
                mastery=r.mastery,
                times_completed=r.times_completed,
                times_failed=r.times_failed,
                current_streak=r.current_streak,
                next_review_at=r.next_review_at,
                last_studied_at=r.last_studied_at,
            )
        )
    return out


@router.post("/progress", response_model=ProgressRecord)
def update_progress(body: ProgressUpdate, db: Session = Depends(get_db)) -> ProgressRecord:
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == body.line_id).first()
    if not ln:
        raise HTTPException(status_code=404, detail="Line not found")
    if body.step_index is not None and body.step_correct is not None:
        record_step_result(
            db,
            body.client_id,
            body.line_id,
            body.step_index,
            correct=body.step_correct,
        )
    row = record_progress(
        db,
        body.client_id,
        body.line_id,
        completed=body.completed,
        failed=body.failed,
    )
    if body.step_correct:
        record_study_activity(db, body.client_id, plies=1)
    if body.completed:
        record_study_activity(db, body.client_id, line_completed=True)
    return ProgressRecord(
        line_id=row.line_id,
        line_name=ln.name,
        course_id=ln.course_id,
        course_title=ln.course.title,
        mastery=row.mastery,
        times_completed=row.times_completed,
        times_failed=row.times_failed,
        current_streak=row.current_streak,
        next_review_at=row.next_review_at,
        last_studied_at=row.last_studied_at,
    )


@router.get("/review/due", response_model=list[ReviewItem])
def review_due(client_id: str = Query(...), db: Session = Depends(get_db)) -> list[ReviewItem]:
    rows = due_reviews(db, client_id)
    items: list[ReviewItem] = []
    seen: set[str] = set()
    for r in rows:
        ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == r.line_id).first()
        if not ln or not ln.course.published:
            continue
        weak = due_weak_steps(db, client_id, r.line_id)
        weak_idx = weak[0].step_index if weak else None
        items.append(
            ReviewItem(
                line_id=r.line_id,
                line_name=ln.name,
                course_id=ln.course_id,
                course_title=ln.course.title,
                mastery=r.mastery,
                next_review_at=r.next_review_at,
                weak_step_index=weak_idx,
            )
        )
        seen.add(r.line_id)

    for mp in due_weak_steps(db, client_id):
        if mp.line_id in seen:
            continue
        ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == mp.line_id).first()
        if not ln or not ln.course.published:
            continue
        items.append(
            ReviewItem(
                line_id=mp.line_id,
                line_name=ln.name,
                course_id=ln.course_id,
                course_title=ln.course.title,
                mastery=mp.mastery,
                next_review_at=mp.next_review_at,
                weak_step_index=mp.step_index,
            )
        )
    return items


@router.get("/stats", response_model=StatsResponse)
def stats(client_id: str = Query(...), db: Session = Depends(get_db)) -> StatsResponse:
    rows = db.query(LineProgress).filter(LineProgress.client_id == client_id).all()
    course_ids = set()
    for r in rows:
        ln = db.get(Line, r.line_id)
        if ln:
            course_ids.add(ln.course_id)
    avg = sum(r.mastery for r in rows) / len(rows) if rows else 0.0
    due = len(due_reviews(db, client_id))
    weak_due = len(due_weak_steps(db, client_id))
    return StatsResponse(
        client_id=client_id,
        courses_started=len(course_ids),
        lines_studied=len(rows),
        total_completions=sum(r.times_completed for r in rows),
        average_mastery=round(avg, 1),
        due_for_review=due,
        weak_moves_due=weak_due,
    )


@router.post("/opening/analyze-pgn", response_model=OpeningGapAnalysisResponse)
def analyze_pgn(body: AnalyzePgnRequest, db: Session = Depends(get_db)) -> OpeningGapAnalysisResponse:
    try:
        result = analyze_pgn_gaps(
            db,
            body.pgn,
            body.user_side,
            course_id=body.course_id,
            max_plies=body.max_plies,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    matched = None
    if result.get("matched_line"):
        m = result["matched_line"]
        matched = MatchedLineSummary(**m)
    gaps = [OpeningGapItem(**g) for g in result["gaps"]]
    return OpeningGapAnalysisResponse(
        moves_played=result["moves_played"],
        final_fen=result.get("final_fen"),
        first_gap_ply=result.get("first_gap_ply"),
        gaps=gaps,
        matched_line=matched,
        in_book_throughout=result.get("in_book_throughout", False),
    )
