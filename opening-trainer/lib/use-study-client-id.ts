"use client";

import { useEffect, useState } from "react";
import { getStudyClientId } from "./profile-auth";

/** Client id from localStorage — null until after mount to avoid SSR hydration mismatch. */
export function useStudyClientId(): string | null {
  const [clientId, setClientId] = useState<string | null>(null);

  useEffect(() => {
    setClientId(getStudyClientId());
  }, []);

  return clientId;
}
