"""Accuracy scoring aligned with mistake tags."""

from chessapp.analysis.services.game_insights.accuracy import move_accuracy_score


def test_sub_threshold_noise_scores_100():
    assert move_accuracy_score(
        effective_cp_loss=8,
        tag_type=None,
        played_uci="c7c5",
        best_uci="c7c5",
    ) == 100.0


def test_minor_loss_uses_gentle_band_not_100():
    score = move_accuracy_score(
        effective_cp_loss=32,
        tag_type=None,
        played_uci="b7b6",
        best_uci="c8g4",
    )
    assert 60.0 < score < 90.0


def test_inaccuracy_uses_caps_curve():
    score = move_accuracy_score(
        effective_cp_loss=75,
        tag_type="inaccuracy",
        played_uci="b7b6",
        best_uci="c8g4",
    )
    assert score < 20.0


def test_engine_best_scores_100_even_with_swing_noise():
    assert move_accuracy_score(
        effective_cp_loss=29,
        tag_type="best",
        played_uci="d5d4",
        best_uci="d5d4",
    ) == 100.0


def test_large_mistake_near_zero():
    score = move_accuracy_score(
        effective_cp_loss=184,
        tag_type="mistake",
        played_uci="a8b8",
        best_uci="d7d6",
    )
    assert score == 0.0
