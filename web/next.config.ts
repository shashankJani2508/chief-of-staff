import type { NextConfig } from "next";

/**
 * /api/* and /health are proxied to the FastAPI backend so the session cookie is same-origin.
 * Security headers apply to every page. Dev needs 'unsafe-eval' and websockets for HMR only.
 */
const API_ORIGIN = (process.env.API_ORIGIN || "http://localhost:8000").replace(/\/+$/, "");
const isDev = process.env.NODE_ENV !== "production";

// On Vercel (VERCEL=1 at build time) rewrites are fixed at build, so a missing or plain-http API_ORIGIN
// would ship a site that proxies to localhost. Fail the build instead. See docs/DEPLOY.md.
if (process.env.VERCEL === "1" && !API_ORIGIN.startsWith("https://")) {
  throw new Error("API_ORIGIN must be set to the API project's https:// URL for Vercel builds");
}

const csp = [
  "default-src 'self'",
  // Next.js inlines small bootstrap scripts; no third-party scripts are ever loaded.
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self'${isDev ? " ws: wss:" : ""}`,
  "worker-src 'self'",
  "manifest-src 'self'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  devIndicators: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` },
      { source: "/health", destination: `${API_ORIGIN}/health` },
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
      {
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache" },
          { key: "Service-Worker-Allowed", value: "/" },
        ],
      },
    ];
  },
};

export default nextConfig;
