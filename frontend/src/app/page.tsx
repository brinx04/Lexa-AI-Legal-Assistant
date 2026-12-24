import type { Metadata } from "next";
import Anatomy from "@/components/marketing/Anatomy";
import Hero from "@/components/marketing/Hero";
import PlainSight from "@/components/marketing/PlainSight";
import { Closing, Limits, Method, UsesIndex } from "@/components/marketing/Sections";
import { SiteFooter, SiteHeader } from "@/components/marketing/SiteChrome";
import SmoothScroll from "@/components/marketing/SmoothScroll";

export const metadata: Metadata = { alternates: { canonical: "/" } };

// Public homepage. Cinematic on purpose — the app itself is calm.
export default function Home() {
  return (
    <>
      <SmoothScroll />
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:bg-ink focus:px-3 focus:py-2 focus:text-paper">
        Skip to content
      </a>
      <SiteHeader />
      <main id="content" className="grain">
        <Hero />
        <PlainSight />
        <Anatomy />
        <Method />
        <Limits />
        <UsesIndex />
        <Closing />
      </main>
      <SiteFooter />
    </>
  );
}
