"use client";

import { useMemo, useState } from "react";
import { ATTENTION, dueInWords } from "@/lib/labels";
import type { Attention, DocumentDetails, Finding } from "@/lib/types";
import { CopyIcon, ExternalIcon } from "../../icons";

/**
 * Left column: the briefing. What this is, who's involved, the numbers, how
 * many things deserve attention — and every question worth asking, collected
 * in one place and ready to paste into a reply. ("Act", not just "read".)
 */
export default function ReadingSummary({ doc, findings, onSegment }: { doc: DocumentDetails; findings: Finding[]; onSegment: (s: number) => void }) {
  const o = doc.overview ?? {};
  const [copied, setCopied] = useState(false);

  const counts = useMemo(() => {
    const c: Record<Attention, number> = { high: 0, review: 0, info: 0 };
    findings.forEach((f) => { c[f.attention] += 1; });
    return c;
  }, [findings]);

  const questions = useMemo(() => {
    const seen = new Set<string>();
    return findings
      .filter((f) => f.attention !== "info")
      .flatMap((f) => f.questions)
      .filter((q) => (seen.has(q) ? false : (seen.add(q), true)))
      .slice(0, 10);
  }, [findings]);

  const copy = async () => {
    await navigator.clipboard.writeText(questions.map((q, i) => `${i + 1}. ${q}`).join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const facts = [...(o.key_dates ?? []), ...(o.amounts ?? [])].filter((k) => k.label && k.value);

  return (
    <div className="space-y-9">
      <section>
        <p className="meta">{o.material_kind || "Reading summary"}</p>
        {o.summary && <p className="serif mt-3 text-read leading-[1.6] text-ink">{o.summary}</p>}
        {(o.reader_position || doc.reader) && (
          <p className="mt-3 text-caption text-ink-3">
            Read from the perspective of <span className="text-ink-2">{doc.reader || o.reader_position}</span>.
          </p>
        )}
      </section>

      <section aria-label="Findings by attention level" className="grid grid-cols-3 gap-4">
        {(["high", "review", "info"] as Attention[]).map((k) => (
          <div key={k} className="py-1">
            <p className={`display text-figure leading-none ${ATTENTION[k].tone}`}>{counts[k]}</p>
            <p className="mt-1.5 text-label leading-tight text-ink-2">{ATTENTION[k].label}</p>
          </div>
        ))}
      </section>

      {questions.length > 0 && (
        <section>
          <div className="flex items-baseline justify-between">
            <h3 className="meta">Questions to ask before you agree</h3>
            <button onClick={copy} className="inline-flex items-center gap-1.5 text-label text-ink-2 hover:text-ink">
              <CopyIcon className="h-3.5 w-3.5" /> {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <ol className="mt-3 space-y-2.5">
            {questions.map((q, i) => (
              <li key={q} className="grid grid-cols-[1.4rem_1fr] text-ui leading-snug text-ink">
                <span className="font-mono text-label text-vermilion">{i + 1}</span>{q}
              </li>
            ))}
          </ol>
        </section>
      )}

      {facts.length > 0 && (
        <section>
          <h3 className="meta">Key terms</h3>
          <dl className="mt-3">
            {facts.slice(0, 10).map((k, i) => (
              <div key={i} className="flex items-baseline py-1.5 text-caption">
                <dt className="text-ink-2">{k.label}</dt>
                <span className="leader" aria-hidden />
                <dd className="text-right">
                  {k.segment >= 0 ? (
                    <button onClick={() => onSegment(k.segment)} className="text-ink underline decoration-stone decoration-dotted underline-offset-4 hover:decoration-ink">
                      {k.value}
                    </button>
                  ) : k.value}
                  {(() => {
                    const due = dueInWords(k.value);
                    return due && !due.passed ? <span className={`block text-label ${due.soon ? "font-medium text-vermilion-deep" : "text-ink-3"}`}>{due.words}</span> : null;
                  })()}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {!!o.parties?.length && (
        <section>
          <h3 className="meta">Who&rsquo;s involved</h3>
          <ul className="mt-3 space-y-1.5 text-ui">
            {o.parties.map((p, i) => (
              <li key={i}><span className="text-ink">{p.name || "Unnamed"}</span>{p.role && <span className="text-ink-3"> — {p.role}</span>}</li>
            ))}
          </ul>
        </section>
      )}

      {(!!o.referenced_documents?.length || !!o.referenced_links?.length) && (
        <section className="border-l-2 border-ochre pl-4">
          <h3 className="meta text-ochre">Refers to material you haven&rsquo;t added</h3>
          <p className="mt-1.5 text-caption text-ink-2">
            Terms often live one click away. Add these to see the whole picture — then compare them together.
          </p>
          <ul className="mt-2 space-y-1 text-caption">
            {o.referenced_documents?.map((d) => <li key={d} className="text-ink">{d}</li>)}
            {o.referenced_links?.slice(0, 6).map((l) => (
              <li key={l.url}>
                <a href={l.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-ink underline decoration-stone underline-offset-2">
                  {l.text} <ExternalIcon className="h-3 w-3" />
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {o.jurisdiction && (
        <p className="text-caption text-ink-3">
          Applicable law: <span className="text-ink-2">{o.jurisdiction}</span>
          {o.jurisdiction_basis && <> ({o.jurisdiction_basis})</>}. Legal context shown is general, not advice.
        </p>
      )}
    </div>
  );
}
