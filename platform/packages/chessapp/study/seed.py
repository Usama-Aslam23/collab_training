import json
import uuid

from sqlalchemy.orm import Session

from chessapp.games.line_steps import steps_from_moves
from chessapp.games.models import Course, Line
from chessapp.study.config import courses_json_path


def seed_from_json_if_empty(db: Session) -> int:
    if db.query(Course).count() > 0:
        return 0
    path = courses_json_path()
    if not path.exists():
        return 0
    raw = json.loads(path.read_text(encoding="utf-8"))
    count = 0
    for item in raw:
        cid = item["id"]
        course = Course(
            id=cid,
            title=item["title"],
            description=item.get("description", ""),
            side=item.get("side", "white"),
            tags=json.dumps(item.get("tags", [])),
            difficulty=item.get("difficulty", "intermediate"),
            published=True,
        )
        db.add(course)
        line = Line(
            id=f"{cid}-main",
            course_id=cid,
            name="Main line",
            sort_order=0,
        )
        line.set_steps(steps_from_moves(item.get("moves_san", [])))
        db.add(line)
        count += 1
    db.commit()
    return count


def slugify(text: str) -> str:
    import re

    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or str(uuid.uuid4())[:8]
