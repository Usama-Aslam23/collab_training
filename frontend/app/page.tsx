import Link from "next/link";

export default function HomePage() {
  return (
    <div>
      <h1 style={{ marginBottom: 16 }}>Chess App Test Console</h1>
      <p style={{ marginBottom: 24, maxWidth: 560 }}>
        This is a lightweight internal testing UI for the chess app. Use it to import PGNs,
        view the list of games, and open game details. No auth, no chessboard — just data.
      </p>
      <p>
        <Link href="/import" style={{ marginRight: 16 }}>Import PGN</Link>
        <Link href="/games">View Games</Link>
      </p>
    </div>
  );
}
