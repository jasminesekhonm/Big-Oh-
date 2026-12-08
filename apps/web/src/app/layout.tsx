import type { Metadata } from "next";
import localFont from "next/font/local";
import Link from "next/link";
import "./globals.css";

// The fonts the videos use (OFL; licenses beside them).
const inter = localFont({
  src: [
    { path: "./fonts/Inter-Regular.ttf", weight: "400" },
    { path: "./fonts/Inter-SemiBold.ttf", weight: "600" },
  ],
  variable: "--font-inter",
});
const jetbrains = localFont({
  src: "./fonts/JetBrainsMonoNL-Regular.ttf",
  variable: "--font-jetbrains",
});

export const metadata: Metadata = {
  title: { default: "Big Oh!", template: "%s · Big Oh!" },
  description: "Animated explainers that take a coding problem from brute force to the optimal trick.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrains.variable}`}>
      <body className="flex min-h-dvh flex-col font-sans antialiased">
        <header className="border-b border-outline/60">
          <nav className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
            <Link href="/" className="text-xl font-semibold tracking-tight">
              Big Oh<span className="text-active">!</span>
            </Link>
            <Link href="/#gallery" className="text-sm text-muted hover:text-ink">
              Gallery
            </Link>
          </nav>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-10">{children}</main>
        <footer className="border-t border-outline/60">
          <p className="mx-auto max-w-6xl px-5 py-6 text-xs text-muted">
            Explanations are generated from code that ran and passed tests. Problem statements
            belong to LeetCode; each page links to the original.
          </p>
        </footer>
      </body>
    </html>
  );
}
