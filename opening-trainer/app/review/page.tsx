"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { fetchReviewDue, type ReviewItem } from "@/lib/api";
import { useStudyClientId } from "@/lib/use-study-client-id";

export default function ReviewPage() {
  const clientId = useStudyClientId();
  const [items, setItems] = useState<ReviewItem[] | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!clientId) return;
    fetchReviewDue(clientId)
      .then(setItems)
      .catch((e: unknown) => setErr(e instanceof Error ? e.message : "Failed to load"));
  }, [clientId]);

  return (
    <div className="trainer-animate-in mx-auto max-w-3xl px-4 py-10">
      <h1 className="text-2xl font-bold tracking-tight">Review queue</h1>
      <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
        Lines due for spaced repetition review.
      </p>

      {err ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      <ul className="mt-8 space-y-3">
        {items === null ? (
          <li style={{ color: "var(--text-muted)" }}>Loading…</li>
        ) : items.length === 0 ? (
          <li className="trainer-card px-4 py-8 text-center" style={{ color: "var(--text-muted)" }}>
            Nothing due — study more lines from{" "}
            <Link href="/" style={{ color: "var(--accent)" }}>
              Courses
            </Link>
            .
          </li>
        ) : (
          items.map((item) => (
            <li key={item.line_id}>
              <Link
                href={`/train/${item.line_id}?mode=review${
                  item.weak_step_index != null ? `&from=${item.weak_step_index}` : ""
                }`}
                className="trainer-card block px-4 py-3 transition-shadow hover:shadow-md"
                style={{
                  borderColor: "color-mix(in srgb, var(--warn) 35%, var(--border))",
                  background: "var(--warn-dim)",
                }}
              >
                <span className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    <span className="font-semibold">{item.line_name}</span>
                    <span className="ml-2 text-sm" style={{ color: "var(--text-muted)" }}>
                      {item.course_title}
                    </span>
                    {item.weak_step_index != null ? (
                      <span
                        className="ml-2 text-xs font-medium"
                        style={{ color: "var(--warn)" }}
                      >
                        from move {item.weak_step_index + 1}
                      </span>
                    ) : null}
                  </span>
                  <span className="text-sm font-medium tabular-nums" style={{ color: "var(--warn)" }}>
                    {Math.round(item.mastery)}% · review
                  </span>
                </span>
              </Link>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
