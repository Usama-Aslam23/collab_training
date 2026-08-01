from chessapp.games.line_steps import steps_with_fen
from chessapp.games.models import Line
from chessapp.games.schemas import LineDetail, LineStep


def line_to_detail(ln: Line) -> LineDetail:
    steps_raw = steps_with_fen(ln.get_steps(), ln.starting_fen)
    steps = [
        LineStep(
            moves=s["moves"],
            comment=s.get("comment", ""),
            arrows=s.get("arrows", []),
            fen=s.get("fen"),
        )
        for s in steps_raw
    ]
    return LineDetail(
        id=ln.id,
        course_id=ln.course_id,
        name=ln.name,
        moves_san=ln.moves_list(),
        steps=steps,
        starting_fen=ln.starting_fen,
        notes=ln.notes,
        chapter=ln.chapter or "",
        default_learn_depth=ln.default_learn_depth,
        course_title=ln.course.title,
        course_side=ln.course.side,
    )
