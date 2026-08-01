import type { Metadata } from "next";
import Link from "next/link";
import "../../opening-trainer/lib/chess-board/dist/styles/board.css";

export const metadata: Metadata = {
  title: "Chess App Test Console",
  description: "Internal testing UI for chess app",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif", margin: 0, padding: 16 }}>
        <nav style={{ marginBottom: 24, borderBottom: "1px solid #ccc", paddingBottom: 12 }}>
          <Link href="/" style={{ marginRight: 16 }}>Home</Link>
          <Link href="/import" style={{ marginRight: 16 }}>Import</Link>
          <Link href="/accounts" style={{ marginRight: 16 }}>Accounts</Link>
          <Link href="/games">Games</Link>
        </nav>
        <main>{children}</main>
      </body>
    </html>
  );
}
