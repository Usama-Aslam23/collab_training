"use client";

import { useState } from "react";
import { importPGN } from "@/lib/api";

type Status = "idle" | "loading" | "success" | "error";

export default function ImportPage() {
  const [userId, setUserId] = useState("");
  const [pgn, setPgn] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [response, setResponse] = useState<Record<string, unknown> | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const uid = parseInt(userId, 10);
    if (Number.isNaN(uid) || uid < 1) {
      setErrorMessage("Please enter a valid user_id (positive number).");
      setStatus("error");
      return;
    }
    if (!pgn.trim()) {
      setErrorMessage("Please paste PGN content.");
      setStatus("error");
      return;
    }
    setStatus("loading");
    setErrorMessage(null);
    setResponse(null);
    try {
      const result = await importPGN({
        user_id: uid,
        source: "pgn_upload",
        pgn: pgn.trim(),
      });
      setResponse(result as Record<string, unknown>);
      setStatus("success");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
      setStatus("error");
    }
  }

  return (
    <div>
      <h1 style={{ marginBottom: 24 }}>Import PGN</h1>
      <form onSubmit={handleSubmit} style={{ maxWidth: 640 }}>
        <div style={{ marginBottom: 16 }}>
          <label htmlFor="user_id" style={{ display: "block", marginBottom: 4 }}>
            user_id
          </label>
          <input
            id="user_id"
            type="number"
            min={1}
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            placeholder="e.g. 1"
            style={{ width: "100%", padding: 8, boxSizing: "border-box" }}
          />
        </div>
        <div style={{ marginBottom: 16 }}>
          <label htmlFor="pgn" style={{ display: "block", marginBottom: 4 }}>
            PGN
          </label>
          <textarea
            id="pgn"
            rows={12}
            value={pgn}
            onChange={(e) => setPgn(e.target.value)}
            placeholder="Paste PGN here..."
            style={{ width: "100%", padding: 8, boxSizing: "border-box", fontFamily: "monospace" }}
          />
        </div>
        <button
          type="submit"
          disabled={status === "loading"}
          style={{ padding: "8px 16px", cursor: status === "loading" ? "not-allowed" : "pointer" }}
        >
          {status === "loading" ? "Importing…" : "Import"}
        </button>
      </form>

      {status === "success" && response && (
        <div style={{ marginTop: 24, padding: 16, background: "#e8f5e9", borderRadius: 4 }}>
          <strong>Success</strong>
          <pre style={{ marginTop: 8, overflow: "auto", fontSize: 13 }}>
            {JSON.stringify(response, null, 2)}
          </pre>
        </div>
      )}

      {status === "error" && errorMessage && (
        <div style={{ marginTop: 24, padding: 16, background: "#ffebee", borderRadius: 4 }}>
          <strong>Error</strong>
          <p style={{ marginTop: 8 }}>{errorMessage}</p>
        </div>
      )}
    </div>
  );
}
