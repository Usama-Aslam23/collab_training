"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  linkPlatformAccount,
  listPlatformAccounts,
  lookupPlatformProfile,
  syncPlatformGames,
  unlinkPlatformAccount,
  errorMessage,
  type PlatformAccount,
  type SyncGamesOptions,
} from "@/lib/api";
import { useStudyClientId } from "@/lib/use-study-client-id";

type Provider = "lichess" | "chesscom";

const PROVIDER_LABEL: Record<Provider, string> = {
  lichess: "Lichess",
  chesscom: "Chess.com",
};

const TIME_CLASS_OPTIONS = [
  { id: "bullet", label: "Bullet" },
  { id: "blitz", label: "Blitz" },
  { id: "rapid", label: "Rapid" },
  { id: "daily", label: "Daily" },
] as const;

export function PlatformAccountsCard() {
  const clientId = useStudyClientId();
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [provider, setProvider] = useState<Provider>("chesscom");
  const [username, setUsername] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [maxGames, setMaxGames] = useState(20);
  const [timeClasses, setTimeClasses] = useState<string[]>(["blitz", "rapid", "daily"]);
  const [sinceDate, setSinceDate] = useState("");
  const [untilDate, setUntilDate] = useState("");
  const [incremental, setIncremental] = useState(false);
  const [analyzeAfterSync, setAnalyzeAfterSync] = useState(true);

  const syncOptions = (): SyncGamesOptions => ({
    max_games: maxGames,
    time_classes: timeClasses,
    since_date: sinceDate || null,
    until_date: untilDate || null,
    incremental,
    analyze_after_sync: analyzeAfterSync,
  });

  const load = useCallback(async () => {
    if (!clientId) return;
    try {
      setAccounts(await listPlatformAccounts(clientId));
    } catch {
      setAccounts([]);
    }
  }, [clientId]);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleTimeClass = (id: string) => {
    setTimeClasses((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  };

  const link = async () => {
    if (!clientId || !username.trim()) return;
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      await lookupPlatformProfile(provider, username.trim());
      await linkPlatformAccount(clientId, provider, username.trim());
      setUsername("");
      setMsg(`${PROVIDER_LABEL[provider]} account linked.`);
      await load();
    } catch (e: unknown) {
      setErr(errorMessage(e, "Could not link account"));
    } finally {
      setBusy(false);
    }
  };

  const sync = async (accountId: number) => {
    if (!clientId || timeClasses.length === 0) {
      setErr("Select at least one time class.");
      return;
    }
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const r = await syncPlatformGames(clientId, accountId, syncOptions());
      setMsg(
        `Synced: ${r.imported} new · ${r.cached} already cached · ${r.fetched} matched filters (${r.failed} failed).`,
      );
      await load();
    } catch (e: unknown) {
      setErr(errorMessage(e, "Sync failed"));
    } finally {
      setBusy(false);
    }
  };

  const unlink = async (accountId: number) => {
    if (!clientId) return;
    setBusy(true);
    setErr(null);
    try {
      await unlinkPlatformAccount(clientId, accountId);
      setMsg("Account unlinked.");
      await load();
    } catch (e: unknown) {
      setErr(errorMessage(e, "Could not unlink"));
    } finally {
      setBusy(false);
    }
  };

  if (!clientId) {
    return (
      <div className="trainer-card mt-6 p-5">
        <h2 className="font-semibold">Chess.com & Lichess</h2>
        <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>
          Loading…
        </p>
      </div>
    );
  }

  return (
    <div className="trainer-card mt-6 space-y-4 p-5">
      <div>
        <h2 className="font-semibold">Chess.com & Lichess</h2>
        <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
          Games are cached in the database after sync. Browse them on{" "}
          <Link href="/games" style={{ color: "var(--accent)" }}>
            Games
          </Link>
          .
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        <select
          className="trainer-input w-auto py-1"
          value={provider}
          onChange={(e) => setProvider(e.target.value as Provider)}
        >
          <option value="chesscom">Chess.com</option>
          <option value="lichess">Lichess</option>
        </select>
        <input
          className="trainer-input min-w-[140px] flex-1"
          placeholder="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <button
          type="button"
          className="trainer-btn trainer-btn--primary"
          disabled={busy || !username.trim()}
          onClick={() => void link()}
        >
          Link
        </button>
      </div>

      <div
        className="space-y-3 rounded-lg border p-3"
        style={{ borderColor: "var(--border)" }}
      >
        <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
          Sync options
        </p>
        <div className="flex flex-wrap gap-3">
          {TIME_CLASS_OPTIONS.map(({ id, label }) => (
            <label key={id} className="flex items-center gap-1.5 text-sm">
              <input
                type="checkbox"
                checked={timeClasses.includes(id)}
                onChange={() => toggleTimeClass(id)}
              />
              {label}
            </label>
          ))}
        </div>
        <div className="flex flex-wrap gap-3">
          <label className="text-sm">
            <span className="mr-2" style={{ color: "var(--text-muted)" }}>
              Max games
            </span>
            <input
              type="number"
              min={1}
              max={500}
              className="trainer-input w-20 py-1"
              value={maxGames}
              onChange={(e) => setMaxGames(parseInt(e.target.value, 10) || 20)}
            />
          </label>
          <label className="text-sm">
            <span className="mr-2" style={{ color: "var(--text-muted)" }}>
              From
            </span>
            <input
              type="date"
              className="trainer-input w-auto py-1"
              value={sinceDate}
              onChange={(e) => setSinceDate(e.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mr-2" style={{ color: "var(--text-muted)" }}>
              Until
            </span>
            <input
              type="date"
              className="trainer-input w-auto py-1"
              value={untilDate}
              onChange={(e) => setUntilDate(e.target.value)}
            />
          </label>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={incremental}
            onChange={(e) => setIncremental(e.target.checked)}
          />
          Only games since last sync
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={analyzeAfterSync}
            onChange={(e) => setAnalyzeAfterSync(e.target.checked)}
          />
          Run Stockfish on synced games after fetch (2 at a time)
        </label>
      </div>

      {accounts.length === 0 ? (
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          No linked accounts yet.
        </p>
      ) : (
        <ul className="space-y-2">
          {accounts.map((a) => (
            <li
              key={a.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2"
              style={{ borderColor: "var(--border)" }}
            >
              <span className="text-sm">
                <strong>{PROVIDER_LABEL[a.provider as Provider] ?? a.provider}</strong> · @
                {a.provider_username}
                <br />
                <span style={{ color: "var(--text-muted)" }}>
                  Last sync:{" "}
                  {a.last_synced_at ? new Date(a.last_synced_at).toLocaleString() : "never"}
                </span>
              </span>
              <span className="flex gap-2">
                <button
                  type="button"
                  className="trainer-btn trainer-btn--primary text-xs"
                  disabled={busy}
                  onClick={() => void sync(a.id)}
                >
                  Sync games
                </button>
                <button
                  type="button"
                  className="trainer-btn trainer-btn--ghost text-xs"
                  disabled={busy}
                  onClick={() => void unlink(a.id)}
                >
                  Unlink
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      {msg ? (
        <p className="text-sm" style={{ color: "var(--success)" }}>
          {msg}
        </p>
      ) : null}
      {err ? (
        <p className="text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}
    </div>
  );
}
