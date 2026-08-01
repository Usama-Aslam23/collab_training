"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  linkConnectedAccount,
  listConnectedAccounts,
  lookupExternalProfile,
  syncConnectedAccountGames,
  unlinkConnectedAccount,
} from "@/lib/api";
import type { ConnectedAccount, ExternalProfile } from "@/lib/types";

type Provider = "lichess" | "chesscom";

export default function AccountsPage() {
  const [userId, setUserId] = useState("1");
  const [provider, setProvider] = useState<Provider>("lichess");
  const [username, setUsername] = useState("");
  const [accounts, setAccounts] = useState<ConnectedAccount[]>([]);
  const [preview, setPreview] = useState<ExternalProfile | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const uid = parseInt(userId, 10);

  const loadAccounts = useCallback(async () => {
    if (!Number.isFinite(uid) || uid < 1) return;
    const rows = await listConnectedAccounts(uid);
    setAccounts(rows);
  }, [uid]);

  useEffect(() => {
    void loadAccounts().catch(() => setAccounts([]));
  }, [loadAccounts]);

  async function handleLookup() {
    setErr(null);
    setMsg(null);
    setPreview(null);
    if (!username.trim()) {
      setErr("Enter a username to look up.");
      return;
    }
    setBusy(true);
    try {
      const profile = await lookupExternalProfile(provider, username.trim());
      setPreview(profile);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleLink() {
    setErr(null);
    setMsg(null);
    if (!Number.isFinite(uid) || uid < 1) {
      setErr("Enter a valid user_id.");
      return;
    }
    if (!username.trim()) {
      setErr("Enter a username.");
      return;
    }
    setBusy(true);
    try {
      await linkConnectedAccount(uid, provider, username.trim());
      setMsg(`Linked ${provider} account @${username.trim()}`);
      setPreview(null);
      setUsername("");
      await loadAccounts();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleSync(accountId: number) {
    setErr(null);
    setMsg(null);
    if (!Number.isFinite(uid) || uid < 1) return;
    setBusy(true);
    try {
      const result = await syncConnectedAccountGames(uid, accountId, 20);
      setMsg(
        `Sync done: fetched ${result.fetched}, imported ${result.imported}, skipped ${result.skipped}, failed ${result.failed}`,
      );
      await loadAccounts();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleUnlink(accountId: number) {
    setErr(null);
    setMsg(null);
    if (!Number.isFinite(uid) || uid < 1) return;
    setBusy(true);
    try {
      await unlinkConnectedAccount(uid, accountId);
      setMsg("Account unlinked.");
      await loadAccounts();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ maxWidth: 720 }}>
      <h1 style={{ marginBottom: 8 }}>Connected accounts</h1>
      <p style={{ color: "#555", marginBottom: 24 }}>
        Link your Lichess or Chess.com username to import recent games into the app.
        Public APIs only — no OAuth required for basic game fetch.
      </p>

      <div style={{ marginBottom: 20 }}>
        <label htmlFor="user_id" style={{ display: "block", marginBottom: 4 }}>
          user_id
        </label>
        <input
          id="user_id"
          type="number"
          min={1}
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          style={{ width: 120, padding: 8 }}
        />
      </div>

      <div
        style={{
          padding: 16,
          border: "1px solid #ddd",
          borderRadius: 8,
          marginBottom: 24,
        }}
      >
        <h2 style={{ fontSize: 16, marginTop: 0 }}>Link a profile</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginBottom: 12 }}>
          <select
            value={provider}
            onChange={(e) => setProvider(e.target.value as Provider)}
            style={{ padding: 8 }}
          >
            <option value="lichess">Lichess</option>
            <option value="chesscom">Chess.com</option>
          </select>
          <input
            placeholder="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            style={{ flex: 1, minWidth: 160, padding: 8 }}
          />
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" onClick={() => void handleLookup()} disabled={busy} style={{ padding: "8px 14px" }}>
            Look up
          </button>
          <button type="button" onClick={() => void handleLink()} disabled={busy} style={{ padding: "8px 14px" }}>
            Link account
          </button>
        </div>
        {preview ? (
          <div style={{ marginTop: 12, fontSize: 14 }}>
            <strong>@{preview.username}</strong>
            {preview.title ? ` (${preview.title})` : ""}
            {preview.rating != null ? ` · ${preview.rating}` : ""}
            <br />
            <a href={preview.profile_url} target="_blank" rel="noreferrer">
              {preview.profile_url}
            </a>
          </div>
        ) : null}
      </div>

      <h2 style={{ fontSize: 16 }}>Linked accounts</h2>
      {accounts.length === 0 ? (
        <p style={{ color: "#666" }}>No linked accounts yet.</p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0 }}>
          {accounts.map((a) => (
            <li
              key={a.id}
              style={{
                border: "1px solid #eee",
                borderRadius: 8,
                padding: 12,
                marginBottom: 8,
              }}
            >
              <strong>{a.provider}</strong> · @{a.provider_username}
              <br />
              <span style={{ fontSize: 13, color: "#666" }}>
                Last sync:{" "}
                {a.last_synced_at ? new Date(a.last_synced_at).toLocaleString() : "never"}
              </span>
              <div style={{ marginTop: 8, display: "flex", gap: 8 }}>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleSync(a.id)}
                  style={{ padding: "6px 12px" }}
                >
                  Sync games (20)
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleUnlink(a.id)}
                  style={{ padding: "6px 12px" }}
                >
                  Unlink
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {msg ? (
        <p style={{ marginTop: 16, padding: 12, background: "#e8f5e9", borderRadius: 4 }}>{msg}</p>
      ) : null}
      {err ? (
        <p style={{ marginTop: 16, padding: 12, background: "#ffebee", borderRadius: 4 }}>{err}</p>
      ) : null}

      <p style={{ marginTop: 24 }}>
        <Link href="/games">View imported games →</Link>
      </p>
    </div>
  );
}
