"use client";

import Link from "next/link";
import { DEMO } from "@/lib/site";
import { useRef } from "react";
import { Ink, MarginNote, Ref } from "./Ink";
import { MOTION_OK, drawIn, gsap, useGSAP } from "./motion";

/**
 * Hero: an editorial headline beside a stack of real paper in 3D space.
 * The top sheet is marked up by Lexa's red pencil — underline, circle, box,
 * margin notes — which is literally what the product does. Text on the sheet
 * is real DOM text (sharp at any zoom, selectable, readable by screen readers),
 * not a texture in a WebGL canvas.
 */
export default function Hero() {
  const root = useRef<HTMLElement>(null);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const tl = gsap.timeline({ defaults: { ease: "expo.out" } });
        tl.from(".hero-line > span", { yPercent: 110, duration: 1.3, stagger: 0.09 }, 0.1)
          .from(".hero-sub", { opacity: 0, y: 14, duration: 1 }, 0.55)
          .from(".hero-cta > *", { opacity: 0, y: 10, duration: 0.9, stagger: 0.08 }, 0.7)
          // Overlapping sheets fade as one group (on the scene, outside the 3D
          // context) so they never show through each other mid-fade.
          .from(".stack-scene", { opacity: 0, duration: 0.9, ease: "power2.out" }, 0.2)
          .from(".stack-sheet", { y: 160, rotateX: 38, z: -200, duration: 1.6, stagger: 0.12 }, 0.2)
          .from(".hero-meta", { opacity: 0, duration: 1 }, 1);
        drawIn(tl, ".sheet-top .ink", 1.35, 0.7);
        tl.from(".hero-note", { opacity: 0, x: (i) => (i % 2 ? -16 : 16), duration: 0.8, stagger: 0.35 }, 1.7);

        const stage = root.current!.querySelector<HTMLElement>(".stack")!;
        const tilt = root.current!.querySelector<HTMLElement>(".stack-tilt")!;
        gsap.set(stage, { rotateX: 14, rotateY: -16, rotateZ: 3 }); // normalise the CSS fallback pose

        // Pointer parallax on a wrapper, so it composes with the scroll tween below.
        const rx = gsap.quickTo(tilt, "rotateX", { duration: 0.9, ease: "power3.out" });
        const ry = gsap.quickTo(tilt, "rotateY", { duration: 0.9, ease: "power3.out" });
        const onMove = (e: PointerEvent) => {
          ry((e.clientX / window.innerWidth - 0.5) * 9);
          rx(-(e.clientY / window.innerHeight - 0.5) * 7);
        };
        window.addEventListener("pointermove", onMove);

        // On scroll the stack straightens and drifts up as the reader moves on.
        gsap.to(stage, {
          rotateX: 2, rotateY: -4, rotateZ: 0, y: -60, ease: "none",
          scrollTrigger: { trigger: root.current, start: "top top", end: "bottom top", scrub: true },
        });
        gsap.to(".hero-copy", {
          y: -80, opacity: 0.2, ease: "none",
          scrollTrigger: { trigger: root.current, start: "top top", end: "bottom top", scrub: true },
        });
        return () => window.removeEventListener("pointermove", onMove);
      });
    },
    { scope: root },
  );

  return (
    <section ref={root} className="relative min-h-screen-s overflow-hidden pt-28 pb-16 md:pt-32">
      {/* Headline size is bound to its column width so the longest line ("shouldn’t decide") never runs into the stack. */}
      <div className="mx-auto grid max-w-[1400px] grid-cols-12 gap-x-6 px-5 md:px-10">
        {/* Copy */}
        <div className="hero-copy col-span-12 lg:col-span-6 xl:col-span-6 relative z-10">
          <p className="meta mb-8 flex items-center gap-3">
            <span className="inline-block h-px w-8 bg-ink-3" />
            Nº 01 — A reading instrument for the fine print
          </p>
          <h1 className="display text-[clamp(2.6rem,10.5vw,5.4rem)] lg:text-[clamp(3.6rem,5.9vw,6.6rem)]">
            <span className="hero-line -mt-[0.12em] block overflow-hidden pt-[0.12em] pb-[0.06em]"><span className="block">The fine print</span></span>
            <span className="hero-line -mt-[0.12em] block overflow-hidden pt-[0.12em] pb-[0.06em]"><span className="block italic text-ink-2">shouldn&rsquo;t decide</span></span>
            <span className="hero-line -mt-[0.12em] block overflow-hidden pt-[0.12em] pb-[0.08em]"><span className="block">for you<span className="text-vermilion">.</span></span></span>
          </h1>
          <p className="hero-sub mt-8 max-w-[34rem] text-read leading-relaxed text-ink-2">
            Contracts are only half of it. Commitments hide in checkout pages, HR emails, consent screens and
            policies nobody opens. Lexa reads them with you — and shows the exact sentence behind everything it finds.
          </p>
          <div className="hero-cta actions mt-10">
            <Link href="/sample/offer" className="btn btn-ink h-12 px-6 text-body">
              Try a sample
              <span aria-hidden>→</span>
            </Link>
            {!DEMO && <Link href="/app" className="link text-body text-ink-2">Read your own document</Link>}
          </div>
          {DEMO && (
            <p className="mt-6 max-w-[34rem] border-l-2 border-ochre pl-3 text-ui text-ink-2">
              This is a sample demo. It shows finished readings of three fictional documents, and can&rsquo;t read yours.
            </p>
          )}
        </div>

        {/* Paper stack */}
        <div className="stack-scene col-span-12 mt-16 lg:col-span-6 lg:mt-0 [perspective:1600px]">
          <div className="stack-tilt [transform-style:preserve-3d]">
            <div
              className="stack relative mx-auto w-full max-w-[520px] [transform-style:preserve-3d] xl:mx-0 xl:max-w-[min(500px,calc(100%-13rem))]"
              style={{ transform: "rotateX(14deg) rotateY(-16deg) rotateZ(3deg)" }}
            >
              {/* Back sheets are opaque, slightly darker paper — not translucent copies. */}
              <div aria-hidden className="stack-sheet sheet shade-sheet absolute inset-0 bg-paper-3" style={{ transform: "translate3d(18px, 26px, -90px) rotateZ(-5deg)" }} />
              <div aria-hidden className="stack-sheet sheet shade-sheet absolute inset-0 bg-paper-2" style={{ transform: "translate3d(8px, 12px, -45px) rotateZ(2.5deg)" }} />

              <article
                className="stack-sheet sheet sheet-top grain relative min-h-[500px] px-8 py-9 md:px-11"
                style={{ transform: "translateZ(0)" }}
                aria-label="Example: a subscription's terms, annotated by Lexa"
              >
                <header className="flex items-baseline justify-between border-b rule pb-3">
                  <span className="meta">StreamPlus · Membership terms</span>
                  <span className="meta">p. 2</span>
                </header>
                <div className="serif mt-5 space-y-4 text-caption leading-[1.7] text-ink">
                  <p>
                    <span className="meta mr-2">§ 2</span>
                    Your free trial lasts 7 days. After the trial, your membership{" "}
                    <Ink>automatically continues at ₹999/month</Ink>
                    <Ref n={1} />, charged to your saved payment method, until you cancel.
                  </p>
                  <p>
                    <span className="meta mr-2">§ 3</span>
                    To avoid being charged, cancel at least <Ink kind="circle">24 hours</Ink> before the end of your trial.
                    Cancellations through customer support may take up to <Ink kind="box" width={1.6}>3 business days</Ink>
                    <Ref n={2} /> to process.
                  </p>
                  <p className="text-ink-2">
                    <span className="meta mr-2">§ 5</span>
                    We may change our plans and prices from time to time. Any changes will apply after notice to you by email.
                  </p>
                  <p>
                    <span className="meta mr-2">§ 7</span>
                    By tapping Start, you consent to us sharing your viewing activity with our{" "}
                    <Ink>advertising partners</Ink>
                    <Ref n={3} />.
                  </p>
                  <p className="text-ink-2">Payments are non-refundable.</p>
                </div>

                {/* Margin notes sit in the margin only where there is a margin to sit in (xl+). */}
                <MarginNote n={1} className="hero-note absolute -right-5 top-[92px] hidden w-44 translate-x-full rotate-[-2deg] text-body xl:block">
                  You pay ₹999 every month unless you stop it.
                </MarginNote>
                <MarginNote n={2} className="hero-note absolute -right-5 top-[214px] hidden w-44 translate-x-full rotate-[1.5deg] text-body xl:block">
                  Support takes up to 3 days — longer than your 24-hour window.
                </MarginNote>
                <MarginNote n={3} className="hero-note absolute -right-5 top-[352px] hidden w-44 translate-x-full rotate-[-1deg] text-body xl:block">
                  Your viewing history goes to advertisers.
                </MarginNote>
              </article>
            </div>
          </div>
          {/* Below xl the notes follow the sheet, in reading order. */}
          <ol className="mx-auto mt-10 max-w-[520px] space-y-2 xl:hidden">
            <li><MarginNote n={1}>You pay ₹999 every month unless you stop it.</MarginNote></li>
            <li><MarginNote n={2}>Support takes up to 3 days — longer than your 24-hour window.</MarginNote></li>
            <li><MarginNote n={3}>Your viewing history goes to advertisers.</MarginNote></li>
          </ol>
        </div>
      </div>

      <div className="hero-meta mx-auto mt-20 flex max-w-[1400px] flex-wrap items-center gap-x-8 gap-y-2 px-5 md:px-10">
        <span className="meta">Reads</span>
        {["PDF", "Word", "Email", "Screenshots", "Web pages", "Pasted text"].map((t) => (
          <span key={t} className="meta text-ink-2">{t}</span>
        ))}
        <span className="meta ml-auto max-md:hidden">Scroll ↓</span>
      </div>
    </section>
  );
}
