"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { tagMistakes } from "@/lib/api";

interface TagMistakesButtonProps {
  gameId: number;
}

export default function TagMistakesButton({ gameId }: TagMistakesButtonProps) {
  const router = useRouter();
  const [status, setStatus] = useState<"idle" | "loading" | "done" | "error">("idle");
  const [message, setMessage] = useState<string>("");

  async function handleClick() {
    setStatus("loading");
    setMessage("");
    try {
      const result = await tagMistakes(gameId);
      setMessage(
        `Done: ${result.tags_created} created, ${result.tags_skipped} skipped`
      );
      setStatus("done");
      router.refresh();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
      setStatus("error");
    }
  }

  return (
    <div style={{ marginTop: 8 }}>
      <button
        type="button"
        onClick={handleClick}
        disabled={status === "loading"}
        style={{
          padding: "6px 12px",
          border: "1px solid #ccc",
          borderRadius: 4,
          background: "#fff",
          cursor: status === "loading" ? "not-allowed" : "pointer",
          fontSize: 13,
        }}
      >
        {status === "loading" ? "Tagging…" : "Tag mistakes"}
      </button>
      {message && (
        <span
          style={{
            marginLeft: 12,
            fontSize: 12,
            color: status === "error" ? "#c62828" : "#666",
          }}
        >
          {message}
        </span>
      )}
    </div>
  );
}
