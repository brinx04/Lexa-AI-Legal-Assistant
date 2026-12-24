"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { signOut, useSession } from "next-auth/react";
import { useEffect, useRef, useState } from "react";
import Wordmark from "../Wordmark";
import { LiveProvider, useLive } from "./Live";

const NAV = [
  { href: "/app", label: "Desk", match: (p: string) => p === "/app" || p.startsWith("/app/d/") },
  { href: "/app/compare", label: "Compare", match: (p: string) => p.startsWith("/app/compare") },
];

function LiveBadge() {
  const { transport } = useLive();
  const label = transport === "live" ? "Live" : transport === "polling" ? "Refreshing every 10s" : "Connecting";
  return (
    <span className="meta hidden items-center gap-2 text-label sm:inline-flex" title={label}>
      <span className={`h-1.5 w-1.5 rounded-full ${transport === "live" ? "bg-moss" : transport === "polling" ? "bg-ochre" : "bg-stone"}`} />
      {transport === "live" ? "Live" : transport === "polling" ? "Polling" : "…"}
    </span>
  );
}

function UserMenu() {
  const { data } = useSession();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const initial = (data?.user?.name ?? data?.user?.email ?? "?").trim()[0]?.toUpperCase();
  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        className="grid h-9 w-9 place-items-center rounded-full border rule bg-sheet font-mono text-label text-ink hover:border-ink"
      >
        {initial}
        <span className="sr-only">Account menu</span>
      </button>
      {open && (
        <div role="menu" className="sheet absolute right-0 top-11 z-50 w-64 p-2 animate-rise">
          <div className="border-b rule px-3 pb-3 pt-2">
            <p className="text-ui font-medium">{data?.user?.name ?? "Signed in"}</p>
            <p className="truncate text-label text-ink-3">{data?.user?.email}</p>
          </div>
          <button role="menuitem" onClick={() => signOut({ callbackUrl: "/" })} className="mt-1 w-full rounded-sm px-3 py-2 text-left text-ui hover:bg-paper-2">
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <LiveProvider>
      <div className="min-h-screen-s">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:bg-ink focus:px-3 focus:py-2 focus:text-paper">
          Skip to content
        </a>
        <header className="sticky top-0 z-40 border-b rule bg-paper">
          <div className="mx-auto flex h-14 max-w-[1600px] items-center gap-6 px-4 md:px-8">
            <Wordmark href="/app" />
            <nav aria-label="Workspace" className="flex items-center gap-1">
              {NAV.map((n) => {
                const active = n.match(pathname);
                return (
                  <Link
                    key={n.href}
                    href={n.href}
                    aria-current={active ? "page" : undefined}
                    className={`relative rounded-sm px-3 py-1.5 text-ui transition-colors ${active ? "text-ink" : "text-ink-3 hover:text-ink"}`}
                  >
                    {n.label}
                    {active && <span className="absolute inset-x-3 -bottom-[13px] h-[2px] bg-vermilion" />}
                  </Link>
                );
              })}
            </nav>
            <div className="ml-auto flex items-center gap-4">
              <LiveBadge />
              <UserMenu />
            </div>
          </div>
        </header>
        <main id="main">{children}</main>
      </div>
    </LiveProvider>
  );
}
