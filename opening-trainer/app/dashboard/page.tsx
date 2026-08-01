"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { StudyQueuePanel } from "@/components/StudyQueuePanel";
import {
  fetchDashboardStats,
  fetchProgress,
  fetchStats,
  updateDailyGoal,
  type DashboardStats,
  type ProgressRecord,
  type StatsResponse,
} from "@/lib/api";
import { getStoredProfile, type StoredProfile } from "@/lib/profile-auth";
import { useStudyClientId } from "@/lib/use-study-client-id";

export default function DashboardPage() {
  const clientId = useStudyClientId();
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [dash, setDash] = useState<DashboardStats | null>(null);
  const [progress, setProgress] = useState<ProgressRecord[] | null>(null);
  const [goalInput, setGoalInput] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [profile, setProfile] = useState<StoredProfile | null>(null);

  useEffect(() => {
    setProfile(getStoredProfile());
  }, []);

  useEffect(() => {
    if (!clientId) return;
    Promise.all([fetchStats(clientId), fetchProgress(clientId), fetchDashboardStats(clientId)])
      .then(([s, p, d]) => {
        setStats(s);
        setProgress(p);
        setDash(d);
        setGoalInput(String(d.daily_goal_plies));
      })
      .catch((e: unknown) => setErr(e instanceof Error ? e.message : "Failed to load"));
  }, [clientId]);

  const saveGoal = async () => {
    if (!clientId) return;
    const n = parseInt(goalInput, 10);
    if (!Number.isFinite(n) || n < 1) return;
    try {
      await updateDailyGoal(clientId, n);
      const d = await fetchDashboardStats(clientId);
      setDash(d);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Could not update goal");
    }
  };

  const weekMax = dash ? Math.max(1, ...dash.week.map((w) => w.plies)) : 1;

  return (
    <div className="trainer-animate-in mx-auto max-w-4xl px-4 py-10">
      <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
      <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
        {profile ? (
          <>
            Signed in as <strong>{profile.displayName}</strong> ·{" "}
          </>
        ) : null}
        Device id:{" "}
        <code className="trainer-code" suppressHydrationWarning>
          {clientId ? `${clientId.slice(0, 8)}…` : "…"}
        </code>
        {!profile ? (
          <>
            {" "}
            ·{" "}
            <Link href="/account" style={{ color: "var(--accent)" }}>
              Create account
            </Link>
          </>
        ) : null}
      </p>

      {err ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      {dash ? (
        <div className="mt-8 grid gap-6 lg:grid-cols-[auto_1fr]">
          <div className="trainer-card flex flex-col items-center p-6">
            <div
              className="relative flex h-28 w-28 items-center justify-center rounded-full"
              style={{
                background: `conic-gradient(var(--accent) ${dash.goal_progress_pct}%, var(--border) 0)`,
              }}
            >
              <div
                className="flex h-20 w-20 flex-col items-center justify-center rounded-full text-center"
                style={{ background: "var(--bg)" }}
              >
                <span className="text-xl font-bold tabular-nums">{dash.today_plies}</span>
                <span className="text-[10px] uppercase" style={{ color: "var(--text-muted)" }}>
                  / {dash.daily_goal_plies} plies
                </span>
              </div>
            </div>
            <p className="mt-3 text-sm font-medium">
              {dash.goal_met ? "Daily goal met!" : "Today's goal"}
            </p>
            <div className="mt-3 flex items-center gap-2">
              <input
                className="trainer-input w-16 py-1 text-center text-sm"
                value={goalInput}
                onChange={(e) => setGoalInput(e.target.value)}
              />
              <button type="button" className="trainer-btn trainer-btn--ghost text-xs" onClick={() => void saveGoal()}>
                Set goal
              </button>
            </div>
            <p className="mt-4 text-2xl font-bold tabular-nums">{dash.current_streak_days}</p>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              day streak
            </p>
          </div>

          <div className="trainer-card p-5">
            <h2 className="mb-4 text-sm font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              Last 7 days
            </h2>
            <div className="flex h-32 items-end justify-between gap-2">
              {dash.week.map((w) => (
                <div key={w.date} className="flex flex-1 flex-col items-center gap-1">
                  <div
                    className="w-full max-w-[40px] rounded-t transition-all"
                    style={{
                      height: `${Math.max(4, (w.plies / weekMax) * 100)}%`,
                      background: w.plies > 0 ? "var(--accent)" : "var(--border)",
                      minHeight: 4,
                    }}
                    title={`${w.plies} plies, ${w.lines_completed} lines`}
                  />
                  <span className="text-[10px] tabular-nums" style={{ color: "var(--text-muted)" }}>
                    {w.date.slice(5)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {stats ? (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {[
            ["Courses started", stats.courses_started],
            ["Lines studied", stats.lines_studied],
            ["Completions", stats.total_completions],
            ["Avg mastery", `${stats.average_mastery}%`],
            ["Weak moves due", stats.weak_moves_due ?? 0],
          ].map(([label, value]) => (
            <div key={label as string} className="trainer-card p-4">
              <p
                className="text-xs font-medium uppercase tracking-wide"
                style={{ color: "var(--text-muted)" }}
              >
                {label}
              </p>
              <p className="mt-1 text-2xl font-bold tabular-nums">{value}</p>
            </div>
          ))}
        </div>
      ) : (
        <p className="mt-8" style={{ color: "var(--text-muted)" }}>
          Loading stats…
        </p>
      )}

      <div className="mb-3 mt-10 flex flex-wrap items-end justify-between gap-2">
        <h2 className="text-lg font-semibold">Study queue</h2>
        <Link href="/insights" className="text-sm" style={{ color: "var(--accent)" }}>
          Full insights →
        </Link>
      </div>
      <StudyQueuePanel clientId={clientId} />

      <h2 className="mb-3 mt-10 text-lg font-semibold">Recent lines</h2>
      <ul className="space-y-2">
        {progress === null ? (
          <li style={{ color: "var(--text-muted)" }}>Loading…</li>
        ) : progress.length === 0 ? (
          <li className="trainer-card px-4 py-6 text-center" style={{ color: "var(--text-muted)" }}>
            No progress yet.{" "}
            <Link href="/" style={{ color: "var(--accent)" }}>
              Start a course
            </Link>
            .
          </li>
        ) : (
          progress.map((p) => (
            <li key={p.line_id}>
              <Link
                href={`/train/${p.line_id}`}
                className="trainer-variation-card flex items-center justify-between py-3"
              >
                <span>
                  <span className="font-semibold">{p.line_name}</span>
                  <span className="ml-2 text-sm" style={{ color: "var(--text-muted)" }}>
                    {p.course_title}
                  </span>
                </span>
                <span className="text-sm tabular-nums" style={{ color: "var(--accent)" }}>
                  {Math.round(p.mastery)}% mastery
                </span>
              </Link>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
