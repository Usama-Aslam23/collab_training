"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Chess, type Square } from "chess.js";
import { ChessboardFrame } from "@/components/ChessboardFrame";
import { LichessBookPanel } from "@/components/LichessBookPanel";
import { PromotionModal } from "@/components/PromotionModal";
import { selectedSquareWithLegalMoves, useClickToMove } from "@/lib/chess-board/dist";
import {
  addMoveToTree,
  deleteBranchAtPath,
  emptyRoot,
  fenAtPath,
  listVariationPaths,
  nodeAfterPath,
  updateEdgeComment,
  type PrepTreeRoot,
} from "@/lib/prep-tree";
import {
  createPrepLine,
  exportPrepPgn,
  fetchPrepLine,
  importPrepPgn,
  updatePrepLine,
} from "@/lib/prep-api";
import { useStudyClientId } from "@/lib/use-study-client-id";

type PromoPiece = "q" | "r" | "b" | "n";

function tryMove(g: Chess, from: string, to: string, promotion?: PromoPiece) {
  if (from === to) return null;
  const piece = g.get(from as Square);
  if (!piece) return null;
  const needsPromo = piece.type === "p" && (to[1] === "8" || to[1] === "1");
  try {
    return g.move({
      from: from as Square,
      to: to as Square,
      promotion: needsPromo ? (promotion ?? "q") : undefined,
    });
  } catch {
    return null;
  }
}

type Props = {
  lineId?: string;
};

export function PrepLineEditor({ lineId }: Props) {
  const router = useRouter();
  const clientId = useStudyClientId();
  const [name, setName] = useState("New prep line");
  const [side, setSide] = useState<"white" | "black">("white");
  const [notes, setNotes] = useState("");
  const [tree, setTree] = useState<PrepTreeRoot>(emptyRoot);
  const [pathSan, setPathSan] = useState<string[]>([]);
  const [startingFen, setStartingFen] = useState<string | null>(null);
  const [pendingPromo, setPendingPromo] = useState<{ from: string; to: string } | null>(null);
  const [pgnPaste, setPgnPaste] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [loaded, setLoaded] = useState(!lineId);

  const fen = useMemo(() => fenAtPath(startingFen, pathSan), [startingFen, pathSan]);
  const variations = useMemo(() => listVariationPaths(tree), [tree]);
  const atNode = useMemo(() => nodeAfterPath(tree, pathSan), [tree, pathSan]);
  const nextMoves = atNode?.children.map((c) => c.san) ?? [];

  const loadLine = useCallback(async () => {
    if (!lineId || !clientId) return;
    try {
      const ln = await fetchPrepLine(clientId, lineId);
      setName(ln.name);
      setSide(ln.side === "black" ? "black" : "white");
      setNotes(ln.notes);
      setStartingFen(ln.starting_fen);
      setTree(ln.tree ?? emptyRoot());
      setPathSan([]);
      setLoaded(true);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to load line");
    }
  }, [lineId, clientId]);

  useEffect(() => {
    void loadLine();
  }, [loadLine]);

  const appendMove = useCallback(
    (san: string, opts?: { extendPath?: boolean }) => {
      setTree((t) => addMoveToTree(t, pathSan, san));
      if (opts?.extendPath !== false) {
        setPathSan((p) => [...p, san]);
      }
      setErr(null);
    },
    [pathSan],
  );

  const tryUserMove = useCallback(
    (from: string, to: string, promotion?: PromoPiece) => {
      const g = new Chess(fen);
      const m = tryMove(g, from, to, promotion);
      if (!m) return false;
      appendMove(m.san);
      return true;
    },
    [fen, appendMove],
  );

  const turnColor = useMemo(() => {
    try {
      return new Chess(fen).turn();
    } catch {
      return "w" as const;
    }
  }, [fen]);

  const { selectedSquare, clearSelection, onBoardClick } = useClickToMove({
    enabled: !pendingPromo,
    userColor: turnColor,
    onMove: (from, to) => {
      const g = new Chess(fen);
      const piece = g.get(from as Square);
      const needsPromo = piece?.type === "p" && (to[1] === "8" || to[1] === "1");
      if (needsPromo) {
        setPendingPromo({ from, to });
        return false;
      }
      const ok = tryUserMove(from, to);
      if (ok) clearSelection();
      return ok;
    },
  });

  const onPieceDrop = useCallback(
    ({ sourceSquare, targetSquare }: { sourceSquare: string; targetSquare: string | null }) => {
      if (!targetSquare) return false;
      return tryUserMove(sourceSquare, targetSquare);
    },
    [tryUserMove],
  );

  const squareStyles = useMemo(() => {
    if (!selectedSquare) return {};
    try {
      return selectedSquareWithLegalMoves(new Chess(fen), selectedSquare);
    } catch {
      return {};
    }
  }, [selectedSquare, fen]);

  const save = async () => {
    if (!clientId) {
      setErr("Study client id not ready.");
      return;
    }
    if (!tree.children.length) {
      setErr("Add at least one move.");
      return;
    }
    setSaving(true);
    setErr(null);
    try {
      if (lineId) {
        await updatePrepLine(clientId, lineId, { name, side, tree, notes, starting_fen: startingFen });
        router.push(`/prep/${lineId}`);
      } else {
        const created = await createPrepLine(clientId, { name, side, tree, notes, starting_fen: startingFen });
        router.push(`/prep/${created.id}`);
      }
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const doImport = async () => {
    if (!clientId || !pgnPaste.trim()) return;
    setSaving(true);
    setErr(null);
    try {
      const { line } = await importPrepPgn(clientId, pgnPaste, { name, side, notes });
      router.push(`/prep/${line.id}`);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Import failed");
    } finally {
      setSaving(false);
    }
  };

  const doExport = async () => {
    if (!clientId || !lineId) return;
    try {
      const text = await exportPrepPgn(clientId, lineId);
      await navigator.clipboard.writeText(text);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Export failed");
    }
  };

  if (lineId && !loaded) {
    return <div className="px-4 py-10 text-sm">Loading line…</div>;
  }

  const pathKey = pathSan.join("|");

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px_280px]">
      <div>
        <ChessboardFrame
          fen={fen}
          orientation={side}
          userColor={turnColor}
          allowDrag={!pendingPromo}
          onPieceDrop={onPieceDrop}
          onBoardClick={onBoardClick}
          squareStyles={squareStyles}
          yourTurn
        />
        {pendingPromo && (
          <PromotionModal
            color={side}
            onPick={(p) => {
              tryUserMove(pendingPromo.from, pendingPromo.to, p);
              setPendingPromo(null);
            }}
            onCancel={() => setPendingPromo(null)}
          />
        )}
        <p className="mt-2 font-mono text-xs" style={{ color: "var(--text-muted)" }}>
          {pathSan.length ? pathSan.join(" ") : "Starting position"}
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost"
            disabled={!pathSan.length}
            onClick={() => setPathSan((p) => p.slice(0, -1))}
          >
            Step back
          </button>
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost"
            disabled={!pathSan.length}
            onClick={() => {
              setTree((t) => deleteBranchAtPath(t, pathSan));
              setPathSan((p) => p.slice(0, -1));
            }}
          >
            Delete branch
          </button>
        </div>
      </div>

      <aside className="trainer-card flex flex-col gap-3 p-4">
        <LichessBookPanel fen={fen} onPickMove={(san) => appendMove(san)} />
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          Click a move to extend the line. To add a <strong>sibling</strong> branch, use Step back first,
          then pick from the explorer.
        </p>
        {nextMoves.length > 0 && (
          <div>
            <p className="text-xs font-medium">In your tree here:</p>
            <p className="font-mono text-xs">{nextMoves.join(", ")}</p>
          </div>
        )}
      </aside>

      <div className="flex flex-col gap-4">
        <label className="block text-sm">
          <span className="font-medium">Line name</span>
          <input className="trainer-input mt-1 w-full" value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="block text-sm">
          <span className="font-medium">Your color</span>
          <select
            className="trainer-input mt-1 w-full"
            value={side}
            onChange={(e) => setSide(e.target.value as "white" | "black")}
          >
            <option value="white">White</option>
            <option value="black">Black</option>
          </select>
        </label>
        <label className="block text-sm">
          <span className="font-medium">Notes</span>
          <textarea className="trainer-input mt-1 min-h-[60px] w-full" value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
        {pathSan.length > 0 && (
          <label className="block text-sm">
            <span className="font-medium">Comment after {pathSan[pathSan.length - 1]}</span>
            <textarea
              className="trainer-input mt-1 min-h-[72px] w-full"
              value={
                (() => {
                  const n = nodeAfterPath(tree, pathSan);
                  return n && "san" in n ? n.comment : "";
                })()
              }
              onChange={(e) => setTree((t) => updateEdgeComment(t, pathSan, e.target.value))}
            />
          </label>
        )}
        <div>
          <p className="text-xs font-medium">Variations ({variations.length})</p>
          <ul className="mt-1 max-h-40 space-y-0.5 overflow-y-auto font-mono text-xs">
            <li>
              <button
                type="button"
                className={`w-full rounded px-2 py-1 text-left ${pathSan.length === 0 ? "bg-[var(--accent)]/15 font-semibold" : ""}`}
                onClick={() => setPathSan([])}
              >
                (start)
              </button>
            </li>
            {variations.map((v) => (
              <li key={v.path.join("|")}>
                <button
                  type="button"
                  className={`w-full rounded px-2 py-1 text-left ${v.path.join("|") === pathKey ? "bg-[var(--accent)]/15 font-semibold" : ""}`}
                  onClick={() => setPathSan(v.path)}
                >
                  {v.label}
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="trainer-btn trainer-btn--primary"
            onClick={() => void save()}
            disabled={saving || !tree.children.length}
          >
            {saving ? "Saving…" : "Save tree"}
          </button>
          {lineId && (
            <button type="button" className="trainer-btn trainer-btn--ghost" onClick={() => void doExport()}>
              Copy PGN
            </button>
          )}
        </div>
        <details className="rounded-lg border p-3" style={{ borderColor: "var(--border)" }}>
          <summary className="cursor-pointer text-sm font-medium">Import PGN (with variations)</summary>
          <textarea
            className="trainer-input mt-2 min-h-[100px] w-full font-mono text-xs"
            placeholder="Paste PGN…"
            value={pgnPaste}
            onChange={(e) => setPgnPaste(e.target.value)}
          />
          <button type="button" className="trainer-btn trainer-btn--ghost mt-2" onClick={() => void doImport()} disabled={saving}>
            Import
          </button>
        </details>
        {err && (
          <p className="text-sm text-red-600" role="alert">
            {err}
          </p>
        )}
        {lineId && (
          <Link href={`/prep/train/${lineId}?all=1`} className="trainer-btn trainer-btn--primary text-center">
            Train all variations
          </Link>
        )}
      </div>
    </div>
  );
}
