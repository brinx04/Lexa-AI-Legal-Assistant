"use client";

import { type ReactNode, useEffect, useMemo, useState } from "react";
import { ATTENTION } from "@/lib/labels";
import type { Attention, Citation, DocumentDetails, ReportReason, Segment } from "@/lib/types";
import CoverageNotice from "./CoverageNotice";
import FindingCard from "./FindingCard";
import ReadingSummary from "./ReadingSummary";
import SourceView, { segmentLabel } from "./SourceView";

type Pane = "summary" | "findings" | "source" | "ask";

/**
 * A finished reading: summary, text and findings side by side. Used by the
 * signed-in workspace and by the public samples, so a sample is the real thing.
 */
export default function Reading({ doc, segments, busy = false, onRetry = () => {}, onReport, ask }: {
  doc: DocumentDetails;
  segments: Segment[];
  busy?: boolean;
  onRetry?: () => void;
  onReport?: (ordinal: number, reason: ReportReason | null) => Promise<void>;
  ask: (onCite: (c: Citation) => void) => ReactNode;
}) {
  const [active, setActive] = useState<number | null>(null);
  const [rightTab, setRightTab] = useState<"findings" | "ask">("findings");
  const [pane, setPane] = useState<Pane>("findings");
  const [cited, setCited] = useState<Set<number>>(new Set());

  const findings = doc.findings;
  const grouped = useMemo(() => {
    const g: Record<Attention, typeof findings> = { high: [], review: [], info: [] };
    findings.forEach((f) => g[f.attention].push(f));
    return g;
  }, [findings]);

  const scrollTo = (elId: string) => {
    // A card is often taller than the screen, so show its beginning. A sentence reads best in the middle.
    const block = elId.startsWith("f-") ? "start" : "center";
    requestAnimationFrame(() => document.getElementById(elId)?.scrollIntoView({ behavior: "smooth", block }));
  };

  /** Open a finding. Where text and findings are side by side, also bring its sentence into view. */
  function open(ordinal: number) {
    setActive(ordinal);
    setRightTab("findings");
    setPane("findings");
    if (window.innerWidth >= 1280) showEvidence(ordinal);
    else setTimeout(() => scrollTo(`f-${ordinal}`), 50);
  }

  /** Bring a finding's sentence into view. On narrow screens this switches to the text. */
  function showEvidence(ordinal: number) {
    setActive(ordinal);
    if (window.innerWidth < 1280) setPane("source");
    setTimeout(() => scrollTo(document.getElementById(`ev-${ordinal}`) ? `ev-${ordinal}` : `f-${ordinal}`), 50);
  }

  /** Go to a finding's card, from the text or from a related finding. */
  function goTo(ordinal: number) {
    setActive(ordinal);
    setRightTab("findings");
    setPane("findings");
    setTimeout(() => scrollTo(`f-${ordinal}`), 50);
  }

  // Deep link from the tracker, or a shared sample: …#f-3
  useEffect(() => {
    if (!doc.findings.length) return;
    const m = window.location.hash.match(/^#f-(\d+)$/);
    if (!m) return;
    const timer = setTimeout(() => open(Number(m[1])), 0);
    return () => clearTimeout(timer);
  }, [doc.findings.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const showSegment = (s: number) => {
    setCited(new Set([s]));
    if (window.innerWidth < 1280) setPane("source");
    setTimeout(() => scrollTo(`seg-${s}`), 50);
  };
  const onCite = (c: Citation) => showSegment(c.segment);

  const findingsList = (
    <div>
      {findings.length === 0 ? (
        <p className="serif px-5 py-8 text-read italic text-ink-3">
          Lexa didn&rsquo;t find commitments in this material that it could trace to the text. That isn&rsquo;t a guarantee there are none.
        </p>
      ) : (
        (["high", "review", "info"] as Attention[]).map((level) =>
          grouped[level].length ? (
            <section key={level} aria-label={ATTENTION[level].label}>
              <h3 className={`meta sticky top-0 z-10 flex items-center justify-between bg-paper px-5 py-2.5 ${ATTENTION[level].tone}`}>
                {ATTENTION[level].label}<span className="font-mono">{grouped[level].length}</span>
              </h3>
              {grouped[level].map((f) => (
                <FindingCard
                  key={f.id}
                  f={f}
                  open={active === f.ordinal}
                  onToggle={() => (active === f.ordinal ? setActive(null) : open(f.ordinal))}
                  onShowEvidence={() => showEvidence(f.ordinal)}
                  onJump={goTo}
                  titleOf={(o) => findings.find((x) => x.ordinal === o)?.title}
                  onReport={onReport && ((reason) => onReport(f.ordinal, reason))}
                />
              ))}
            </section>
          ) : null,
        )
      )}
    </div>
  );

  const tabs: { key: Pane; label: string }[] = [
    { key: "findings", label: `Findings${findings.length ? ` (${findings.length})` : ""}` },
    { key: "summary", label: "Summary" },
    { key: "source", label: "Text" },
    { key: "ask", label: "Ask" },
  ];

  return (
      <>
        {doc.run && <CoverageNotice coverage={doc.run.coverage} busy={busy} onRetry={onRetry} onShowSegment={showSegment}
          labelOf={(n) => { const s = segments.find((x) => x.ordinal === n); return s ? segmentLabel(s) : `S${n}`; }} />}
        {/* Narrow screens: one pane at a time */}
        <div role="tablist" aria-label="Workspace panes" className="sticky top-14 z-30 -mx-4 flex gap-5 border-b rule bg-paper px-4 pt-3 xl:hidden">
          {tabs.map((t) => (
            <button key={t.key} role="tab" aria-selected={pane === t.key} onClick={() => setPane(t.key)}
              className={`relative pb-2.5 text-ui ${pane === t.key ? "text-ink" : "text-ink-3"}`}>
              {t.label}
              {pane === t.key && <span className="absolute inset-x-0 -bottom-px h-[2px] bg-ink" />}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-12 gap-x-8 pb-16 xl:pt-8">
          <aside className={`col-span-12 xl:col-span-3 ${pane === "summary" ? "block py-8" : "hidden"} xl:block xl:py-0`}>
            <div className="scroll-quiet xl:sticky xl:top-[5.5rem] xl:max-h-[calc(100svh-7rem)] xl:overflow-y-auto xl:pr-2">
              <ReadingSummary doc={doc} findings={findings} onSegment={showSegment} />
            </div>
          </aside>

          <section className={`col-span-12 xl:col-span-5 ${pane === "source" ? "block py-6" : "hidden"} xl:block xl:py-0`}>
            <SourceView segments={segments} unread={doc.run?.coverage.unread_segments} findings={findings} active={active} citations={cited} onSelect={goTo} />
          </section>

          <aside className={`col-span-12 xl:col-span-4 ${pane === "findings" || pane === "ask" ? "block" : "hidden"} xl:block`}>
            <div className="xl:sticky xl:top-[5.5rem] xl:flex xl:h-[calc(100svh-7rem)] xl:flex-col">
              <div role="tablist" aria-label="Findings or questions" className="hidden gap-5 border-b rule xl:flex">
                {(["findings", "ask"] as const).map((t) => (
                  <button key={t} role="tab" aria-selected={rightTab === t} onClick={() => setRightTab(t)}
                    className={`relative pb-2.5 text-ui ${rightTab === t ? "text-ink" : "text-ink-3 hover:text-ink"}`}>
                    {t === "findings" ? `Findings · ${findings.length}` : "Ask Lexa"}
                    {rightTab === t && <span className="absolute inset-x-0 -bottom-px h-[2px] bg-vermilion" />}
                  </button>
                ))}
              </div>
              <div className={`scroll-quiet xl:flex-1 xl:overflow-y-auto ${pane === "findings" ? "block" : "hidden"} ${rightTab === "findings" ? "xl:block" : "xl:hidden"}`}>
                {findingsList}
                <p className="px-5 py-6 text-label leading-relaxed text-ink-3">
                  Every finding quotes the source, and Lexa checks that the quote exists before showing it. Lexa explains; it
                  doesn&rsquo;t give legal advice.
                </p>
              </div>
              <div className={`${pane === "ask" ? "block h-[70svh]" : "hidden"} ${rightTab === "ask" ? "xl:block xl:h-auto xl:min-h-0 xl:flex-1" : "xl:hidden"}`}>
                {ask(onCite)}
              </div>
            </div>
          </aside>
        </div>
      </>
  );
}
