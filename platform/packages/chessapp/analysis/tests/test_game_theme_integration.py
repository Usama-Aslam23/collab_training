from chessapp.analysis.services.game_theme_integration import _is_important_move


def test_inaccuracy_not_important():
    assert not _is_important_move(
        tag_type="inaccuracy",
        cp_loss=93,
        eval_before=31,
        eval_after=86,
    )


def test_mistake_is_important():
    assert _is_important_move(
        tag_type="mistake",
        cp_loss=184,
        eval_before=100,
        eval_after=284,
    )


def test_blunder_is_important():
    assert _is_important_move(
        tag_type="blunder",
        cp_loss=300,
        eval_before=0,
        eval_after=-300,
    )


def test_cp_loss_fallback_requires_mistake_floor():
    assert not _is_important_move(
        tag_type=None,
        cp_loss=90,
        eval_before=0,
        eval_after=90,
    )
    assert _is_important_move(
        tag_type=None,
        cp_loss=130,
        eval_before=0,
        eval_after=-130,
    )
