"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useLive } from "@/components/app/Live";
import { ApiError, getCompare, listCompares, listDocuments, startCompare } from "@/lib/api";
import { ATTENTION, friendlyDate } from "@/lib/labels";
import type { CrossResult, DocumentMeta } from "@/lib/types";
import Quote from "@/components/Quote";

const KIND: Record<string, { label: string; tone: string }> = {
  conflict: { label: "Conflict", tone: "text-vermilion-deep" },
  dependency: { label: "Depends on", tone: "text-ochre" },
  gap: { label: "Gap", tone: "text-ochre" },
  overlap: { label: "Overlap", tone: "text-moss-deep" },
};

export default function ComparePage() {
  const { version, bump } = useLive();
  const [docs, setDocs] = useState<DocumentMeta[]>([]);
  const [history, setHistory] = useState<CrossResult[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [current, setCurrent] = useState<CrossResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    Promise.all([listDocuments().catch((): DocumentMeta[] => []), listCompares().catch((): CrossResult[] => [])]).then(([d, h]) => {
      if (!live) return;
      setDocs(d.filter((x) => x.status === "COMPLETED" && !x.legacy));
      setHistory(h);
    });
    return () => { live = false; };
  }, [version]);

  // Keep a running comparison fresh (events bump `version`; also poll slowly as a fallback).
  useEffect(() => {
    if (!current || current.status !== "RUNNING") return;
    const tick = () => getCompare(current.id).then(setCurrent).catch(() => {});
    void tick();
    const t = setInterval(tick, 5000);
    return () => clearInterval(t);
  }, [current?.id, current?.status, version]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = (id: string) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length >= 5 ? p : [...p, id]));

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setCurrent(await startCompare(picked));
      bump();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't start the comparison.");
    } finally {
      setBusy(false);
    }
  };

  const nameOf = useMemo(() => new Map(docs.map((d) => [d.document_id, d.filename])), [docs]);

  return (
    <div className="mx-auto max-w-[1400px] px-4 pb-24 pt-10 md:px-8">
      <p className="meta">Compare</p>
      <h1 className="display mt-3 text-[clamp(2.2rem,4vw,3.4rem)]">
        Read documents <span className="italic">together.</span>
      </h1>
      <p className="mt-3 max-w-2xl text-body text-ink-2">
        An offer letter, the handbook it mentions, and the email that changed it. Lexa looks for where they conflict, depend on
        each other, or leave something unsaid — quoting both sides.
      </p>

      <div className="mt-10 grid grid-cols-12 gap-8">
        <section className="col-span-12 lg:col-span-4" aria-labelledby="pick">
          <h2 id="pick" className="meta flex justify-between pb-2">
            <span>Choose 2–5 documents</span><span className="font-mono">{picked.length}/5</span>
          </h2>
          {docs.length < 2 ? (
            <p className="serif py-6 text-body italic text-ink-3">
              You need at least two finished readings. <Link href="/app" className="link not-italic">Add documents on your Desk.</Link>
            </p>
          ) : (
            <ul>
              {docs.map((d) => {
                const on = picked.includes(d.document_id);
                return (
                  <li key={d.document_id}>
                    <label className="flex cursor-pointer items-start gap-3 py-3">
                      <input type="checkbox" checked={on} onChange={() => toggle(d.document_id)} className="mt-1.5 accent-[var(--color-ink)]" />
                      <span>
                        <span className="serif block text-read leading-tight">{d.filename}</span>
                        <span className="text-caption text-ink-3">{d.material_kind ?? ""}</span>
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
          <button onClick={run} disabled={busy || picked.length < 2} className="btn btn-ink mt-5 w-full">
            {busy ? "Starting…" : "Compare these"}
          </button>
          {error && <p role="alert" className="mt-3 text-caption text-vermilion-deep">{error}</p>}

          {history.length > 0 && (
            <div className="mt-10">
              <h3 className="meta pb-2">Earlier comparisons</h3>
              <ul>
                {history.map((h) => (
                  <li key={h.id}>
                    <button onClick={() => setCurrent(h)} className={`w-full py-3 text-left text-caption ${current?.id === h.id ? "text-ink" : "text-ink-2 hover:text-ink"}`}>
                      {h.document_ids.map((id) => nameOf.get(id) ?? "Deleted document").join(" · ")}
                      <span className="meta block text-label">{friendlyDate(h.created_at)} · {h.status.toLowerCase()}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>

        <section className="col-span-12 lg:col-span-8" aria-live="polite">
          {!current ? (
            <div className="sheet grid min-h-[320px] place-items-center p-10 text-center">
              <p className="serif max-w-md text-lead italic text-ink-3">Pick the documents that belong together, and the comparison will appear here.</p>
            </div>
          ) : current.status === "RUNNING" ? (
            <div className="sheet p-10" role="status">
              <p className="meta">Reading together</p>
              <p className="serif mt-2 text-title">Cross-checking {current.document_ids.length} documents…</p>
              <div className="mt-6 h-[2px] overflow-hidden bg-paper-3"><div className="h-full w-1/3 animate-[slide_1.6s_ease-in-out_infinite] bg-vermilion" /></div>
            </div>
          ) : current.status === "FAILED" || !current.result ? (
            <div className="sheet p-10">
              <p className="meta text-vermilion-deep">Couldn&rsquo;t finish</p>
              <p className="serif mt-2 text-subhead">{current.error ?? "The comparison didn't complete. Please try again."}</p>
            </div>
          ) : (
            <article className="sheet p-6 md:p-10">
              <p className="meta">{current.result.documents.map((d) => `${d.label}: ${d.filename}`).join("  ·  ")}</p>
              <p className="serif mt-4 text-lead leading-relaxed">{current.result.overview}</p>
              {current.result.items.length === 0 ? (
                <p className="mt-8 text-ui text-ink-3">No conflicts, dependencies or gaps that Lexa could trace to the text. That isn&rsquo;t a guarantee there are none.</p>
              ) : (
                <ol className="mt-10 space-y-10">
                  {current.result.items.map((it, i) => (
                    <li key={i}>
                      <p className="flex items-baseline gap-3">
                        <span className={`meta text-label ${KIND[it.kind]?.tone ?? ""}`}>{KIND[it.kind]?.label ?? it.kind}</span>
                        <span className={`meta text-label ${ATTENTION[it.attention].tone}`}>{ATTENTION[it.attention].short}</span>
                      </p>
                      <h3 className="serif mt-2 text-subhead leading-snug">{it.title}</h3>
                      <p className="mt-2 text-ui leading-relaxed text-ink-2">{it.explanation}</p>
                      <div className="mt-4 grid gap-3 md:grid-cols-2">
                        {it.refs.map((r, k) => (
                          <Link key={k} href={`/app/d/${r.document_id}`} className="group block min-w-0 pl-3">
                            <span className="meta block text-label">{r.filename} · S{r.segment}{r.verified ? " · verified" : ""}</span>
                            <Quote className="serif mt-1 text-ui italic text-ink-2 group-hover:text-ink">{r.quote}</Quote>
                          </Link>
                        ))}
                      </div>
                      {it.questions.length > 0 && (
                        <ul className="mt-4 space-y-1">
                          {it.questions.map((q) => <li key={q} className="pl-3"><Quote className="serif text-body">{q}</Quote></li>)}
                        </ul>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </article>
          )}
        </section>
      </div>
    </div>
  );
}
