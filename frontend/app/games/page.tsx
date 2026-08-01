import Link from "next/link";
import { getGames } from "@/lib/api";

export default async function GamesPage() {
  let games: Awaited<ReturnType<typeof getGames>> = [];
  let error: string | null = null;
  try {
    games = await getGames();
  } catch (e) {
    error = e instanceof Error ? e.message : String(e);
  }

  if (error) {
    return (
      <div>
        <h1 style={{ marginBottom: 16 }}>Games</h1>
        <p style={{ color: "#c62828" }}>Failed to load games: {error}</p>
      </div>
    );
  }

  return (
    <div>
      <h1 style={{ marginBottom: 24 }}>Games</h1>
      {games.length === 0 ? (
        <p>No games yet. Import a PGN from the Import page.</p>
      ) : (
        <table style={{ borderCollapse: "collapse", width: "100%", maxWidth: 900 }}>
          <thead>
            <tr style={{ borderBottom: "2px solid #333", textAlign: "left" }}>
              <th style={{ padding: "8px 12px" }}>ID</th>
              <th style={{ padding: "8px 12px" }}>White</th>
              <th style={{ padding: "8px 12px" }}>Black</th>
              <th style={{ padding: "8px 12px" }}>Result</th>
              <th style={{ padding: "8px 12px" }}>Source</th>
              <th style={{ padding: "8px 12px" }}>Played at</th>
            </tr>
          </thead>
          <tbody>
            {games.map((g) => (
              <tr key={g.id} style={{ borderBottom: "1px solid #ddd" }}>
                <td style={{ padding: "8px 12px" }}>
                  <Link href={`/games/${g.id}`}>{g.id}</Link>
                </td>
                <td style={{ padding: "8px 12px" }}>{g.white_player ?? "—"}</td>
                <td style={{ padding: "8px 12px" }}>{g.black_player ?? "—"}</td>
                <td style={{ padding: "8px 12px" }}>{g.result ?? "—"}</td>
                <td style={{ padding: "8px 12px" }}>{g.source ?? "—"}</td>
                <td style={{ padding: "8px 12px" }}>{g.played_at ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
