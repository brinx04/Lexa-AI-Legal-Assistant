"use client";

import { useRef } from "react";
import { MOTION_OK, gsap, useGSAP } from "./motion";

const PARTS = [
  { key: "trigger", label: "When it applies", legal: "Trigger", text: "If you leave within 24 months of joining", color: "var(--color-ochre)" },
  { key: "scope", label: "How broadly", legal: "Condition", text: "for any reason", color: "var(--color-vermilion)" },
  { key: "duty", label: "What you must do", legal: "Obligation", text: "you shall pay the Company", color: "var(--color-moss)" },
  { key: "amount", label: "How much", legal: "Amount", text: "₹2,00,000", color: "var(--color-vermilion)" },
];

/**
 * One sentence, taken apart. A highlighter sweeps across each part while a
 * ledger below fills in what it means — then the plain-English reading lands.
 * This is the evidence-centric model, shown rather than described.
 */
export default function Anatomy() {
  const root = useRef<HTMLElement>(null);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        gsap.set(".an-part", { backgroundSize: "0% 100%" });
        gsap.set(".an-row", { opacity: 0, x: -16 });
        gsap.set(".an-reading", { opacity: 0, y: 24 });
        const tl = gsap.timeline({
          defaults: { ease: "power2.out" },
          scrollTrigger: { trigger: root.current, start: "top top", end: "bottom bottom", scrub: 0.6 },
        });
        PARTS.forEach((_, i) => {
          tl.to(`.an-part-${i}`, { backgroundSize: "100% 100%", duration: 1 }, i * 1.1)
            .to(`.an-row-${i}`, { opacity: 1, x: 0, duration: 0.8 }, i * 1.1 + 0.3);
        });
        tl.to(".an-reading", { opacity: 1, y: 0, duration: 1 }, PARTS.length * 1.1 + 0.2).to({}, { duration: 0.8 });
      });
    },
    { scope: root },
  );

  const sentence = (
    <>
      <span className="an-part an-part-0" style={hl(PARTS[0].color)}>{PARTS[0].text}</span>{" "}
      <span className="an-part an-part-1" style={hl(PARTS[1].color)}>{PARTS[1].text}</span>,{" "}
      <span className="an-part an-part-2" style={hl(PARTS[2].color)}>{PARTS[2].text}</span>{" "}
      <span className="an-part an-part-3" style={hl(PARTS[3].color)}>{PARTS[3].text}</span> as liquidated damages.
    </>
  );

  return (
    <section ref={root} id="anatomy" className="relative md:h-[300vh]">
      <div className="md:sticky md:top-0 md:flex md:h-screen-s md:items-center">
        <div className="mx-auto grid w-full max-w-[1400px] grid-cols-12 gap-x-6 px-5 py-24 md:px-10 md:py-0">
          <div className="col-span-12 lg:col-span-3">
            <p className="meta">Nº 03 — Anatomy of a sentence</p>
            <p className="mt-4 max-w-xs text-body leading-relaxed text-ink-2">
              Lexa doesn&rsquo;t summarise around the words. It takes each commitment apart — trigger, scope, duty, amount —
              and keeps the original sentence attached to every conclusion.
            </p>
          </div>

          <div className="col-span-12 mt-10 lg:col-span-9 lg:mt-0">
            <p className="meta mb-5 flex items-center gap-3">
              <span className="text-vermilion">Offer letter</span> · Clause 3 · Training bond
            </p>
            <blockquote className="hang serif text-[clamp(1.8rem,3.6vw,3.3rem)] leading-[1.22] tracking-[-0.015em] text-ink">
              &ldquo;{sentence}&rdquo;
            </blockquote>

            <div className="mt-12 grid gap-10 lg:grid-cols-[1.1fr_1fr]">
              <dl className="space-y-1">
                {PARTS.map((p, i) => (
                  <div key={p.key} className={`an-row an-row-${i} grid grid-cols-[9.5rem_1fr] items-baseline gap-4 py-2.5`}>
                    <dt className="flex items-center gap-2.5">
                      <span className="h-2.5 w-2.5 shrink-0 rounded-[1px]" style={{ background: p.color }} />
                      <span className="text-ui font-medium">{p.label}</span>
                    </dt>
                    <dd className="flex items-baseline justify-between gap-4">
                      <span className="serif text-body italic text-ink-2">&ldquo;{p.text}&rdquo;</span>
                      <span className="meta shrink-0 text-label">{p.legal}</span>
                    </dd>
                  </div>
                ))}
              </dl>

              <aside className="an-reading sheet relative p-6">
                <p className="meta flex items-center gap-2 text-ochre">
                  <span className="h-1.5 w-1.5 rounded-full bg-ochre" /> Worth a closer look
                </p>
                <p className="serif mt-3 text-subhead leading-snug">A ₹2,00,000 exit cost — even if leaving isn&rsquo;t your choice.</p>
                <p className="mt-3 text-ui leading-relaxed text-ink-2">
                  &ldquo;For any reason&rdquo; reads broadly enough to include being let go. Whether a bond like this is enforceable
                  depends on the law that applies and on what the training actually cost.
                </p>
                <p className="meta mt-5 text-label">Ask before signing</p>
                <p className="hang serif mt-1.5 text-body text-ink">&ldquo;Does this apply if the company ends my employment?&rdquo;</p>
              </aside>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function hl(color: string): React.CSSProperties {
  return {
    backgroundImage: `linear-gradient(color-mix(in srgb, ${color} 26%, transparent), color-mix(in srgb, ${color} 26%, transparent))`,
    backgroundRepeat: "no-repeat",
    backgroundSize: "100% 100%",
    backgroundPosition: "0 88%",
    boxDecorationBreak: "clone",
    WebkitBoxDecorationBreak: "clone",
    padding: "0 0.08em",
  };
}
