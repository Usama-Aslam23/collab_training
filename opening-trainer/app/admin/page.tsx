"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  adminCreateCourse,
  adminFetchCourses,
  adminSeed,
  type CourseSummary,
} from "@/lib/api";
import { clearAdminKey, getAdminKey, setAdminKey } from "@/lib/admin-auth";

export default function AdminPage() {
  const router = useRouter();
  const [keyInput, setKeyInput] = useState("");
  const [authed, setAuthed] = useState(false);
  const [courses, setCourses] = useState<CourseSummary[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [side, setSide] = useState("white");

  const load = () => {
    adminFetchCourses()
      .then((c) => {
        setCourses(c);
        setAuthed(true);
        setErr(null);
      })
      .catch((e: unknown) => {
        setAuthed(false);
        setErr(e instanceof Error ? e.message : "Auth failed");
      });
  };

  useEffect(() => {
    if (getAdminKey()) load();
  }, []);

  const login = () => {
    setAdminKey(keyInput.trim());
    load();
  };

  const logout = () => {
    clearAdminKey();
    setAuthed(false);
    setCourses(null);
  };

  const createCourse = async () => {
    if (!title.trim()) return;
    const c = await adminCreateCourse({ title: title.trim(), side });
    setTitle("");
    router.push(`/admin/courses/${c.id}`);
  };

  if (!authed) {
    return (
      <div className="mx-auto max-w-md px-4 py-16">
        <h1 className="text-2xl font-semibold">Admin</h1>
        <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">
          Enter your admin API key (default local:{" "}
          <code className="rounded bg-zinc-100 px-1 dark:bg-zinc-800">dev-admin-change-me</code>
          ). Set <code className="rounded bg-zinc-100 px-1 dark:bg-zinc-800">ADMIN_API_KEY</code>{" "}
          on the server.
        </p>
        <input
          type="password"
          value={keyInput}
          onChange={(e) => setKeyInput(e.target.value)}
          placeholder="X-Admin-Key"
          className="mt-4 w-full rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700 dark:bg-zinc-900"
        />
        {err ? <p className="mt-2 text-sm text-red-600">{err}</p> : null}
        <button
          type="button"
          onClick={login}
          className="mt-4 w-full rounded-lg bg-zinc-900 py-2 text-white dark:bg-zinc-100 dark:text-zinc-900"
        >
          Sign in
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Admin</h1>
        <button type="button" onClick={logout} className="text-sm underline">
          Sign out
        </button>
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void adminSeed().then(load)}
          className="rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700"
        >
          Seed from JSON
        </button>
      </div>

      <div className="mt-8 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
        <h2 className="font-medium">New course</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Course title"
            className="min-w-[200px] flex-1 rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
          />
          <select
            value={side}
            onChange={(e) => setSide(e.target.value)}
            className="rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
          >
            <option value="white">White</option>
            <option value="black">Black</option>
          </select>
          <button
            type="button"
            onClick={() => void createCourse()}
            className="rounded-lg bg-zinc-900 px-4 py-2 text-sm text-white dark:bg-zinc-100 dark:text-zinc-900"
          >
            Create
          </button>
        </div>
      </div>

      <h2 className="mb-3 mt-10 text-lg font-medium">Courses</h2>
      <ul className="divide-y divide-zinc-200 rounded-xl border border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
        {(courses ?? []).map((c) => (
          <li key={c.id}>
            <Link
              href={`/admin/courses/${c.id}`}
              className="flex items-center justify-between px-4 py-3 hover:bg-zinc-50 dark:hover:bg-zinc-900/50"
            >
              <span>
                {c.title}
                {!c.line_count ? (
                  <span className="ml-2 text-xs text-amber-600">no lines</span>
                ) : null}
              </span>
              <span className="text-sm text-zinc-500">{c.line_count} lines</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
