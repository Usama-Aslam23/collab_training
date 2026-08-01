import Link from "next/link";
import { getGame } from "@/lib/api";
import GameAnalysisView from "@/components/chess/GameAnalysisView";
import AnalyzeGameButton from "@/components/chess/AnalyzeGameButton";

interface PageProps {
  params: Promise<{ id: string }>;
}

export default async function GameDetailPage({ params }: PageProps) {
  const { id } = await params;
  let game: Awaited<ReturnType<typeof getGame>> | null = null;
  let error: string | null = null;
  try {
    game = await getGame(id);
  } catch (e) {
    error = e instanceof Error ? e.message : String(e);
  }

  if (error) {
    return (
      <div>
        <p style={{ marginBottom: 16 }}>
          <Link href="/games">← Back to Games</Link>
        </p>
        <p style={{ color: "#c62828" }}>Failed to load game: {error}</p>
      </div>
    );
  }

  if (!game) {
    return (
      <div>
        <p style={{ marginBottom: 16 }}>
          <Link href="/games">← Back to Games</Link>
        </p>
        <p>Game not found.</p>
      </div>
    );
  }

  const positions = game.positions ?? [];
  const hasPositions = Array.isArray(game.positions) && game.positions.length > 0;
  console.log("[GameDetailPage] game.id:", game.id, "positions.length:", positions.length, "hasPositions:", hasPositions);

  return (
    <div>
      <p style={{ marginBottom: 8 }}>
        <Link href="/games">← Back to Games</Link>
      </p>
      <h1 style={{ marginBottom: 4 }}>Game {game.id}</h1>
      <p style={{ marginBottom: 0, fontSize: 14, color: "#666" }}>
        {game.white_player ?? "White"} vs {game.black_player ?? "Black"}
        {game.result ? ` · ${game.result}` : ""}
      </p>
      <AnalyzeGameButton gameId={game.id} />

      {hasPositions ? (
        <GameAnalysisView game={game} />
      ) : (
        <>
          <dl style={{ marginTop: 24, marginBottom: 24, maxWidth: 560 }}>
            <div style={{ marginBottom: 8 }}>
              <dt style={{ fontWeight: 600, display: "inline" }}>White: </dt>
              <dd style={{ display: "inline", margin: 0 }}>{game.white_player ?? "—"}</dd>
            </div>
            <div style={{ marginBottom: 8 }}>
              <dt style={{ fontWeight: 600, display: "inline" }}>Black: </dt>
              <dd style={{ display: "inline", margin: 0 }}>{game.black_player ?? "—"}</dd>
            </div>
            <div style={{ marginBottom: 8 }}>
              <dt style={{ fontWeight: 600, display: "inline" }}>Result: </dt>
              <dd style={{ display: "inline", margin: 0 }}>{game.result ?? "—"}</dd>
            </div>
            <div style={{ marginBottom: 8 }}>
              <dt style={{ fontWeight: 600, display: "inline" }}>Source: </dt>
              <dd style={{ display: "inline", margin: 0 }}>{game.source ?? "—"}</dd>
            </div>
            <div style={{ marginBottom: 8 }}>
              <dt style={{ fontWeight: 600, display: "inline" }}>Time control: </dt>
              <dd style={{ display: "inline", margin: 0 }}>{game.time_control ?? "—"}</dd>
            </div>
            <div style={{ marginBottom: 8 }}>
              <dt style={{ fontWeight: 600, display: "inline" }}>Opening: </dt>
              <dd style={{ display: "inline", margin: 0 }}>{game.opening_name ?? "—"}</dd>
            </div>
            <div style={{ marginBottom: 8 }}>
              <dt style={{ fontWeight: 600, display: "inline" }}>Played at: </dt>
              <dd style={{ display: "inline", margin: 0 }}>{game.played_at ?? "—"}</dd>
            </div>
          </dl>
          <section>
            <h2 style={{ marginBottom: 12 }}>Raw PGN</h2>
            <pre
              style={{
                padding: 16,
                background: "#f5f5f5",
                borderRadius: 4,
                overflow: "auto",
                fontSize: 12,
                whiteSpace: "pre-wrap",
                wordBreak: "break-all",
              }}
            >
              {game.raw_pgn ?? "—"}
            </pre>
          </section>
        </>
      )}
    </div>
  );
}
