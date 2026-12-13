import type { ReactNode } from "react";
import type { Metadata } from "next";
import { IBM_Plex_Serif, Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";
import "./globals.css";

const display = Space_Grotesk({
  subsets: ["latin"],
  weight: ["500", "600", "700"],
  variable: "--font-display-next",
});

const ui = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ui-next",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mono-next",
});

const serif = IBM_Plex_Serif({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-serif-next",
});

export const metadata: Metadata = {
  title: "BisectZero · Causal Chain Explorer",
  description: "Single-shot commit bisection benchmark for a bare bug report.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" data-app="bz" className={`${display.variable} ${ui.variable} ${mono.variable} ${serif.variable}`}>
      <body>{children}</body>
    </html>
  );
}
