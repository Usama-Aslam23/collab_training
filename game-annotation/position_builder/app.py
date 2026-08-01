#!/usr/bin/env python3
"""
Manual position builder — a tiny dependency-free web app.

Set up a position on the board, tick the positional labels that apply, submit.
Each submission is validated with python-chess and appended to submissions.jsonl.

Run with a Python that has python-chess installed, e.g.:
    ../../platform/.venv/bin/python app.py
Then open http://localhost:8000
"""

from __future__ import annotations

import json
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import chess

from labels import LABEL_GROUPS, all_label_ids

BASE = Path(__file__).parent
STATIC = BASE / "static"
SUBMISSIONS = BASE / "submissions.jsonl"
PORT = 8770


def validate_fen(fen: str) -> tuple[bool, str]:
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        return False, f"Could not parse FEN: {exc}"
    if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None:
        return False, "Both kings must be on the board."
    if not board.is_valid():
        status = board.status()
        reasons = [name.replace("_", " ").lower()
                   for name, flag in chess.Status.__members__.items()
                   if flag and (status & flag) and name != "VALID"]
        detail = ", ".join(reasons) if reasons else "position is not legal"
        return False, f"Illegal position: {detail}."
    return True, "ok"


def read_submissions() -> list[dict]:
    if not SUBMISSIONS.exists():
        return []
    items = []
    for line in SUBMISSIONS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return items


def append_submission(entry: dict) -> None:
    with SUBMISSIONS.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def rewrite_submissions(items: list[dict]) -> None:
    with SUBMISSIONS.open("w", encoding="utf-8") as fh:
        for item in items:
            fh.write(json.dumps(item) + "\n")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quieter console
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, content_type: str):
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        route = urlparse(self.path).path
        if route == "/" or route == "/index.html":
            return self._file(STATIC / "index.html", "text/html; charset=utf-8")
        if route == "/labels":
            return self._json({"groups": LABEL_GROUPS})
        if route == "/submissions":
            return self._json({"submissions": list(reversed(read_submissions()))})
        static_path = (STATIC / route.lstrip("/")).resolve()
        if static_path.is_file() and str(static_path).startswith(str(STATIC.resolve())):
            ctype = "text/css" if static_path.suffix == ".css" else "application/javascript"
            return self._file(static_path, ctype)
        return self._json({"error": "not found"}, status=404)

    def do_POST(self):
        route = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return self._json({"ok": False, "error": "invalid JSON body"}, status=400)

        if route == "/submit":
            return self._handle_submit(payload)
        if route == "/delete":
            return self._handle_delete(payload)
        return self._json({"error": "not found"}, status=404)

    def _handle_submit(self, payload: dict):
        fen = (payload.get("fen") or "").strip()
        raw_labels = payload.get("labels") or []
        note = (payload.get("note") or "").strip()

        if not fen:
            return self._json({"ok": False, "error": "Missing FEN."}, status=400)
        if not isinstance(raw_labels, list) or not raw_labels:
            return self._json({"ok": False, "error": "Select at least one label."}, status=400)

        known = all_label_ids()
        normalized: list[dict] = []
        for item in raw_labels:
            if isinstance(item, str):
                lid, params = item, {}
            elif isinstance(item, dict):
                lid = item.get("id")
                params = item.get("params") or {}
                if not isinstance(params, dict):
                    return self._json({"ok": False, "error": "Label params must be an object."}, status=400)
            else:
                return self._json({"ok": False, "error": "Invalid label entry."}, status=400)
            if lid not in known:
                return self._json({"ok": False, "error": f"Unknown label: {lid}"}, status=400)
            clean = {k: str(v).strip() for k, v in params.items() if str(v).strip()}
            normalized.append({"id": lid, "params": clean})

        ok, msg = validate_fen(fen)
        if not ok:
            return self._json({"ok": False, "error": msg}, status=400)

        board = chess.Board(fen)
        entry = {
            "id": uuid.uuid4().hex[:12],
            "ts": int(time.time()),
            "fen": board.fen(),
            "side_to_move": "white" if board.turn else "black",
            "labels": normalized,
            "note": note,
        }
        append_submission(entry)
        return self._json({"ok": True, "entry": entry})

    def _handle_delete(self, payload: dict):
        sub_id = payload.get("id")
        items = read_submissions()
        remaining = [it for it in items if it.get("id") != sub_id]
        if len(remaining) == len(items):
            return self._json({"ok": False, "error": "id not found"}, status=404)
        rewrite_submissions(remaining)
        return self._json({"ok": True})


def main() -> None:
    STATIC.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Position builder running at http://localhost:{PORT}")
    print(f"Submissions saved to {SUBMISSIONS}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
