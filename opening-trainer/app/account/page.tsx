"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getClientId } from "@/lib/client-id";
import { loginProfile, registerProfile } from "@/lib/api";
import { PlatformAccountsCard } from "@/components/PlatformAccountsCard";
import {
  clearProfile,
  getStoredProfile,
  saveProfile,
  type StoredProfile,
} from "@/lib/profile-auth";

export default function AccountPage() {
  const [profile, setProfile] = useState<StoredProfile | null>(null);
  const [name, setName] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setProfile(getStoredProfile());
  }, []);

  const register = async () => {
    setErr(null);
    setMsg(null);
    try {
      const res = await registerProfile(name || "Student", getClientId());
      saveProfile(res);
      setProfile(getStoredProfile());
      setMsg("Account created. Save your token — it syncs progress across devices.");
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Registration failed");
    }
  };

  const login = async () => {
    setErr(null);
    setMsg(null);
    try {
      const res = await loginProfile(tokenInput.trim(), getClientId());
      saveProfile(res);
      setProfile(getStoredProfile());
      setMsg("Signed in. Progress merged to this account.");
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Login failed");
    }
  };

  const logout = () => {
    clearProfile();
    setProfile(null);
    setMsg("Signed out. Local progress on this device is unchanged.");
  };

  return (
    <div className="trainer-animate-in mx-auto max-w-lg px-4 py-10">
      <Link href="/dashboard" className="text-sm font-medium hover:underline" style={{ color: "var(--accent)" }}>
        ← Dashboard
      </Link>
      <h1 className="mt-2 text-2xl font-bold">Study account</h1>
      <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
        Sync progress across browsers with a profile token (no password).
      </p>

      {profile ? (
        <div className="trainer-card mt-6 space-y-4 p-5">
          <p>
            Signed in as <strong>{profile.displayName}</strong>
          </p>
          <p className="text-xs break-all" style={{ color: "var(--text-muted)" }}>
            Token: <code className="trainer-code">{profile.token}</code>
          </p>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            Copy this token to sign in on another device.
          </p>
          <button type="button" className="trainer-btn trainer-btn--ghost" onClick={logout}>
            Sign out
          </button>
        </div>
      ) : (
        <>
          <div className="trainer-card mt-6 space-y-3 p-5">
            <h2 className="font-semibold">Create account</h2>
            <input
              className="trainer-input"
              placeholder="Display name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <button type="button" className="trainer-btn trainer-btn--primary w-full" onClick={() => void register()}>
              Register
            </button>
          </div>

          <div className="trainer-card mt-4 space-y-3 p-5">
            <h2 className="font-semibold">Sign in with token</h2>
            <input
              className="trainer-input font-mono text-xs"
              placeholder="Paste your profile token"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
            />
            <button type="button" className="trainer-btn trainer-btn--ghost w-full" onClick={() => void login()}>
              Sign in
            </button>
          </div>
        </>
      )}

      {msg ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--success)" }}>
          {msg}
        </p>
      ) : null}
      {err ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      <PlatformAccountsCard />
    </div>
  );
}
