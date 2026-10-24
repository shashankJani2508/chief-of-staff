"use client";
/** Sign in with Google (all scopes on one consent screen). Dev mode button only when the API allows it. */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, errorText } from "@/lib/api";
import type { Me } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<Me>("/api/auth/me")
      .then((m) => (m.signed_in ? router.replace("/today") : setMe(m)))
      .catch((e) => setError(errorText(e)));
  }, [router]);

  return (
    <main className="pt-safe mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-4 px-6">
      <h1 className="text-xl font-semibold tracking-tight">Chief of Staff</h1>
      <p className="text-sm text-muted">Private. Only Shashank can sign in.</p>
      {me?.google_configured === false ? (
        <p className="rounded-[var(--radius-md)] border border-line px-4 py-3 text-sm text-muted">
          Google sign-in is not set up yet (see docs/GOOGLE_SETUP.md).
          {me.dev_login_available && " Use dev mode below to try the app."}
        </p>
      ) : (
        <a
          href="/api/auth/login"
          className="flex min-h-12 items-center justify-center rounded-[var(--radius-md)] bg-accent px-4 font-semibold text-accent-contrast"
        >
          Sign in with Google
        </a>
      )}
      {me?.dev_login_available && (
        <button
          type="button"
          onClick={async () => {
            try {
              await api.post("/api/auth/dev-login");
              router.replace("/today");
            } catch (e) {
              setError(errorText(e));
            }
          }}
          className="min-h-12 rounded-[var(--radius-md)] border border-line px-4 text-sm hover:bg-sunken"
        >
          Continue in dev mode
        </button>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </main>
  );
}
