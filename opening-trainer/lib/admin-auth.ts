const KEY = "opening-trainer-admin-key";

export function getAdminKey(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(KEY);
}

export function setAdminKey(key: string) {
  localStorage.setItem(KEY, key);
}

export function clearAdminKey() {
  localStorage.removeItem(KEY);
}
