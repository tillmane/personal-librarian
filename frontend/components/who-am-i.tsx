"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";

type Me = { user_id: string };

export function WhoAmI() {
  const { getToken, isSignedIn } = useAuth();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isSignedIn) return;
    let cancelled = false;
    (async () => {
      try {
        const data = await apiFetch<Me>("/me", await getToken());
        if (!cancelled) setMe(data);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [getToken, isSignedIn]);

  if (error) return <p className="text-sm text-red-600">Backend error: {error}</p>;
  if (!me) return <p className="text-sm text-muted-foreground">Checking the backend…</p>;
  return (
    <p className="text-sm">
      Backend verified your session. App user ID: <code className="font-mono">{me.user_id}</code>
    </p>
  );
}
