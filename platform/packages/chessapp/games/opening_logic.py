import chess


def user_to_move(board: chess.Board, side: str) -> bool:
    user_white = side.lower() == "white"
    return (board.turn == chess.WHITE and user_white) or (
        board.turn == chess.BLACK and not user_white
    )


def compute_opening_state(
    moves_san: list[str],
    side: str,
    played_san: list[str],
    starting_fen: str | None = None,
) -> dict:
    if len(played_san) > len(moves_san) or played_san != moves_san[: len(played_san)]:
        return {"valid": False, "error": "Line does not match this variation."}

    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError as e:
        return {"valid": False, "error": f"Invalid starting FEN: {e}"}

    for san in played_san:
        try:
            board.push_san(san)
        except ValueError as e:
            return {"valid": False, "error": str(e)}

    if len(played_san) == len(moves_san):
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": True,
            "user_to_move": False,
            "opponent_move_san": None,
            "expected_move_san": None,
            "move_index": len(played_san),
        }

    next_san = moves_san[len(played_san)]
    try:
        move = board.parse_san(next_san)
    except ValueError:
        return {"valid": False, "error": f"Invalid SAN in line data: {next_san}"}

    if user_to_move(board, side):
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": False,
            "user_to_move": True,
            "opponent_move_san": None,
            "expected_move_san": next_san,
            "move_index": len(played_san),
        }

    board.push(move)
    return {
        "valid": True,
        "fen": board.fen(),
        "finished": False,
        "user_to_move": user_to_move(board, side),
        "opponent_move_san": next_san,
        "expected_move_san": None,
        "move_index": len(played_san) + 1,
    }


def validate_moves_san(moves: list[str], starting_fen: str | None = None) -> tuple[bool, str | None]:
    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError as e:
        return False, str(e)
    for san in moves:
        try:
            board.push_san(san.strip())
        except ValueError as e:
            return False, f"Invalid move '{san}': {e}"
    return True, None


def pgn_to_moves(pgn_text: str) -> tuple[list[str], list[dict], str | None]:
    import io

    import chess.pgn

    from chessapp.games.line_steps import steps_from_moves

    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        return [], [], "Could not parse PGN"
    board = game.board()
    moves: list[str] = []
    node = game
    while node.variations:
        node = node.variation(0)
        if node.move is None:
            break
        moves.append(board.san(node.move))
        board.push(node.move)
    if not moves:
        return [], [], "PGN has no moves"
    return moves, steps_from_moves(moves), None
