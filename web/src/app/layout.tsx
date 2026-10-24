import type { Metadata, Viewport } from "next";
import "./globals.css";

// System font stack (globals.css): nothing is fetched from a font CDN at runtime.
export const metadata: Metadata = {
  title: "Chief of Staff",
  description: "Shashank's private Chief of Staff",
  applicationName: "Chief of Staff",
  appleWebApp: { capable: true, title: "CoS", statusBarStyle: "default" },
  icons: { icon: "/icons/icon-192.png", apple: "/icons/icon-192.png" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#fbfbfa" },
    { media: "(prefers-color-scheme: dark)", color: "#111111" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body className="min-h-dvh">{children}</body>
    </html>
  );
}
