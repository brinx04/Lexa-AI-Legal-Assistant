"use client";

import { Fragment, useMemo } from "react";
import type { Attention, Finding, Segment } from "@/lib/types";

const RANK: Record<Attention, number> = { high: 0, review: 1, info: 2 };
const MARK: Record<Attention, string> = { high: "mark-high", review: "mark-review", info: "mark-info" };

export const segmentLabel = (s: Segment) => (s.section_label ? `§${s.section_label}` : `S${s.ordinal}`);

interface Range { start: number; end: number; findings: Finding[] }

/** Split possibly-overlapping evidence ranges into non-overlapping pieces. */
function piecesFor(text: string, ranges: Range[]) {
  const cuts = new Set<number>([0, text.length]);
  ranges.forEach((r) => { cuts.add(r.start); cuts.add(r.end); });
  const points = [...cuts].sort((a, b) => a - b);
  const out: { start: number; end: number; findings: Finding[]; endsHere: Finding[] }[] = [];
  for (let i = 0; i < points.length - 1; i++) {
    const [s, e] = [points[i], points[i + 1]];
    if (s === e) continue;
    const covering = ranges.filter((r) => r.start <= s && r.end >= e).flatMap((r) => r.findings);
    const endsHere = ranges.filter((r) => r.end === e).flatMap((r) => r.findings);
    out.push({ start: s, end: e, findings: covering.sort((a, b) => RANK[a.attention] - RANK[b.attention]), endsHere });
  }
  return out;
}

/**
 * The original material, set like a page, with every piece of evidence
 * marked in the colour of its finding and numbered like a footnote.
 */
export default function SourceView({
  segments,
  unread = [],
  findings,
  active,
  citations,
  onSelect,
}: {
  segments: Segment[];
  /** Ranges the analysis couldn't check: no marks there doesn't mean nothing is there. */
  unread?: [number, number][];
  findings: Finding[];
  active: number | null;
  citations: Set<number>;
  onSelect: (ordinal: number) => void;
}) {
  const bySegment = useMemo(() => {
    const map = new Map<number, Range[]>();
    findings.forEach((f) =>
      f.evidence.forEach((ev) => {
        if (ev.segment == null || ev.char_start == null || ev.char_end == null) return;
        const list = map.get(ev.segment) ?? [];
        list.push({ start: ev.char_start, end: ev.char_end, findings: [f] });
        map.set(ev.segment, list);
      }),
    );
    return map;
  }, [findings]);

  // Show a heading / page divider only where it changes. New readings keep the
  // heading inside the text itself, so it isn't repeated.
  const markers = useMemo(() => {
    type Acc = { out: { heading: boolean; page: boolean }[]; heading: string | null; page: number | null };
    return segments.reduce<Acc>(
      (acc, seg) => ({
        out: [...acc.out, { heading: !!seg.heading && seg.heading !== acc.heading && !seg.text.includes(seg.heading), page: seg.page != null && seg.page !== acc.page }],
        heading: seg.heading ?? acc.heading,
        page: seg.page ?? acc.page,
      }),
      { out: [], heading: null, page: null },
    ).out;
  }, [segments]);

  return (
    <article className="sheet grain relative px-6 py-10 sm:px-12 md:px-14" aria-label="Original text with evidence marked">
      <p className="meta mb-10">Original text · marks show the evidence behind each finding</p>
      <div className="serif text-read leading-[1.75] text-ink">
        {segments.map((seg, idx) => {
          const showHeading = markers[idx].heading;
          const showPage = markers[idx].page;
          const ranges = bySegment.get(seg.ordinal) ?? [];
          const cited = citations.has(seg.ordinal);
          const unchecked = unread.some(([a, b]) => seg.ordinal >= a && seg.ordinal <= b);
          return (
            <Fragment key={seg.ordinal}>
              {showPage && seg.page! > 1 && (
                <div className="my-8 flex items-center gap-3" aria-label={`Page ${seg.page}`}>
                  <span className="h-px flex-1 bg-rule" />
                  <span className="meta text-label">p. {seg.page}</span>
                  <span className="h-px flex-1 bg-rule" />
                </div>
              )}
              {showHeading && <h3 className="mb-3 mt-8 font-sans text-caption font-semibold uppercase tracking-[0.06em] text-ink-2">{seg.heading}</h3>}
              <div id={`seg-${seg.ordinal}`} className={`group relative mb-4 scroll-mt-28 whitespace-pre-wrap ${cited ? "bg-ochre/8 -mx-3 px-3" : ""} ${unchecked ? "border-l-2 border-dashed border-ochre pl-3" : ""}`}>
                {unchecked && <span className="meta mb-1 block text-label text-ochre">Not checked</span>}
                <span className="meta absolute -left-11 top-1 hidden w-9 text-right text-ink-3 md:block" aria-hidden>
                  {segmentLabel(seg)}
                </span>
                {ranges.length === 0
                  ? seg.text
                  : piecesFor(seg.text, ranges).map((p) => {
                      const slice = seg.text.slice(p.start, p.end);
                      if (!p.findings.length) return <Fragment key={p.start}>{slice}</Fragment>;
                      const top = p.findings[0];
                      const isActive = p.findings.some((f) => f.ordinal === active);
                      return (
                        <Fragment key={p.start}>
                          <mark
                            id={p.endsHere.length ? `ev-${p.endsHere[0].ordinal}` : undefined}
                            role="button"
                            tabIndex={0}
                            data-active={isActive}
                            onClick={() => onSelect(top.ordinal)}
                            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(top.ordinal); } }}
                            aria-label={`Evidence for finding ${top.ordinal + 1}: ${top.title}`}
                            className={`mark ${MARK[top.attention]} scroll-mt-32 text-inherit`}
                          >
                            {slice}
                          </mark>
                          {p.endsHere.map((f) => (
                            <sup key={f.ordinal} className={`mark-note ${MARK[f.attention]}`} aria-hidden>{f.ordinal + 1}</sup>
                          ))}
                        </Fragment>
                      );
                    })}
              </div>
            </Fragment>
          );
        })}
      </div>
    </article>
  );
}
