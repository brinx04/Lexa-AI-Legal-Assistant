"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ApiError, deleteDocument, getDocument, getSource, reanalyse } from "@/lib/api";
import { ATTENTION, SOURCE_KIND, friendlyDate } from "@/lib/labels";
import type { Attention, Citation, DocumentDetails, Segment } from "@/lib/types";
import { BackIcon, RefreshIcon, TrashIcon } from "../../icons";
import ConfirmButton from "../ConfirmButton";
import { useLive } from "../Live";
import AskPanel from "./AskPanel";
import CoverageNotice from "./CoverageNotice";
import FindingCard from "./FindingCard";
import ReadingSummary from "./ReadingSummary";
import SourceView, { segmentLabel } from "./SourceView";
import StageProgress from "./StageProgress";
import Quote from "@/components/Quote";

type Pane = "summary" | "findings" | "source" | "ask";

export default function Workspace({ id }: { id: string }) {
  const router = useRouter();
  const { versionFor, bump } = useLive();
  const docVersion = versionFor(id);
  const [reloadKey, setReloadKey] = useState(0);
  const [doc, setDoc] = useState<DocumentDetails | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<number | null>(null);
  const [rightTab, setRightTab] = useState<"findings" | "ask">("findings");
  const [pane, setPane] = useState<Pane>("findings");
  const [cited, setCited] = useState<Set<number>>(new Set());
  const [busyAction, setBusyAction] = useState(false);

  // (Re)load when the id changes, when an event concerns this document
  // (or on reconnect/poll), or after an action here.
  useEffect(() => {
    let live = true;
    getDocument(id)
      .then(async (d) => {
        const segs = d.status === "COMPLETED" || d.findings.length ? (await getSource(id)).segments : null;
        if (!live) return;
        setDoc(d);
        if (segs) setSegments(segs);
        setError(null);
      })
      .catch((e) => {
        if (live) setError(e instanceof ApiError && e.status === 404 ? "This document doesn't exist or isn't yours." : "Couldn't load this document.");
      });
    return () => { live = false; };
  }, [id, docVersion, reloadKey]);
  const load = () => setReloadKey((k) => k + 1);

  const readAgain = async () => {
    setBusyAction(true);
    try { await reanalyse(id); bump(); load(); } catch (e) { setError(e instanceof ApiError ? e.message : "Couldn't start a new reading."); }
    finally { setBusyAction(false); }
  };

  // Deep link from the tracker: /app/d/:id#f-3
  useEffect(() => {
    if (!doc?.findings.length) return;
    const m = window.location.hash.match(/^#f-(\d+)$/);
    if (m) select(Number(m[1]), "card");
  }, [doc?.findings.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const findings = useMemo(() => doc?.findings ?? [], [doc]);
  const grouped = useMemo(() => {
    const g: Record<Attention, typeof findings> = { high: [], review: [], info: [] };
    findings.forEach((f) => g[f.attention].push(f));
    return g;
  }, [findings]);

  const scrollTo = (elId: string) => {
    requestAnimationFrame(() => document.getElementById(elId)?.scrollIntoView({ behavior: "smooth", block: "center" }));
  };

  /** Select a finding and bring both sides into view. */
  function select(ordinal: number, from: "card" | "source") {
    setActive(ordinal);
    if (from === "source") {
      setRightTab("findings");
      setPane("findings");
      scrollTo(`f-${ordinal}`);
    } else {
      const evId = `ev-${ordinal}`;
      if (window.innerWidth < 1280) setPane("source");
      setTimeout(() => scrollTo(document.getElementById(evId) ? evId : `f-${ordinal}`), 50);
    }
  }

  const showSegment = (s: number) => {
    setCited(new Set([s]));
    if (window.innerWidth < 1280) setPane("source");
    setTimeout(() => scrollTo(`seg-${s}`), 50);
  };
  const onCite = (c: Citation) => showSegment(c.segment);

  if (error) {
    return (
      <div className="mx-auto max-w-xl px-6 py-24 text-center">
        <p className="serif text-title">{error}</p>
        <Link href="/app" className="btn btn-line mt-8">Back to your Desk</Link>
      </div>
    );
  }
  if (!doc) {
    return <div className="mx-auto max-w-[1600px] px-8 py-10"><div className="h-10 w-1/2 animate-pulse bg-paper-2" /><div className="mt-8 h-96 animate-pulse bg-paper-2" /></div>;
  }

  const processing = doc.status === "PENDING" || doc.status === "PROCESSING";
  const failed = doc.status === "FAILED";
  // A failed second reading doesn't take away the first one.
  const ready = !processing && !!doc.run;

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
                  onToggle={() => (active === f.ordinal ? setActive(null) : select(f.ordinal, "card"))}
                  onShowEvidence={() => select(f.ordinal, "card")}
                  onJump={(o) => select(o, "source")}
                  titleOf={(o) => findings.find((x) => x.ordinal === o)?.title}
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
    <div className="mx-auto max-w-[1600px] px-4 md:px-8">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 pb-6 pt-6">
        <div className="min-w-0">
          <Link href="/app" className="meta inline-flex items-center gap-1.5 text-label hover:text-ink"><BackIcon className="h-3 w-3" /> Desk</Link>
          <h1 className="display mt-1 truncate py-1 text-[clamp(1.9rem,3vw,2.8rem)]">{doc.filename}</h1>
          <p className="meta mt-2 flex flex-wrap gap-x-4 gap-y-1 text-label">
            <span>{SOURCE_KIND[doc.source_kind] ?? "File"}</span>
            {doc.page_count ? <span>{doc.page_count} page{doc.page_count > 1 ? "s" : ""}</span> : null}
            {doc.run && <span>Read {friendlyDate(doc.run.created_at)}</span>}
            {doc.run && <span title={`Pipeline ${doc.run.pipeline_version} · prompts ${doc.run.prompt_version} · ${doc.run.model ?? ""}`}>v{doc.run.pipeline_version}</span>}
            {doc.runs.length > 1 && <span>{doc.runs.length} readings</span>}
            {doc.source_url && <a href={doc.source_url} target="_blank" rel="noopener noreferrer" className="underline">source</a>}
          </p>
        </div>
        <div className="flex items-center gap-1">
          {(ready || failed) && !doc.legacy && (
            <button
              disabled={busyAction}
              onClick={readAgain}
              className="btn btn-quiet btn-sm"
            >
              <RefreshIcon className="h-3.5 w-3.5" /> Read again
            </button>
          )}
          <ConfirmButton
            label="Delete"
            onConfirm={async () => { await deleteDocument(id); router.push("/app"); }}
            className="btn btn-quiet btn-sm"
          >
            <TrashIcon className="h-3.5 w-3.5" /> Delete
          </ConfirmButton>
        </div>
      </div>

      {processing && <div className="py-14"><StageProgress stage={doc.stage} /></div>}

      {failed && ready && (
        <p role="alert" className="mb-6 border-l-2 border-vermilion pl-4 text-ui text-ink-2">
          The last attempt to read this again didn&rsquo;t finish: {doc.error_message || "something went wrong."} You&rsquo;re seeing the earlier reading.
        </p>
      )}

      {failed && !ready && (
        <div className="mx-auto max-w-2xl py-16">
          <p className="meta text-vermilion-deep">Couldn&rsquo;t finish reading</p>
          <p className="serif mt-3 text-title leading-snug">{doc.error_message || "Something went wrong while reading this material."}</p>
          <p className="mt-4 text-ui text-ink-2">If the text was already extracted, &ldquo;Read again&rdquo; will retry without uploading. Otherwise, add it again from your Desk.</p>
        </div>
      )}

      {doc.legacy_result && !doc.run && (
        <div className="mx-auto max-w-3xl py-12">
          <p className="border-l-2 border-ochre pl-4 text-ui text-ink-2">
            This was read by an earlier version of Lexa, before findings were linked to evidence. Add it again to get a full reading.
          </p>
          {doc.legacy_result.summary && <p className="serif mt-8 text-read leading-relaxed">{doc.legacy_result.summary}</p>}
          <ul className="mt-8 space-y-6">
            {doc.legacy_result.red_flags.map((r, i) => (
              <li key={i}>
                <p className="serif text-lead">{r.issue}</p>
                <p className="mt-1 text-ui text-ink-2">{r.reasoning}</p>
                {r.clause_reference && <p className="mt-2 pl-3"><Quote className="serif text-ui italic text-ink-3">{r.clause_reference}</Quote></p>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {ready && (
        <>
          {doc.run && <CoverageNotice coverage={doc.run.coverage} busy={busyAction} onRetry={readAgain} onShowSegment={showSegment}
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
              <SourceView segments={segments} unread={doc.run?.coverage.unread_segments} findings={findings} active={active} citations={cited} onSelect={(o) => select(o, "source")} />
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
                  <AskPanel documentId={id} enabled={ready && segments.length > 0} onCite={onCite} />
                </div>
              </div>
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
