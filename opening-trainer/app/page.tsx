"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchCourses, type CourseSummary } from "@/lib/api";

const DIFFICULTIES = ["all", "beginner", "intermediate", "advanced"] as const;

export default function Home() {
  const [courses, setCourses] = useState<CourseSummary[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const [difficulty, setDifficulty] = useState<string>("all");

  const load = useCallback(() => {
    setErr(null);
    fetchCourses(q || undefined, tag || undefined)
      .then(setCourses)
      .catch((e: unknown) => setErr(e instanceof Error ? e.message : "Failed to load"));
  }, [q, tag]);

  useEffect(() => {
    const t = setTimeout(load, 200);
    return () => clearTimeout(t);
  }, [load]);

  const allTags = useMemo(() => {
    if (!courses) return [];
    const s = new Set<string>();
    courses.forEach((c) => c.tags.forEach((t) => s.add(t)));
    return [...s].sort();
  }, [courses]);

  const filtered = useMemo(() => {
    if (!courses || difficulty === "all") return courses;
    return courses.filter((c) => c.difficulty === difficulty);
  }, [courses, difficulty]);

  return (
    <div className="trainer-animate-in mx-auto max-w-4xl px-4 py-10">
      <header className="mb-8 space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Opening repertoire</h1>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          Study lines with spaced repetition, hints, and progress tracking. Manage content in{" "}
          <Link href="/admin" className="font-medium" style={{ color: "var(--accent)" }}>
            Admin
          </Link>
          .
        </p>
      </header>

      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
        <input
          type="search"
          placeholder="Search courses…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className="trainer-card min-w-[200px] flex-1 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[var(--accent)]"
        />
        <select
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          className="trainer-card px-3 py-2 text-sm"
        >
          <option value="">All tags</option>
          {allTags.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <select
          value={difficulty}
          onChange={(e) => setDifficulty(e.target.value)}
          className="trainer-card px-3 py-2 text-sm"
        >
          {DIFFICULTIES.map((d) => (
            <option key={d} value={d}>
              {d === "all" ? "All levels" : d}
            </option>
          ))}
        </select>
      </div>

      {err ? (
        <p
          className="trainer-card mb-4 border-l-4 px-4 py-3 text-sm"
          style={{ borderColor: "var(--warn)", color: "var(--warn)" }}
        >
          {err}. Start the platform API with{" "}
          <code className="text-xs">cd platform && ./scripts/run-api.sh</code>, then restart{" "}
          <code className="text-xs">npm run dev</code>.
        </p>
      ) : null}

      <ul className="flex flex-col gap-3">
        {filtered === null ? (
          <li className="trainer-card px-4 py-8 text-center" style={{ color: "var(--text-muted)" }}>
            Loading…
          </li>
        ) : filtered.length === 0 ? (
          <li className="trainer-card px-4 py-8 text-center" style={{ color: "var(--text-muted)" }}>
            No courses match.
          </li>
        ) : (
          filtered.map((c) => (
            <li key={c.id}>
              <Link
                href={`/course/${c.id}`}
                className="trainer-card flex flex-col gap-2 px-4 py-4 transition-all hover:ring-2 hover:ring-[var(--accent)]/40 sm:flex-row sm:items-center sm:justify-between"
              >
                <div>
                  <p className="font-semibold">{c.title}</p>
                  <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                    {c.description}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {c.tags.map((t) => (
                      <span
                        key={t}
                        className="rounded-full px-2 py-0.5 text-xs"
                        style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}
                      >
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
                <div
                  className="flex shrink-0 flex-wrap gap-3 text-sm tabular-nums"
                  style={{ color: "var(--text-muted)" }}
                >
                  <span className="capitalize">{c.side}</span>
                  <span>{c.line_count} lines</span>
                  <span>{c.total_moves} plies</span>
                  <span className="capitalize">{c.difficulty}</span>
                </div>
              </Link>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
