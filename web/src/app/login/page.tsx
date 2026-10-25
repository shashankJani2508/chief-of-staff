"use client";
/** Sign in with Google (all scopes on one consent screen). Dev mode button only when the API allows it. */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Lock } from "lucide-react";
import { api, errorText } from "@/lib/api";
import type { Me } from "@/lib/types";
import { Monogram, Wordmark } from "@/components/Brand";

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
    <main className="pt-safe mx-auto flex min-h-dvh max-w-md flex-col justify-center px-6 py-10">
      <div className="card-glow animate-rise p-7">
        <Monogram size={60} />
        <p className="mt-7 text-[12px] font-semibold uppercase tracking-[0.16em] text-muted">Your private</p>
        <h1 className="mt-1">
          <span className="font-display text-grad block text-[46px] font-extrabold leading-[0.95] tracking-[-0.045em]">Chief of Staff</span>
          <span className="sr-only">
            <Wordmark />
          </span>
        </h1>
        <p className="mt-4 flex items-center gap-2 text-[14.5px] text-muted">
          <Lock aria-hidden className="size-3.5" /> Private. Only Shashank can sign in.
        </p>
      <div className="mt-7 space-y-3">
        {me?.google_configured === false ? (
          <p className="panel px-4 py-3.5 text-sm text-muted">
            Google sign-in is not set up yet (see docs/GOOGLE_SETUP.md).
            {me.dev_login_available && " Use dev mode below to try the app."}
          </p>
        ) : (
          <a href="/api/auth/login" className="btn btn-primary min-h-[52px] w-full text-[15.5px]">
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
            className="btn min-h-[52px] w-full"
          >
            Continue in dev mode
          </button>
        )}
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </div>
      </div>
    </main>
  );
}
