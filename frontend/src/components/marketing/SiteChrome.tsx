"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DEMO } from "@/lib/site";
import Wordmark from "../Wordmark";

export function SiteHeader() {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-[background-color,border-color] duration-500 ${
        scrolled ? "border-b rule bg-paper" : "border-b border-transparent"
      }`}
    >
      <div className="mx-auto flex h-16 max-w-[1400px] items-center justify-between px-5 md:px-10">
        <Wordmark />
        <nav aria-label="Primary" className="flex items-center gap-1 md:gap-2">
          {[["#plain-sight", "What it catches"], ["#method", "Method"], ["#limits", "Limits"]].map(([href, label]) => (
            <a key={href} href={href} className="meta hidden rounded-sm px-3 py-2 text-ink-2 hover:text-ink md:inline-block">
              {label}
            </a>
          ))}
          {DEMO ? (
            <Link href="/sample/offer" className="btn btn-ink btn-sm ml-1">Open a sample</Link>
          ) : (
            <>
              <Link href="/signin" className="meta rounded-sm px-3 py-2 text-ink-2 hover:text-ink">Sign in</Link>
              <Link href="/app" className="btn btn-ink btn-sm ml-1">Open Lexa</Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="on-dark text-paper/80">
      <div className="mx-auto grid max-w-[1400px] grid-cols-12 gap-6 px-5 py-14 md:px-10">
        <div className="col-span-12 md:col-span-4">
          <Wordmark tone="paper" />
          <p className="mt-4 max-w-xs text-caption leading-relaxed">
            Lexa explains what material appears to commit you to. It is not a law firm and does not give legal advice.
          </p>
        </div>
        <div className="col-span-6 md:col-span-3">
          <p className="meta text-paper/70">Product</p>
          <ul className="mt-3 space-y-2 text-ui">
            <li><Link href={DEMO ? "/sample/offer" : "/app"} className="hover:text-paper">{DEMO ? "Open a sample" : "Open Lexa"}</Link></li>
            <li><a href="#method" className="hover:text-paper">How it reads</a></li>
            <li><a href="#limits" className="hover:text-paper">Limits & privacy</a></li>
          </ul>
        </div>
        <div className="col-span-6 md:col-span-5">
          <p className="meta text-paper/70">Colophon</p>
          <p className="serif mt-3 text-body italic leading-relaxed">
            Set in Newsreader, IBM Plex Sans and DM Mono. Annotations drawn in vermilion, the colour of an editor&rsquo;s pencil.
          </p>
          <p className="meta mt-6 text-paper/70">© {new Date().getFullYear()} Lexa</p>
        </div>
      </div>
    </footer>
  );
}
