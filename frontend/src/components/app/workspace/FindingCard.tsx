"use client";

import { forwardRef } from "react";
import { ATTENTION, ATTRIBUTE_LABELS, CONFIDENCE, RELATION_LABELS, dueInWords } from "@/lib/labels";
import type { Finding, ReportReason } from "@/lib/types";
import { ExternalIcon } from "../../icons";
import Quote from "@/components/Quote";
import ReportFinding from "./ReportFinding";

const BAR: Record<Finding["attention"], string> = { high: "bg-vermilion", review: "bg-ochre", info: "bg-moss" };

/**
 * A finding, written like a margin note: what we found, in plain words,
 * tied to its evidence. Expanded, it answers the user's real questions —
 * why it matters, what's unclear, what to ask — in that order.
 */
const FindingCard = forwardRef<HTMLDivElement, {
  f: Finding;
  open: boolean;
  onToggle: () => void;
  onShowEvidence: () => void;
  onJump: (ordinal: number) => void;
  titleOf: (ordinal: number) => string | undefined;
  onReport?: (reason: ReportReason | null) => Promise<void>;
}>(function FindingCard({ f, open, onToggle, onShowEvidence, onJump, titleOf, onReport }, ref) {
  const tone = ATTENTION[f.attention];
  const attrs = Object.entries(f.attributes).filter(([, v]) => v);
  return (
    <div ref={ref} id={`f-${f.ordinal}`} className={`relative mb-1 scroll-mt-28 transition-colors ${open ? "bg-sheet shadow-sheet" : "hover:bg-sheet/60"}`}>
      <span className={`absolute left-0 top-0 h-full w-[3px] ${BAR[f.attention]} ${open || f.attention === "high" ? "opacity-100" : "opacity-45"}`} />
      <button onClick={onToggle} aria-expanded={open} className="w-full py-4 pl-5 pr-4 text-left">
        <span className="flex items-baseline gap-3">
          <span className={`font-mono text-label ${tone.tone}`}>{String(f.ordinal + 1).padStart(2, "0")}</span>
          <span className="flex-1">
            <span className="meta block text-label">{f.category_plain}</span>
            <span className="serif mt-1 block text-lead leading-snug text-ink">{f.title}</span>
            {!open && f.plain_explanation && <span className="mt-1.5 line-clamp-2 block text-ui leading-relaxed text-ink-2">{f.plain_explanation}</span>}
          </span>
          <span aria-hidden className={`font-mono text-label text-ink-3 transition-transform ${open ? "rotate-90" : ""}`}>›</span>
        </span>
      </button>

      {open && (
        <div className="animate-rise space-y-5 pb-6 pl-[3.1rem] pr-5 text-ui leading-relaxed">
          {f.plain_explanation && <p className="text-ink">{f.plain_explanation}</p>}

          {f.evidence.length > 0 ? (
            <div className="space-y-2">
              {f.evidence.map((ev, i) => (
                <button key={i} onClick={onShowEvidence} className="group block w-full pl-3 text-left">
                  <Quote className="serif text-body italic text-ink-2 group-hover:text-ink">{ev.quote}</Quote>
                  <span className="meta mt-1 block text-label group-hover:text-vermilion-deep">
                    {ev.segment != null ? `Show in text · S${ev.segment}` : "Quoted"} {ev.verified ? "· verified in source" : "· not located"}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <p className="meta text-label">{f.explicitness_label}</p>
          )}

          {Object.keys(f.severity).length === 0 && (
            <p className="border-l-2 border-ochre pl-3 text-ink-2">
              Lexa found this but couldn&rsquo;t weigh how much it matters. Read the original wording closely.
            </p>
          )}

          {f.why_it_matters && (
            <div>
              <p className="meta text-label">Why it matters</p>
              <p className="mt-1 text-ink-2">{f.why_it_matters}</p>
            </div>
          )}

          {attrs.length > 0 && (
            <dl className="grid grid-cols-[8rem_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-caption">
              {attrs.map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-ink-3">{ATTRIBUTE_LABELS[k] ?? k}</dt>
                  <dd className="text-ink [overflow-wrap:anywhere]">{v}{k === "deadline" && <DueTag text={v} />}</dd>
                </div>
              ))}
            </dl>
          )}

          {f.unclear.length > 0 && (
            <div>
              <p className="meta text-label">What&rsquo;s unclear</p>
              <ul className="mt-1.5 space-y-1 text-ink-2">
                {f.unclear.map((u) => <li key={u} className="grid grid-cols-[1rem_1fr]"><span className="text-ochre">?</span>{u}</li>)}
              </ul>
            </div>
          )}

          {f.questions.length > 0 && (
            <div>
              <p className="meta text-label">Worth asking</p>
              <ul className="mt-1.5 space-y-1.5">
                {f.questions.map((q) => <li key={q} className="pl-3"><Quote className="serif text-body text-ink">{q}</Quote></li>)}
              </ul>
            </div>
          )}

          {f.legal_context?.note && (
            <div className="bg-paper-2/70 p-3">
              <p className="meta text-label">General legal context — not advice</p>
              <p className="mt-1 text-caption text-ink-2">{f.legal_context.note}</p>
              {!!f.legal_context.references?.length && (
                <div className="mt-2">
                  <p className="text-label text-ink-3">Related reading (found by keyword search; not checked for relevance):</p>
                  <ul className="mt-1 space-y-0.5">
                    {f.legal_context.references.map((r) => (
                      <li key={r.url}>
                        <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-caption text-ink-2 underline decoration-stone underline-offset-2 hover:text-ink">
                          {r.title} <ExternalIcon className="h-3 w-3" />
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {f.related.length > 0 && (
            <p className="text-caption text-ink-3">
              {f.related.map((r, i) => (
                <span key={r.ordinal}>
                  {i > 0 && " · "}
                  {RELATION_LABELS[r.relation] ?? "see also"}{" "}
                  <button onClick={() => onJump(r.ordinal)} className="text-ink-2 underline decoration-stone underline-offset-2 hover:text-ink">
                    {String(r.ordinal + 1).padStart(2, "0")} {titleOf(r.ordinal)}
                  </button>
                </span>
              ))}
            </p>
          )}

          <p className="flex flex-wrap gap-x-4 gap-y-1 text-label text-ink-3">
            <span>{f.explicitness_label}</span>
            <span>{CONFIDENCE[f.confidence]}</span>
            <span className="font-mono text-label">{f.category_legal}</span>
          </p>
          {onReport && <ReportFinding reported={f.reported ?? null} onReport={onReport} />}
        </div>
      )}
    </div>
  );
});

/** Stated dates get their distance in words; nothing else is dated. */
function DueTag({ text }: { text?: string }) {
  const due = dueInWords(text);
  if (!due) return null;
  return <span className={`ml-2 ${due.passed ? "text-ink-3" : due.soon ? "font-medium text-vermilion-deep" : "text-ink-2"}`}>· {due.words}</span>;
}

export default FindingCard;
