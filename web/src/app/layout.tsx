import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, Geist, Geist_Mono, Instrument_Serif } from "next/font/google";
import "./globals.css";

// next/font downloads these at build time and serves them from this app's own origin:
// the browser never contacts a font CDN (CSP font-src 'self').
const geist = Geist({ subsets: ["latin"], variable: "--font-geist", display: "swap" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono", display: "swap" });
// v2 display face: a bold, characterful grotesk for titles, numbers and the wordmark.
const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage", display: "swap" });
// Elegant serif italic, used only for verbatim quotes.
const instrument = Instrument_Serif({ subsets: ["latin"], weight: "400", style: ["normal", "italic"], variable: "--font-instrument", display: "swap" });

export const metadata: Metadata = {
  title: "Chief of Staff",
  description: "Shashank's private Chief of Staff",
  applicationName: "Chief of Staff",
  appleWebApp: { capable: true, title: "CoS", statusBarStyle: "black-translucent" },
  icons: { icon: "/icons/icon-192.png", apple: "/icons/icon-192.png" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3f1fa" },
    { media: "(prefers-color-scheme: dark)", color: "#07060f" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" className={`${geist.variable} ${geistMono.variable} ${bricolage.variable} ${instrument.variable}`}>
      <body className="min-h-dvh">
        {/* Decorative CSS-only aurora + grain (static under reduced motion). */}
        <div aria-hidden className="aurora">
          <span />
          <span />
          <span />
          <span />
        </div>
        {children}
      </body>
    </html>
  );
}
