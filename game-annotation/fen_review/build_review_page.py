#!/usr/bin/env python3
"""Build a static HTML review page from validated positions.json."""

from __future__ import annotations

import json
from pathlib import Path


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>FEN Review Corpus — game-annotation</title>
  <link rel="stylesheet"
        href="https://unpkg.com/@chrisoakman/chessboardjs@1.0.0/dist/chessboard-1.0.0.min.css" />
  <style>
    :root {
      --bg: #0f1117;
      --panel: #1a1d27;
      --text: #e8eaed;
      --muted: #9aa0a6;
      --accent: #6ea8fe;
      --tag: #2d3348;
      --ok: #3dd68c;
      --bad: #ff6b6b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: ui-sans-serif, system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    header {
      padding: 1.5rem 2rem;
      border-bottom: 1px solid #2a2f3a;
      background: var(--panel);
      position: sticky;
      top: 0;
      z-index: 10;
    }
    header h1 { margin: 0 0 .25rem; font-size: 1.4rem; }
    header p { margin: 0; color: var(--muted); font-size: .95rem; }
    .toolbar {
      display: flex;
      flex-wrap: wrap;
      gap: .75rem;
      margin-top: 1rem;
      align-items: center;
    }
    input, select, button {
      background: #12151c;
      color: var(--text);
      border: 1px solid #343a46;
      border-radius: 8px;
      padding: .5rem .75rem;
      font-size: .9rem;
    }
    button { cursor: pointer; }
    button:hover, select:hover, input:focus { border-color: var(--accent); outline: none; }
    main { padding: 1.5rem 2rem 3rem; }
    .stats { color: var(--muted); margin-bottom: 1rem; }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 1rem;
    }
    .card {
      background: var(--panel);
      border: 1px solid #2a2f3a;
      border-radius: 12px;
      overflow: hidden;
    }
    .board-wrap { width: 100%; max-width: 340px; margin: 0 auto; }
    .card-body { padding: 1rem; }
    .card h2 { margin: 0 0 .35rem; font-size: 1.05rem; }
    .id { color: var(--accent); font-family: ui-monospace, monospace; font-size: .8rem; }
    .fen {
      font-family: ui-monospace, monospace;
      font-size: .72rem;
      color: var(--muted);
      word-break: break-all;
      margin: .5rem 0;
      padding: .5rem;
      background: #12151c;
      border-radius: 6px;
    }
    .notes { color: var(--muted); font-size: .85rem; margin: .5rem 0; }
    .tags { display: flex; flex-wrap: wrap; gap: .35rem; margin-top: .5rem; }
    .tag {
      background: var(--tag);
      color: #c5cae9;
      font-size: .72rem;
      padding: .2rem .45rem;
      border-radius: 999px;
    }
    .valid { font-size: .8rem; margin-top: .5rem; }
    .valid.ok { color: var(--ok); }
    .valid.bad { color: var(--bad); }
    .verified {
      font-size: .8rem;
      margin-top: .35rem;
      padding: .4rem .5rem;
      border-radius: 6px;
      border-left: 3px solid var(--ok);
      background: rgba(61, 214, 140, .08);
    }
    .verified.bad { border-left-color: var(--bad); background: rgba(255, 107, 107, .08); }
    .verified b { color: var(--ok); }
    .verified.bad b { color: var(--bad); }
    .hidden { display: none !important; }
  </style>
</head>
<body>
  <header>
    <h1>FEN Review Corpus</h1>
    <p>Manual verification page for <code>game-annotation/doc.md</code> feature categories</p>
    <div class="toolbar">
      <input id="search" type="search" placeholder="Search label, id, FEN, notes..." />
      <select id="categoryFilter">
        <option value="">All categories</option>
        __CATEGORY_OPTIONS__
      </select>
      <button id="copyVisible">Copy visible FENs</button>
    </div>
  </header>
  <main>
    <div class="stats" id="stats"></div>
    <div class="grid" id="grid"></div>
  </main>

  <script src="https://code.jquery.com/jquery-3.7.1.min.js"></script>
  <script src="https://unpkg.com/@chrisoakman/chessboardjs@1.0.0/dist/chessboard-1.0.0.min.js"></script>
  <script>
    const POSITIONS = __POSITIONS_JSON__;

    const grid = document.getElementById('grid');
    const stats = document.getElementById('stats');
    const search = document.getElementById('search');
    const categoryFilter = document.getElementById('categoryFilter');

    function renderCards(filterText = '', category = '') {
      grid.innerHTML = '';
      let visible = 0;
      const q = filterText.trim().toLowerCase();

      POSITIONS.forEach((p, idx) => {
        const haystack = [p.id, p.label, p.fen, p.notes, ...(p.categories || [])]
          .join(' ').toLowerCase();
        const matchesSearch = !q || haystack.includes(q);
        const matchesCategory = !category || (p.categories || []).includes(category);
        if (!matchesSearch || !matchesCategory) return;

        visible += 1;
        const card = document.createElement('article');
        card.className = 'card';
        card.dataset.id = p.id;

        const boardId = `board-${idx}`;
        card.innerHTML = `
          <div class="board-wrap"><div id="${boardId}"></div></div>
          <div class="card-body">
            <div class="id">${p.id}</div>
            <h2>${p.label}</h2>
            <div class="fen">${p.fen}</div>
            <div class="notes">${p.notes || ''}</div>
            <div class="valid ${p.valid ? 'ok' : 'bad'}">${p.validation || (p.valid ? 'valid' : 'invalid')}</div>
            <div class="verified ${p.label_verified ? '' : 'bad'}">
              <b>${p.label_verified ? 'verified' : 'MISMATCH'}:</b> ${p.label_detail || ''}
            </div>
            <div class="tags">${(p.categories || []).map(c => `<span class="tag">${c}</span>`).join('')}</div>
          </div>`;
        grid.appendChild(card);

        Chessboard(boardId, {
          position: p.fen.split(' ')[0],
          draggable: false,
          pieceTheme: 'https://chessboardjs.com/img/chesspieces/wikipedia/{piece}.png'
        });
      });

      stats.textContent = `Showing ${visible} of ${POSITIONS.length} positions`;
    }

    search.addEventListener('input', () => renderCards(search.value, categoryFilter.value));
    categoryFilter.addEventListener('change', () => renderCards(search.value, categoryFilter.value));

    document.getElementById('copyVisible').addEventListener('click', () => {
      const q = search.value.trim().toLowerCase();
      const category = categoryFilter.value;
      const lines = POSITIONS.filter(p => {
        const haystack = [p.id, p.label, p.fen, p.notes, ...(p.categories || [])].join(' ').toLowerCase();
        const matchesSearch = !q || haystack.includes(q);
        const matchesCategory = !category || (p.categories || []).includes(category);
        return matchesSearch && matchesCategory;
      }).map(p => `${p.id}\\t${p.label}\\t${p.fen}`);
      navigator.clipboard.writeText(lines.join('\\n'));
    });

    renderCards();
  </script>
</body>
</html>
"""


def main() -> None:
    base = Path(__file__).parent
    data_path = base / "positions.json"
    if not data_path.exists():
        raise SystemExit("Run validate.py first to generate positions.json")

    positions = json.loads(data_path.read_text(encoding="utf-8"))
    categories = sorted({c for p in positions for c in p.get("categories", [])})
    options = "\n".join(f'<option value="{c}">{c}</option>' for c in categories)
    verified = sum(1 for p in positions if p.get("label_verified"))
    print(f"Label-verified {verified}/{len(positions)} positions")

    html = (
        HTML_TEMPLATE.replace("__CATEGORY_OPTIONS__", options)
        .replace("__POSITIONS_JSON__", json.dumps(positions))
    )

    out = base / "index.html"
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out} ({len(positions)} positions, {len(categories)} categories)")


if __name__ == "__main__":
    main()
