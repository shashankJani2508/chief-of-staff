import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono, STIX_Two_Text } from "next/font/google";
import "./globals.css";

// next/font downloads these at build time and serves them from this app's own origin:
// the browser never contacts a font CDN (CSP font-src 'self').
const geist = Geist({ subsets: ["latin"], variable: "--font-geist", display: "swap" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono", display: "swap" });
// STIX Two Text: the serif the reference site renders its text in (verified via computed style); used
// only for page titles, the wordmark and verbatim quotes.
const stix = STIX_Two_Text({ subsets: ["latin"], weight: ["400", "500"], style: ["normal", "italic"], variable: "--font-stix", display: "swap" });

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
    { media: "(prefers-color-scheme: light)", color: "#faf7f1" },
    { media: "(prefers-color-scheme: dark)", color: "#131110" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" className={`${geist.variable} ${geistMono.variable} ${stix.variable}`}>
      <body className="min-h-dvh">{children}</body>
    </html>
  );
}
