"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { coursePgnExportUrl, fetchCourseDetail, type CourseDetail, type LineSummary } from "@/lib/api";

const DEPTH_OPTIONS = [
  { label: "Full line", value: "" },
  { label: "8 plies", value: "8" },
  { label: "12 plies", value: "12" },
  { label: "16 plies", value: "16" },
];

function trainQuery(ln: LineSummary, mode: string, depth: string) {
  const params = new URLSearchParams({ mode });
  const d = depth || (ln.default_learn_depth ? String(ln.default_learn_depth) : "");
  if (d) params.set("depth", d);
  return `/train/${ln.id}?${params.toString()}`;
}

function groupByChapter(lines: LineSummary[]): { chapter: string; lines: LineSummary[] }[] {
  const map = new Map<string, LineSummary[]>();
  for (const ln of lines) {
    const ch = ln.chapter?.trim() || "Main lines";
    if (!map.has(ch)) map.set(ch, []);
    map.get(ch)!.push(ln);
  }
  return [...map.entries()].map(([chapter, chapterLines]) => ({
    chapter,
    lines: chapterLines.sort((a, b) => a.sort_order - b.sort_order),
  }));
}

export default function CoursePage({ params }: { params: Promise<{ courseId: string }> }) {
  const [courseId, setCourseId] = useState<string | null>(null);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [depth, setDepth] = useState("");

  useEffect(() => {
    void params.then((p) => setCourseId(p.courseId));
  }, [params]);

  useEffect(() => {
    if (!courseId) return;
    fetchCourseDetail(courseId)
      .then(setCourse)
      .catch((e: unknown) => setErr(e instanceof Error ? e.message : "Failed to load"));
  }, [courseId]);

  const chapters = useMemo(() => (course ? groupByChapter(course.lines) : []), [course]);

  if (err) {
    return (
      <p className="px-4 py-8" style={{ color: "var(--danger)" }}>
        {err}
      </p>
    );
  }
  if (!course) {
    return (
      <p className="px-4 py-8" style={{ color: "var(--text-muted)" }}>
        Loading…
      </p>
    );
  }

  return (
    <div className="trainer-animate-in mx-auto max-w-3xl px-4 py-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/" className="text-sm font-medium hover:underline" style={{ color: "var(--accent)" }}>
            ← Courses
          </Link>
          <h1 className="mt-2 text-2xl font-bold tracking-tight">{course.title}</h1>
          <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
            {course.description}
          </p>
          <p className="mt-2 text-sm capitalize" style={{ color: "var(--text-muted)" }}>
            Play as {course.side} · {course.difficulty}
          </p>
        </div>
        <a
          href={coursePgnExportUrl(course.id)}
          download={`${course.id}.pgn`}
          className="trainer-btn trainer-btn--ghost"
        >
          Export PGN
        </a>
      </div>

      <div className="trainer-card mt-6 flex flex-wrap items-center gap-3 px-4 py-3">
        <span className="text-sm font-medium">Learn depth</span>
        <select
          value={depth}
          onChange={(e) => setDepth(e.target.value)}
          className="trainer-input w-auto min-w-[140px] py-1.5"
        >
          {DEPTH_OPTIONS.map((o) => (
            <option key={o.label} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          Limits how many plies you study per session (Chessable-style shallow learn).
        </span>
      </div>

      {chapters.map(({ chapter, lines }) => (
        <section key={chapter} className="mt-8">
          <h2 className="mb-3 text-lg font-semibold">{chapter}</h2>
          <ul className="space-y-3">
            {lines.map((ln) => (
              <li key={ln.id} className="trainer-variation-card">
                <p className="font-semibold">{ln.name}</p>
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                  {ln.move_count} plies
                  {ln.default_learn_depth ? ` · default depth ${ln.default_learn_depth}` : ""}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Link href={trainQuery(ln, "learn", depth)} className="trainer-btn trainer-btn--primary">
                    Learn
                  </Link>
                  <Link href={trainQuery(ln, "review", depth)} className="trainer-btn trainer-btn--ghost">
                    Review
                  </Link>
                  <Link href={trainQuery(ln, "read", depth)} className="trainer-btn trainer-btn--ghost">
                    Read
                  </Link>
                  <Link href={trainQuery(ln, "practice", depth)} className="trainer-btn trainer-btn--ghost">
                    Practice
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
