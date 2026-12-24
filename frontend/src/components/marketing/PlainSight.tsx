"use client";

import { useRef, useState } from "react";
import { Ink, MarginNote } from "./Ink";
import { INK_HIDDEN, MOTION_OK_WIDE, drawIn, gsap, useGSAP } from "./motion";

const STEPS = [
  {
    kicker: "A checkout screen",
    title: "Silence is a ₹999 decision.",
    body: "No contract in sight — just a button. But the small print turns a free trial into a monthly charge unless you act a day early.",
  },
  {
    kicker: "An email from HR",
    title: "Not replying counts as yes.",
    body: "Agreements don't need signatures to bind. A deadline for objecting, a clawback on relocation money — all inside a friendly email.",
  },
  {
    kicker: "A permission prompt",
    title: "Your contacts become collateral.",
    body: "One tap shares your address book — and the notice says collection agents may call the people in it if you miss a payment.",
  },
];

/**
 * The cinematic section. Three everyday artifacts float in depth; as you
 * scroll, each comes forward and gets marked up, then flies past the camera.
 * Sticky positioning + a scrubbed timeline (no pin-spacers), and on narrow
 * screens or with reduced motion it degrades to a simple stacked layout.
 */
export default function PlainSight() {
  const root = useRef<HTMLElement>(null);
  const [active, setActive] = useState(0);
  const activeRef = useRef(0);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK_WIDE, () => {
        const cards = gsap.utils.toArray<HTMLElement>(".ps-card");
        // Depth is shown with an opaque veil over each card, not card opacity:
        // translucent cards stacked in 3D would show through one another.
        const depth = (i: number) => ({ z: -320 * i, y: -54 * i, x: 40 * i, rotateY: -14, rotateX: 6 });
        const veil = (i: number) => (i === 0 ? 0 : Math.min(0.85, 0.45 + i * 0.2));
        const veilOf = (c: HTMLElement) => c.querySelector(".ps-veil");
        cards.forEach((c, i) => { gsap.set(c, depth(i)); gsap.set(veilOf(c), { opacity: veil(i) }); });
        gsap.set(".ps-card .ink", { clipPath: INK_HIDDEN });
        gsap.set(".ps-card .note", { opacity: 0, y: 8 });

        const tl = gsap.timeline({
          defaults: { ease: "power2.inOut" },
          scrollTrigger: {
            trigger: root.current,
            start: "top top",
            end: "bottom bottom",
            scrub: 0.8,
            onUpdate: (self) => {
              const idx = Math.min(STEPS.length - 1, Math.floor(self.progress * STEPS.length * 0.999));
              if (idx !== activeRef.current) {
                activeRef.current = idx;
                setActive(idx);
              }
            },
          },
        });

        cards.forEach((card, i) => {
          const at = i * 2;
          // Bring this card forward and square it up to the reader.
          const enter = Math.max(0, at - 1);
          tl.to(card, { z: 0, y: 0, x: 0, rotateY: -4, rotateX: 2, duration: 1 }, enter).to(veilOf(card), { opacity: 0, duration: 1 }, enter);
          drawIn(tl, card.querySelectorAll(".ink"), at + 0.1, 0.5);
          tl.to(card.querySelectorAll(".note"), { opacity: 1, y: 0, duration: 0.4, stagger: 0.15 }, at + 0.35);
          // Then send it past the camera (except the last one).
          if (i < cards.length - 1) {
            // The departing card leaves as one group (card + its note).
            tl.to(card, { z: 420, y: -260, rotateX: 28, autoAlpha: 0, duration: 1 }, at + 1.1);
            cards.slice(i + 2).forEach((later, k) => {
              tl.to(later, depth(k + 1), at + 1.1).to(veilOf(later), { opacity: veil(k + 1), duration: 1 }, at + 1.1);
            });
          }
        });
      });
    },
    { scope: root },
  );

  return (
    <section id="plain-sight" ref={root} className="on-dark relative md:h-[340vh]">
      <div className="md:sticky md:top-0 md:h-screen-s md:overflow-hidden">
        <div className="mx-auto grid h-full max-w-[1400px] grid-cols-12 gap-x-6 px-5 py-24 md:px-10 md:py-0">
          {/* Narrative */}
          <div className="col-span-12 flex flex-col justify-center md:col-span-5">
            <p className="meta mb-6 text-stone">Nº 02 — Hiding in plain sight</p>
            <h2 className="display text-[clamp(2.6rem,5vw,4.6rem)] text-paper">
              Most of what binds you <span className="italic text-stone">isn&rsquo;t called a contract.</span>
            </h2>
            <ol className="mt-12 space-y-7">
              {STEPS.map((s, i) => (
                <li
                  key={s.kicker}
                  aria-current={active === i ? "step" : undefined}
                  className={`grid grid-cols-[2.5rem_1fr] transition-opacity duration-500 ${active === i ? "opacity-100" : "md:opacity-65"}`}
                >
                  <span className="pt-1 font-mono text-label text-vermilion-light">0{i + 1}</span>
                  <div>
                    <p className="meta text-stone">{s.kicker}</p>
                    <p className="serif mt-1 text-subhead leading-tight text-paper">{s.title}</p>
                    <p className="mt-2 max-w-md text-ui leading-relaxed text-paper/80">{s.body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>

          {/* 3D stage */}
          <div className="col-span-12 mt-14 md:col-span-7 md:mt-0 md:[perspective:1400px]">
            <div className="relative flex flex-col items-center gap-14 md:block md:h-full md:[transform-style:preserve-3d]">
              <CheckoutCard />
              <EmailCard />
              <PermissionCard />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

const cardPos = "ps-card flex max-w-full flex-col items-center md:absolute md:left-1/2 md:top-1/2 md:-translate-x-1/2 md:-translate-y-1/2 will-change-transform";

/** Card body + depth veil (rounded to match), with its margin note travelling underneath as one group. */
function Card({ radius, note, n, children }: { radius: string; note: React.ReactNode; n: string; children: React.ReactNode }) {
  return (
    <div className={cardPos}>
      <div className={`relative ${radius}`}>
        {children}
        <div aria-hidden className={`ps-veil pointer-events-none absolute inset-0 bg-ink opacity-0 ${radius}`} />
      </div>
      <MarginNote onDark n={n} className="mt-5 max-w-[19rem] text-body md:rotate-[-1.5deg] md:self-end">{note}</MarginNote>
    </div>
  );
}

function CheckoutCard() {
  return (
    <Card radius="rounded-[38px]" n="i" note={<>Do nothing for 7 days and you&rsquo;ve agreed to pay monthly.</>}>
      <div className="relative w-[300px] max-w-full rounded-[38px] border-[10px] border-ink-deep bg-sheet p-6 pt-10 text-ink shadow-float">
        <div className="absolute left-1/2 top-2 h-5 w-24 -translate-x-1/2 rounded-full bg-ink-deep" />
        <p className="meta">StreamPlus</p>
        <p className="serif mt-3 text-title leading-[1.05]">Start your 7-day free trial</p>
        <p className="mt-3 text-caption text-ink-2">Then ₹999/month. Cancel anytime.</p>
        <div className="mt-6 rounded-md border rule p-3 text-label text-ink-2">
          <div className="flex items-center justify-between"><span>Visa •••• 4021</span><span className="text-moss-deep">Saved</span></div>
        </div>
        <span className="mt-5 grid h-11 w-full place-items-center rounded-full bg-ink text-ui font-medium text-paper">Start free trial</span>
        <p className="mt-4 text-label leading-[1.6] text-ink-3">
          By tapping Start you agree to our Terms. Membership <Ink width={1.8}>auto-renews</Ink> monthly. Cancel at least{" "}
          <Ink kind="circle" width={1.6}>24h</Ink> before renewal to avoid charges.
        </p>
      </div>
    </Card>
  );
}

function EmailCard() {
  return (
    <Card radius="rounded-md" n="ii" note="A deadline to object is a deadline to accept.">
      <div className="w-[min(480px,calc(100vw-2.5rem))] overflow-hidden rounded-md bg-sheet text-ink shadow-float">
        <div className="flex items-center gap-1.5 border-b rule bg-paper-2 px-4 py-2.5">
          {[0, 1, 2].map((i) => <span key={i} className="h-2.5 w-2.5 rounded-full bg-paper-3" />)}
          <span className="meta ml-3">Inbox</span>
        </div>
        <div className="px-6 py-5">
          <p className="text-label text-ink-3">People Team &lt;people@northwind.example&gt;</p>
          <p className="serif mt-1 text-lead">Updated relocation terms</p>
          <div className="mt-4 space-y-3 text-caption leading-[1.65] text-ink-2">
            <p>Hi Ravi, as discussed, we&rsquo;re moving you to Bengaluru from 1 January and will cover relocation up to ₹1,50,000.</p>
            <p>If you leave within 18 months, the amount will be <Ink width={1.8}>recovered from your final settlement</Ink>.</p>
            <p><Ink width={1.8}>If we don&rsquo;t hear back by Friday</Ink>, we&rsquo;ll take it that you&rsquo;re happy to proceed.</p>
          </div>
        </div>
      </div>
    </Card>
  );
}

function PermissionCard() {
  return (
    <Card radius="rounded-[22px]" n="iii" note="Your friends could get the collection calls.">
      <div className="w-[320px] max-w-full rounded-[22px] bg-sheet p-6 text-ink shadow-float">
        <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-paper-2 font-mono text-label">QL</div>
        <p className="text-center text-read font-medium leading-snug">Allow QuickLoan to access your contacts?</p>
        <p className="mt-3 text-center text-label leading-[1.6] text-ink-3">
          Used to assess creditworthiness. On a missed repayment, collection agencies may{" "}
          <Ink width={1.6}>contact persons in your contact list</Ink>.
        </p>
        <div className="mt-6 grid grid-cols-2 gap-2 text-ui">
          <span className="grid h-10 place-items-center rounded-full border rule text-ink-2">Don&rsquo;t allow</span>
          <span className="grid h-10 place-items-center rounded-full bg-ink text-paper">Allow</span>
        </div>
      </div>
    </Card>
  );
}
