"""Coach game brief must respect user color and who played each mistake."""

from __future__ import annotations

from chessapp.agent.analysis_wait import build_coach_game_brief


def _detail_black_win_user_black() -> dict:
    return {
        "result": "0-1",
        "user_color": "black",
        "user_outcome": "win",
        "user_result_label": "You won as Black",
        "white_player": "Opponent",
        "black_player": "Hero",
        "opening_name": "Sicilian Defense: Dragon Variation",
        "insights": {
            "opening": {"name": "Sicilian Defense: Dragon Variation", "eco": "B76"},
            "mistakes": {"blunders": 1, "mistakes": 0, "inaccuracies": 0},
            "phases": {"segments": []},
            "accuracy": {"white": 70.0, "black": 85.0},
            "tactical_motifs": {"top_motifs": [], "highlights": []},
        },
        "positions": [
            {
                "ply_number": 0,
                "side_to_move": "white",
                "eval_cp": 20,
                "move_san": None,
            },
            {
                "ply_number": 1,
                "side_to_move": "black",
                "eval_cp": 15,
                "move_san": "c5",
                "move_number": 1,
            },
            {
                "ply_number": 2,
                "side_to_move": "black",
                "eval_cp": 10,
                "move_san": "Nf3",
                "move_number": 2,
                "tag_type": "mistake",
                "cp_loss": 80,
                "best_move_san": "d4",
                "themes": [{"motif": "fork"}],
            },
        ],
    }


def test_user_won_as_black_label() -> None:
    brief = build_coach_game_brief(_detail_black_win_user_black())
    assert brief["user_color"] == "black"
    assert brief["user_outcome"] == "win"
    assert "won" in brief["user_result_label"].lower()
    assert "black" in brief["user_result_label"].lower()


def test_mistake_attributed_to_player_who_moved() -> None:
    brief = build_coach_game_brief(_detail_black_win_user_black())
    # Nf3 by White: side_to_move black means White just moved (opponent mistake).
    user_mistakes = brief["user_critical_moments"]
    assert len(user_mistakes) == 0
    opp = brief["opponent_critical_moments"]
    assert len(opp) == 1
    assert opp[0]["played_by"] == "white"
    assert opp[0]["is_user_move"] is False


def test_user_mistake_flagged_correctly() -> None:
    detail = _detail_black_win_user_black()
    detail["positions"].append(
        {
            "ply_number": 3,
            "side_to_move": "white",
            "eval_cp": -200,
            "move_san": "h6",
            "move_number": 2,
            "tag_type": "blunder",
            "cp_loss": 300,
            "best_move_san": "Nc6",
            "themes": [{"motif": "pin"}],
        }
    )
    brief = build_coach_game_brief(detail)
    user = brief["user_critical_moments"]
    assert len(user) == 1
    assert user[0]["played_by"] == "black"
    assert user[0]["is_user_move"] is True
    assert user[0]["motifs"] == ["pin"]
