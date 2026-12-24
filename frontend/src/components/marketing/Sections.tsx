"use client";

import Link from "next/link";
import { DEMO } from "@/lib/site";
import { useRef } from "react";
import { Ink } from "./Ink";
import { MOTION_OK, drawIn, gsap, useGSAP } from "./motion";

/** Reveal-on-scroll for simple editorial blocks. */
function useReveal(scopeRef: React.RefObject<HTMLElement | null>) {
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        gsap.utils.toArray<HTMLElement>(".reveal").forEach((el) => {
          gsap.from(el, {
            opacity: 0, y: 28, duration: 1.1, ease: "expo.out",
            scrollTrigger: { trigger: el, start: "top 86%", once: true },
          });
        });
        gsap.utils.toArray<HTMLElement>(".reveal-ink").forEach((el) => {
          const tl = gsap.timeline({ scrollTrigger: { trigger: el, start: "top 80%", once: true } });
          drawIn(tl, el.querySelectorAll(".ink"), 0.2, 0.8);
        });
      });
    },
    { scope: scopeRef },
  );
}

const METHOD = [
  { n: "01", title: "Bring anything", body: "A PDF or Word file, a photo of a printed page, an email, a link to a web page, or text you paste in. If it contains terms, Lexa can read it.", meta: "PDF · DOCX · EML · PNG/JPG · URL · Text" },
  { n: "02", title: "Lexa finds the structure", body: "Clauses, headings and page numbers are preserved, so every finding can say exactly where it came from — not just ‘somewhere in the document’.", meta: "Section-aware reading" },
  { n: "03", title: "It looks for commitments", body: "Obligations, charges, renewals, waivers, restrictions, consent by silence, data sharing — including the ones implied rather than stated.", meta: "19 kinds of legal signal" },
  { n: "04", title: "Every quote is checked", body: "Each finding must quote the source. Lexa then verifies the quote really exists. Findings it can't trace back are dropped, not shown.", meta: "Evidence verification" },
  { n: "05", title: "You decide, better informed", body: "Plain-English consequences, what's unclear, and the questions worth asking the other side — ready to copy into a reply.", meta: "Questions to ask" },
];

export function Method() {
  const ref = useRef<HTMLElement>(null);
  useReveal(ref);
  return (
    <section ref={ref} id="method" className="mx-auto max-w-[1400px] px-5 py-28 md:px-10 md:py-40">
      <div className="grid grid-cols-12 gap-x-6">
        <div className="col-span-12 lg:col-span-4">
          <p className="meta reveal">Nº 04 — Method</p>
          <h2 className="display reveal mt-6 text-[clamp(2.6rem,5vw,4.4rem)]">
            How Lexa <span className="italic">reads.</span>
          </h2>
        </div>
        <ol className="col-span-12 mt-12 space-y-2 lg:col-span-8 lg:mt-0">
          {METHOD.map((m) => (
            <li key={m.n} className="reveal group grid grid-cols-[4.5rem_1fr] gap-x-4 py-7 md:grid-cols-[7rem_1fr_13rem]">
              <span className="display text-figure leading-none text-ink-3 transition-colors duration-500 group-hover:text-vermilion md:text-figure-lg">{m.n}</span>
              <div>
                <h3 className="serif text-title leading-tight">{m.title}</h3>
                <p className="mt-2 max-w-xl text-body leading-relaxed text-ink-2">{m.body}</p>
              </div>
              <span className="meta col-start-2 mt-3 md:col-start-auto md:mt-2 md:text-right">{m.meta}</span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

const WILL = [
  "Quote the exact sentence behind every finding",
  "Tell you when it's unsure, and why",
  "Point out what the material doesn't say",
  "Give you questions to ask, in plain words",
  "Delete your original file once the text is read",
];
const WONT = [
  "Give you a ‘safety score’ it can't justify",
  "Invent case law or cite laws the text doesn't mention",
  "Call something illegal — that's a lawyer's job",
  "Show a finding it can't trace back to your text",
  "Make the decision for you — that stays yours",
];

export function Limits() {
  const ref = useRef<HTMLElement>(null);
  useReveal(ref);
  return (
    <section ref={ref} id="limits" className="bg-paper-2">
      <div className="mx-auto grid max-w-[1400px] grid-cols-12 gap-x-6 px-5 py-28 md:px-10 md:py-36">
        <div className="col-span-12 lg:col-span-5">
          <p className="meta reveal">Nº 05 — Limits, stated plainly</p>
          <h2 className="display reveal reveal-ink mt-6 text-[clamp(2.4rem,4.6vw,4rem)]">
            A second pair of eyes. <span className="italic text-ink-3">Not a lawyer.</span>
          </h2>
          <p className="reveal mt-6 max-w-md text-body leading-relaxed text-ink-2">
            Trust comes from knowing where the edges are. Lexa explains what material appears to commit you to; it does not
            give legal advice. For anything with real consequences, take its questions to a qualified professional.
          </p>
          <p className="reveal mt-4 max-w-md text-caption leading-relaxed text-ink-3">
            {DEMO ? (
              <>This demo doesn&rsquo;t take documents. The samples are fictional, and were read by Google Gemini beforehand.</>
            ) : (
              <>
                How your material is handled: it&rsquo;s visible only to your account; the original file is deleted once its text
                is extracted; the text is processed by an AI model provider (currently Google Gemini) to produce the analysis; you
                can delete the text, findings and conversation at any time.
              </>
            )}
          </p>
        </div>
        <div className="col-span-12 mt-12 grid gap-10 sm:grid-cols-2 lg:col-span-7 lg:mt-0">
          {[["Lexa will", WILL, "text-moss-deep", "✓"], ["Lexa won’t", WONT, "text-vermilion-deep", "✕"]].map(([title, items, tone, glyph]) => (
            <div key={title as string} className="reveal">
              <p className={`meta pb-2 ${tone}`}>{title as string}</p>
              <ul>
                {(items as string[]).map((it) => (
                  <li key={it} className="grid grid-cols-[1.5rem_1fr] py-2.5 text-body leading-snug">
                    <span aria-hidden className={`font-mono text-label pt-0.5 ${tone}`}>{glyph as string}</span>
                    {it}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

const USES = [
  { what: "Job offers & contracts", catches: "notice periods, IP that reaches your weekends, training bonds, non-competes", page: "12" },
  { what: "Subscriptions & checkouts", catches: "auto-renewals, cancellation windows, price-change rights, no-refund rules", page: "27" },
  { what: "Rent & housing", catches: "deposit deductions, lock-in forfeiture, entry without notice, repair burdens", page: "41" },
  { what: "Privacy & permissions", catches: "consent by continuing, data sold or shared, retention with no end date", page: "58" },
  { what: "Emails & messages", catches: "deadlines to object, implied acceptance, clawbacks, new duties slipped in", page: "73" },
  { what: "Invoices & business terms", catches: "late fees, liability caps, indemnities, auto-extended terms", page: "86" },
  { what: "Several documents at once", catches: "where an offer letter, a handbook and an email quietly disagree", page: "104" },
];

export function UsesIndex() {
  const ref = useRef<HTMLElement>(null);
  useReveal(ref);
  return (
    <section ref={ref} id="uses" className="mx-auto max-w-[1400px] px-5 py-28 md:px-10 md:py-40">
      <div className="grid grid-cols-12 gap-x-6">
        <div className="col-span-12 lg:col-span-4">
          <p className="meta reveal">Nº 06 — Index</p>
          <h2 className="display reveal mt-6 text-[clamp(2.6rem,5vw,4.4rem)]">
            Where it <span className="italic">helps.</span>
          </h2>
        </div>
        <ul className="col-span-12 mt-12 lg:col-span-8 lg:mt-0">
          {USES.map((u) => (
            <li key={u.what} className="reveal group py-4">
              <div className="flex items-baseline">
                <span className="serif text-subhead md:text-title">{u.what}</span>
                <span className="leader" aria-hidden />
                <span className="font-mono text-caption text-ink-3 transition-colors group-hover:text-vermilion" aria-hidden>{u.page}</span>
              </div>
              <p className="serif mt-1.5 max-w-2xl text-body italic leading-snug text-ink-3 transition-colors duration-300 group-hover:text-ink-2">
                Catches {u.catches}.
              </p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function Closing() {
  const ref = useRef<HTMLElement>(null);
  useReveal(ref);
  return (
    <section ref={ref} className="on-dark">
      <div className="mx-auto max-w-[1400px] px-5 py-32 md:px-10 md:py-44">
        <p className="meta reveal text-stone">Nº 07 — Before you sign</p>
        <h2 className="display reveal reveal-ink mt-8 max-w-5xl text-[clamp(3rem,8vw,7.5rem)] text-paper">
          Before you agree, <span className="italic"><Ink width={3}>understand.</Ink></span>
        </h2>
        <div className="reveal actions mt-14">
          <Link href="/sample/offer" className="btn btn-paper h-12 px-6 text-body">
            Try a sample <span aria-hidden>→</span>
          </Link>
          <span className="text-ui text-paper/70">No account needed</span>
        </div>
      </div>
    </section>
  );
}
