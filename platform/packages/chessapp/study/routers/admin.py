import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from chessapp.shared.database import get_db
from chessapp.games.line_steps import normalize_step, steps_from_moves, validate_steps_on_board
from chessapp.games.models import Course, Line
from chessapp.games.opening_logic import pgn_to_moves
from chessapp.games.schemas import (
    AdminCourseCreate,
    AdminCourseUpdate,
    AdminLineCreate,
    AdminLineUpdate,
    CourseDetail,
    CourseSummary,
    LineDetail,
    LineStep,
    LineSummary,
    PgnImportRequest,
    PgnImportResponse,
    ValidateMovesRequest,
    ValidateMovesResponse,
)
from chessapp.study.auth import require_admin
from chessapp.study.line_detail import line_to_detail
from chessapp.study.seed import seed_from_json_if_empty, slugify

router = APIRouter(prefix="/api/admin", tags=["study-admin"], dependencies=[Depends(require_admin)])


@router.get("/courses", response_model=list[CourseSummary])
def admin_list_courses(db: Session = Depends(get_db)) -> list[CourseSummary]:
    courses = db.query(Course).order_by(Course.title).all()
    return [
        CourseSummary(
            id=c.id,
            title=c.title,
            description=c.description,
            side=c.side,
            tags=c.tag_list(),
            difficulty=c.difficulty,
            line_count=len(c.lines),
            total_moves=sum(len(ln.moves_list()) for ln in c.lines),
        )
        for c in courses
    ]


@router.post("/courses", response_model=CourseDetail)
def admin_create_course(body: AdminCourseCreate, db: Session = Depends(get_db)) -> CourseDetail:
    cid = body.id or slugify(body.title)
    if db.get(Course, cid):
        raise HTTPException(status_code=409, detail="Course id already exists")
    c = Course(
        id=cid,
        title=body.title,
        description=body.description,
        side=body.side,
        tags=json.dumps(body.tags),
        difficulty=body.difficulty,
        published=body.published,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return CourseDetail(
        id=c.id,
        title=c.title,
        description=c.description,
        side=c.side,
        tags=c.tag_list(),
        difficulty=c.difficulty,
        lines=[],
    )


@router.get("/courses/{course_id}", response_model=CourseDetail)
def admin_get_course(course_id: str, db: Session = Depends(get_db)) -> CourseDetail:
    c = db.query(Course).options(joinedload(Course.lines)).filter(Course.id == course_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Course not found")
    return CourseDetail(
        id=c.id,
        title=c.title,
        description=c.description,
        side=c.side,
        tags=c.tag_list(),
        difficulty=c.difficulty,
        lines=[
            LineSummary(
                id=ln.id,
                name=ln.name,
                move_count=len(ln.moves_list()),
                sort_order=ln.sort_order,
                chapter=ln.chapter or "",
                default_learn_depth=ln.default_learn_depth,
            )
            for ln in sorted(c.lines, key=lambda x: x.sort_order)
        ],
    )


@router.patch("/courses/{course_id}", response_model=CourseDetail)
def admin_update_course(
    course_id: str, body: AdminCourseUpdate, db: Session = Depends(get_db)
) -> CourseDetail:
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(status_code=404, detail="Course not found")
    if body.title is not None:
        c.title = body.title
    if body.description is not None:
        c.description = body.description
    if body.side is not None:
        c.side = body.side
    if body.tags is not None:
        c.tags = json.dumps(body.tags)
    if body.difficulty is not None:
        c.difficulty = body.difficulty
    if body.published is not None:
        c.published = body.published
    db.commit()
    return admin_get_course(course_id, db)


@router.delete("/courses/{course_id}")
def admin_delete_course(course_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(status_code=404, detail="Course not found")
    db.delete(c)
    db.commit()
    return {"status": "deleted"}


def _steps_payload(body_steps: list[LineStep] | None, moves: list[str] | None) -> list[dict]:
    if body_steps:
        return [normalize_step(s.model_dump()) for s in body_steps]
    if moves:
        return steps_from_moves(moves)
    return []


@router.post("/lines", response_model=LineDetail)
def admin_create_line(body: AdminLineCreate, db: Session = Depends(get_db)) -> LineDetail:
    if not db.get(Course, body.course_id):
        raise HTTPException(status_code=404, detail="Course not found")
    steps = _steps_payload(body.steps, body.moves_san)
    ok, err = validate_steps_on_board(steps, body.starting_fen)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    lid = body.id or f"{body.course_id}-{slugify(body.name)}-{uuid.uuid4().hex[:6]}"
    if db.get(Line, lid):
        raise HTTPException(status_code=409, detail="Line id already exists")
    ln = Line(
        id=lid,
        course_id=body.course_id,
        name=body.name,
        starting_fen=body.starting_fen,
        notes=body.notes,
        sort_order=body.sort_order,
        chapter=body.chapter or "",
        default_learn_depth=body.default_learn_depth,
    )
    ln.set_steps(steps)
    db.add(ln)
    db.commit()
    db.refresh(ln)
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == lid).one()
    return line_to_detail(ln)


@router.get("/lines/{line_id}", response_model=LineDetail)
def admin_get_line(line_id: str, db: Session = Depends(get_db)) -> LineDetail:
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == line_id).first()
    if not ln:
        raise HTTPException(status_code=404, detail="Line not found")
    return line_to_detail(ln)


@router.patch("/lines/{line_id}", response_model=LineDetail)
def admin_update_line(
    line_id: str, body: AdminLineUpdate, db: Session = Depends(get_db)
) -> LineDetail:
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == line_id).first()
    if not ln:
        raise HTTPException(status_code=404, detail="Line not found")
    fen = body.starting_fen if body.starting_fen is not None else ln.starting_fen
    if body.steps is not None or body.moves_san is not None:
        steps = _steps_payload(
            body.steps,
            body.moves_san if body.moves_san is not None else None,
        )
        if not steps:
            steps = ln.get_steps()
        ok, err = validate_steps_on_board(steps, fen)
        if not ok:
            raise HTTPException(status_code=400, detail=err)
        ln.set_steps(steps)
    if body.name is not None:
        ln.name = body.name
    if body.starting_fen is not None:
        ln.starting_fen = body.starting_fen
    if body.notes is not None:
        ln.notes = body.notes
    if body.sort_order is not None:
        ln.sort_order = body.sort_order
    if body.chapter is not None:
        ln.chapter = body.chapter
    if body.default_learn_depth is not None:
        ln.default_learn_depth = body.default_learn_depth
    db.commit()
    ln = db.query(Line).options(joinedload(Line.course)).filter(Line.id == line_id).one()
    return line_to_detail(ln)


@router.delete("/lines/{line_id}")
def admin_delete_line(line_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    ln = db.get(Line, line_id)
    if not ln:
        raise HTTPException(status_code=404, detail="Line not found")
    db.delete(ln)
    db.commit()
    return {"status": "deleted"}


@router.post("/pgn/import", response_model=PgnImportResponse)
def admin_import_pgn(body: PgnImportRequest) -> PgnImportResponse:
    moves, steps, err = pgn_to_moves(body.pgn)
    if err:
        raise HTTPException(status_code=400, detail=err)
    step_models = [
        LineStep(moves=s["moves"], comment=s.get("comment", ""), arrows=s.get("arrows", []))
        for s in steps
    ]
    return PgnImportResponse(moves_san=moves, steps=step_models, move_count=len(moves))


@router.post("/moves/validate", response_model=ValidateMovesResponse)
def admin_validate_moves(body: ValidateMovesRequest) -> ValidateMovesResponse:
    if body.steps:
        steps = [normalize_step(s.model_dump()) for s in body.steps]
    elif body.moves_san:
        steps = steps_from_moves(body.moves_san)
    else:
        return ValidateMovesResponse(valid=False, error="Provide steps or moves_san")
    ok, err = validate_steps_on_board(steps, body.starting_fen)
    return ValidateMovesResponse(valid=ok, error=err)


@router.post("/seed")
def admin_seed(db: Session = Depends(get_db)) -> dict[str, int]:
    n = seed_from_json_if_empty(db)
    return {"seeded": n}
