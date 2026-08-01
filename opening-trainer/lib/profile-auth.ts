import { getClientId } from "./client-id";

const TOKEN_KEY = "opening-trainer-profile-token";
const PRIMARY_CLIENT_KEY = "opening-trainer-primary-client";
const NAME_KEY = "opening-trainer-profile-name";

export type StoredProfile = {
  token: string;
  primaryClientId: string;
  displayName: string;
};

export function getStudyClientId(): string {
  if (typeof window === "undefined") return "server";
  const primary = localStorage.getItem(PRIMARY_CLIENT_KEY);
  if (primary) return primary;
  return getClientId();
}

export function getProfileToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredProfile(): StoredProfile | null {
  const token = getProfileToken();
  const primaryClientId = localStorage.getItem(PRIMARY_CLIENT_KEY);
  const displayName = localStorage.getItem(NAME_KEY);
  if (!token || !primaryClientId) return null;
  return {
    token,
    primaryClientId,
    displayName: displayName ?? "Student",
  };
}

export function saveProfile(profile: {
  token: string;
  primary_client_id: string;
  display_name: string;
}) {
  localStorage.setItem(TOKEN_KEY, profile.token);
  localStorage.setItem(PRIMARY_CLIENT_KEY, profile.primary_client_id);
  localStorage.setItem(NAME_KEY, profile.display_name);
}

export function clearProfile() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(PRIMARY_CLIENT_KEY);
  localStorage.removeItem(NAME_KEY);
}
