from chessapp.prep.line_steps import steps_with_fen
from chessapp.games.models import PrepLine, PrepLineProgress
from chessapp.prep.prep_tree import count_branches, enrich_tree_with_fens, main_line_san, normalize_root
from chessapp.games.schemas import (
    LineStep,
    PrepLineDetail,
    PrepLineSummary,
    PrepProgressRecord,
    PrepTreeEdge,
    PrepTreeRoot,
)


def _edge_to_schema(edge: dict) -> PrepTreeEdge:
    return PrepTreeEdge(
        san=edge.get("san") or "",
        comment=edge.get("comment") or "",
        arrows=edge.get("arrows") or [],
        fen=edge.get("fen"),
        children=[_edge_to_schema(c) for c in edge.get("children") or []],
    )


def _tree_to_schema(root: dict) -> PrepTreeRoot:
    return PrepTreeRoot(
        comment=root.get("comment") or "",
        arrows=root.get("arrows") or [],
        fen=root.get("fen"),
        children=[_edge_to_schema(c) for c in root.get("children") or []],
    )


def prep_line_to_detail(ln: PrepLine, progress: PrepLineProgress | None = None) -> PrepLineDetail:
    root = enrich_tree_with_fens(ln.get_tree(), ln.starting_fen)
    main = main_line_san(root)
    steps = [
        LineStep(
            moves=s["moves"],
            comment=s.get("comment", ""),
            arrows=s.get("arrows", []),
            fen=s.get("fen"),
        )
        for s in steps_with_fen(
            [{"moves": [san], "comment": "", "arrows": []} for san in main],
            ln.starting_fen,
        )
    ]
    prog = None
    if progress:
        prog = PrepProgressRecord(
            prep_line_id=progress.prep_line_id,
            mastery=progress.mastery,
            times_completed=progress.times_completed,
            times_failed=progress.times_failed,
            current_streak=progress.current_streak,
            next_review_at=progress.next_review_at,
            last_studied_at=progress.last_studied_at,
        )
    return PrepLineDetail(
        id=ln.id,
        name=ln.name,
        side=ln.side,
        moves_san=main,
        steps=steps,
        tree=_tree_to_schema(root),
        starting_fen=ln.starting_fen,
        notes=ln.notes,
        tags=ln.tag_list(),
        created_at=ln.created_at,
        updated_at=ln.updated_at,
        progress=prog,
    )


def prep_line_to_summary(ln: PrepLine, progress: PrepLineProgress | None = None) -> PrepLineSummary:
    root = ln.get_tree()
    mastery = progress.mastery if progress else 0.0
    return PrepLineSummary(
        id=ln.id,
        name=ln.name,
        side=ln.side,
        move_count=len(main_line_san(root)),
        branch_count=count_branches(root),
        tags=ln.tag_list(),
        mastery=mastery,
        updated_at=ln.updated_at,
    )
