from chessapp.games.services.pgn_metadata import eco_url_to_opening_name, metadata_from_pgn

CHESSCOM_PGN = '''[Event "Live Chess"]
[Site "Chess.com"]
[ECO "A30"]
[ECOUrl "https://www.chess.com/openings/English-Opening-Symmetrical-Fianchetto-Rubinstein-Variation...7.O-O-e5-8.d3-Be7"]
[White "O_Lakki"]
[Black "usamaaslam"]
[Result "0-1"]

1. Nf3 c5 2. c4 Nf6 3. g3 d5 4. Bg2 Nc6 5. O-O e5 0-1
'''


def test_eco_url_to_opening_name_rubinstein():
    url = (
        "https://www.chess.com/openings/"
        "English-Opening-Symmetrical-Fianchetto-Rubinstein-Variation...7.O-O-e5-8.d3-Be7"
    )
    assert eco_url_to_opening_name(url) == (
        "English Opening: Symmetrical, Fianchetto, Rubinstein Variation"
    )


def test_eco_url_simple_variation():
    url = "https://www.chess.com/openings/Sicilian-Defense-Open-Variation"
    assert eco_url_to_opening_name(url) == "Sicilian Defense: Open Variation"


def test_metadata_prefers_opening_header():
    pgn = '[Opening "Queen\'s Gambit Declined"]\n[Result "1-0"]\n1. d4 d5 2. c4 e6 1-0'
    meta = metadata_from_pgn(pgn)
    assert meta["opening_name"] == "Queen's Gambit Declined"


def test_metadata_falls_back_to_eco_url():
    meta = metadata_from_pgn(CHESSCOM_PGN)
    assert meta["opening_name"] == (
        "English Opening: Symmetrical, Fianchetto, Rubinstein Variation"
    )
