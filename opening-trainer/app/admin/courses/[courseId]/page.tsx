"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  adminCreateLine,
  adminDeleteLine,
  adminFetchCourse,
  adminFetchLine,
  adminImportPgn,
  adminUpdateCourse,
  adminUpdateLine,
  adminValidateMoves,
  type CourseDetail,
  type LineDetail,
  type LineStep,
} from "@/lib/api";
import { getAdminKey } from "@/lib/admin-auth";

export default function AdminCoursePage({ params }: { params: Promise<{ courseId: string }> }) {
  const [courseId, setCourseId] = useState<string | null>(null);
  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [editingLine, setEditingLine] = useState<LineDetail | null>(null);
  const [lineName, setLineName] = useState("");
  const [lineChapter, setLineChapter] = useState("");
  const [learnDepth, setLearnDepth] = useState("");
  const [movesText, setMovesText] = useState("");
  const [stepsJson, setStepsJson] = useState("");
  const [pgn, setPgn] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    void params.then((p) => setCourseId(p.courseId));
  }, [params]);

  const load = useCallback(() => {
    if (!courseId || !getAdminKey()) return;
    adminFetchCourse(courseId)
      .then(setCourse)
      .catch((e: unknown) => setErr(e instanceof Error ? e.message : "Failed"));
  }, [courseId]);

  useEffect(() => {
    load();
  }, [load]);

  const parseMoves = () =>
    movesText
      .split(/[\s,]+/)
      .map((m) => m.trim())
      .filter(Boolean);

  const parseStepsJson = (): LineStep[] | null => {
    if (!stepsJson.trim()) return null;
    const raw = JSON.parse(stepsJson) as LineStep[];
    if (!Array.isArray(raw)) throw new Error("Steps must be a JSON array");
    return raw;
  };

  const saveLine = async () => {
    try {
      const depth = learnDepth.trim() ? Number.parseInt(learnDepth, 10) : null;
      let payload: {
        name: string;
        moves_san?: string[];
        steps?: LineStep[];
        chapter?: string;
        default_learn_depth?: number | null;
      };
      const steps = parseStepsJson();
      if (steps) {
        const v = await adminValidateMoves({ steps });
        if (!v.valid) {
          setMsg(v.error ?? "Invalid steps");
          return;
        }
        payload = {
          name: lineName || "New line",
          steps,
          chapter: lineChapter,
          default_learn_depth: Number.isFinite(depth) ? depth : null,
        };
      } else {
        const moves = parseMoves();
        const v = await adminValidateMoves({ moves_san: moves });
        if (!v.valid) {
          setMsg(v.error ?? "Invalid moves");
          return;
        }
        payload = {
          name: lineName || "New line",
          moves_san: moves,
          chapter: lineChapter,
          default_learn_depth: Number.isFinite(depth) ? depth : null,
        };
      }
      if (editingLine) {
        await adminUpdateLine(editingLine.id, payload);
        setMsg("Line updated");
      } else if (courseId) {
        await adminCreateLine({ course_id: courseId, ...payload });
        setMsg("Line created");
      }
      setLineName("");
      setLineChapter("");
      setLearnDepth("");
      setMovesText("");
      setStepsJson("");
      setEditingLine(null);
      load();
    } catch (e: unknown) {
      setMsg(e instanceof Error ? e.message : "Save failed");
    }
  };

  const importPgn = async () => {
    const res = await adminImportPgn(pgn);
    setMovesText(res.moves_san.join(" "));
    setStepsJson(JSON.stringify(res.steps, null, 2));
    setMsg(`Imported ${res.move_count} moves from PGN`);
  };

  const startEdit = async (lineId: string) => {
    const ln = await adminFetchLine(lineId);
    setEditingLine(ln);
    setLineName(ln.name);
    setLineChapter(ln.chapter ?? "");
    setLearnDepth(ln.default_learn_depth ? String(ln.default_learn_depth) : "");
    setMovesText(ln.moves_san.join(" "));
    setStepsJson(JSON.stringify(ln.steps, null, 2));
  };

  if (!getAdminKey()) {
    return (
      <p className="px-4 py-8">
        <Link href="/admin" className="underline">
          Sign in to admin
        </Link>
      </p>
    );
  }

  if (err) return <p className="px-4 py-8 text-red-600">{err}</p>;
  if (!course) return <p className="px-4 py-8 text-zinc-500">Loading…</p>;

  return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      <Link href="/admin" className="text-sm underline">
        Admin
      </Link>
      <h1 className="mt-2 text-2xl font-semibold">{course.title}</h1>
      <p className="text-sm text-zinc-500">ID: {course.id}</p>

      <div className="mt-6 space-y-3 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
        <label className="block text-sm">
          Title
          <input
            defaultValue={course.title}
            onBlur={(e) =>
              void adminUpdateCourse(course.id, { title: e.target.value }).then(load)
            }
            className="mt-1 w-full rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700 dark:bg-zinc-900"
          />
        </label>
        <label className="block text-sm">
          Description
          <textarea
            defaultValue={course.description}
            rows={2}
            onBlur={(e) =>
              void adminUpdateCourse(course.id, { description: e.target.value }).then(load)
            }
            className="mt-1 w-full rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700 dark:bg-zinc-900"
          />
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            defaultChecked
            onChange={(e) =>
              void adminUpdateCourse(course.id, { published: e.target.checked }).then(load)
            }
          />
          Published
        </label>
      </div>

      <h2 className="mb-2 mt-10 text-lg font-medium">Lines</h2>
      <ul className="mb-8 space-y-2">
        {course.lines.map((ln) => (
          <li
            key={ln.id}
            className="flex items-center justify-between rounded-lg border border-zinc-200 px-3 py-2 dark:border-zinc-800"
          >
            <span>
              {ln.name} <span className="text-sm text-zinc-500">({ln.move_count} plies)</span>
            </span>
            <div className="flex gap-2">
              <button type="button" onClick={() => void startEdit(ln.id)} className="text-sm underline">
                Edit
              </button>
              <button
                type="button"
                onClick={() => void adminDeleteLine(ln.id).then(load)}
                className="text-sm text-red-600"
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>

      <div className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
        <h3 className="font-medium">{editingLine ? "Edit line" : "Add line"}</h3>
        <input
          value={lineName}
          onChange={(e) => setLineName(e.target.value)}
          placeholder="Line name"
          className="mt-3 w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
        />
        <div className="mt-2 flex flex-wrap gap-3">
          <input
            value={lineChapter}
            onChange={(e) => setLineChapter(e.target.value)}
            placeholder="Chapter (e.g. vs 1.e4)"
            className="min-w-[200px] flex-1 rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
          />
          <input
            value={learnDepth}
            onChange={(e) => setLearnDepth(e.target.value)}
            placeholder="Default learn depth (plies)"
            type="number"
            min={1}
            className="w-40 rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-900"
          />
        </div>
        <textarea
          value={movesText}
          onChange={(e) => setMovesText(e.target.value)}
          placeholder="Quick entry: e4 e5 Nf3 Nc6 (or use Steps JSON below)"
          rows={3}
          className="mt-2 w-full rounded-lg border border-zinc-300 px-3 py-2 font-mono text-sm dark:border-zinc-700 dark:bg-zinc-900"
        />
        <textarea
          value={stepsJson}
          onChange={(e) => setStepsJson(e.target.value)}
          placeholder='Steps JSON: [{"moves":["e4"],"comment":"Space","arrows":[]},{"moves":["Nf3","Bc4"],"comment":"Two options"}]'
          rows={8}
          className="mt-2 w-full rounded-lg border border-zinc-300 px-3 py-2 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-900"
        />
        <p className="mt-1 text-xs text-zinc-500">
          Branching: multiple SAN in <code className="rounded bg-zinc-100 px-1 dark:bg-zinc-800">moves</code>.
          Arrows: <code className="rounded bg-zinc-100 px-1 dark:bg-zinc-800">{`{"from":"e2","to":"e4","color":"green"}`}</code>
        </p>
        <textarea
          value={pgn}
          onChange={(e) => setPgn(e.target.value)}
          placeholder="Or paste PGN here…"
          rows={4}
          className="mt-2 w-full rounded-lg border border-zinc-300 px-3 py-2 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-900"
        />
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void saveLine()}
            className="rounded-lg bg-zinc-900 px-4 py-2 text-sm text-white dark:bg-zinc-100 dark:text-zinc-900"
          >
            Save line
          </button>
          <button
            type="button"
            onClick={() => void importPgn()}
            className="rounded-lg border border-zinc-300 px-4 py-2 text-sm dark:border-zinc-700"
          >
            Import PGN
          </button>
          {editingLine ? (
            <button
              type="button"
              onClick={() => {
                setEditingLine(null);
                setLineName("");
                setMovesText("");
                setStepsJson("");
              }}
              className="text-sm underline"
            >
              Cancel edit
            </button>
          ) : null}
        </div>
        {msg ? <p className="mt-2 text-sm text-emerald-700 dark:text-emerald-400">{msg}</p> : null}
      </div>
    </div>
  );
}
