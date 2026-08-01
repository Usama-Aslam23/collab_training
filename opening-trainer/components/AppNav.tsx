"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/", label: "Courses" },
  { href: "/prep", label: "Prep" },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/insights", label: "Insights" },
  { href: "/chat", label: "Coach" },
  { href: "/review", label: "Review" },
  { href: "/gaps", label: "Gaps" },
  { href: "/games", label: "Games" },
  { href: "/account", label: "Account" },
  { href: "/admin", label: "Admin" },
];

export function AppNav() {
  const path = usePathname();
  return (
    <header
      className="sticky top-0 z-40 border-b backdrop-blur-md"
      style={{
        borderColor: "var(--border)",
        background: "color-mix(in srgb, var(--bg) 88%, transparent)",
      }}
    >
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
        <Link href="/" className="text-lg font-bold tracking-tight" style={{ color: "var(--text)" }}>
          <span style={{ color: "var(--accent)" }}>♟</span> Opening Trainer
        </Link>
        <nav className="flex flex-wrap items-center gap-1 text-sm">
          {links.map(({ href, label }) => {
            const active = path === href || (href !== "/" && path.startsWith(href));
            return (
              <Link
                key={href}
                href={href}
                className={`trainer-btn ${active ? "trainer-btn--primary" : "trainer-btn--ghost"}`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
