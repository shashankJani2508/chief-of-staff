"use client";
/**
 * Registers the service worker in production builds only (so dev HMR is never cached), unless
 * NEXT_PUBLIC_ENABLE_SW=true. "Enable notifications" in Settings registers it on demand in dev.
 */
import { useEffect } from "react";

export async function registerSw(): Promise<ServiceWorkerRegistration | null> {
  if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) return null;
  return navigator.serviceWorker.register("/sw.js", { scope: "/" });
}

export function SwRegister() {
  useEffect(() => {
    if (process.env.NODE_ENV === "production" || process.env.NEXT_PUBLIC_ENABLE_SW === "true") {
      registerSw().catch(() => {
        /* the app works without a service worker */
      });
    }
  }, []);
  return null;
}
