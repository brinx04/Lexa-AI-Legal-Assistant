"use client";

import Link from "next/link";
import { useSession } from "next-auth/react";
import { useEffect, useState } from "react";
import AttentionTally from "@/components/app/AttentionTally";
import Composer from "@/components/app/Composer";
import ConfirmButton from "@/components/app/ConfirmButton";
import { useLive } from "@/components/app/Live";
import { TrashIcon } from "@/components/icons";
import { deleteDocument, getObligations, listDocuments } from "@/lib/api";
import { ATTENTION, SOURCE_KIND, STAGES, dueInWords, explicitDate, friendlyDate, greeting } from "@/lib/labels";
import type { DocumentMeta, Obligation } from "@/lib/types";

function StatusText({ doc }: { doc: DocumentMeta }) {
  if (doc.status === "COMPLETED") {
    return (
      <span className="inline-flex flex-wrap items-center gap-x-2">
        <AttentionTally counts={doc.by_attention} compact />
        {doc.incomplete && <span className="text-caption text-ink-2">Incomplete</span>}
      </span>
    );
  }
  if (doc.status === "FAILED") return <span className="text-caption text-vermilion-deep">Couldn&rsquo;t finish</span>;
  const stage = STAGES.find((s) => s.key === doc.stage);
  return (
    <span className="inline-flex items-center gap-2 text-caption text-ink-2">
      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ochre" />
      {stage?.label ?? "Queued"}…
    </span>
  );
}

const RANK = { high: 0, review: 1, info: 2 } as const;

/** Stated dates still ahead come first (soonest first), then by attention. Nothing is invented. */
function sortTracked(items: Obligation[]): Obligation[] {
  const now = Date.now() - 86_400_000;
  const when = (o: Obligation) => {
    const t = explicitDate(o.deadline)?.getTime();
    return t !== undefined && t >= now ? t : Infinity;
  };
  return [...items].sort((a, b) => when(a) - when(b) || RANK[a.attention] - RANK[b.attention]);
}

export default function Desk() {
  const { data: session } = useSession();
  const { version, bump } = useLive();
  const [docs, setDocs] = useState<DocumentMeta[] | null>(null);
  const [tracked, setTracked] = useState<Obligation[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    Promise.all([listDocuments(), getObligations().catch((): Obligation[] => [])])
      .then(([d, o]) => {
        if (!live) return;
        setDocs(d);
        setTracked(o);
        setLoadError(null);
      })
      .catch((e) => {
        if (!live) return;
        setLoadError(e instanceof Error ? e.message : "Couldn't load your documents.");
        setDocs((prev) => prev ?? []);
      });
    return () => { live = false; };
  }, [version]);

  const firstName = session?.user?.name?.split(" ")[0];

  return (
    <div className="mx-auto max-w-[1600px] px-4 pb-24 pt-10 md:px-8">
      <div className="grid grid-cols-12 gap-x-8 gap-y-12">
        <div className="col-span-12 xl:col-span-8">
          <p className="meta">{greeting()}{firstName ? `, ${firstName}` : ""}</p>
          <h1 className="display mt-3 text-[clamp(2.4rem,4.2vw,3.8rem)]">
            What would you like to <span className="italic">understand?</span>
          </h1>
          <p className="mt-3 max-w-2xl text-body text-ink-2">
            Bring anything with terms in it. Lexa finds the commitments, charges and rights — and shows you the sentence behind each one.
          </p>
          <div className="mt-8"><Composer /></div>
        </div>

        <aside className="col-span-12 xl:col-span-4 xl:pt-[4.6rem]">
          <h2 className="meta flex items-center justify-between pb-2">
            <span>Things to keep track of</span>
            <span className="font-mono text-ink-3">{tracked.length || ""}</span>
          </h2>
          {tracked.length === 0 ? (
            <p className="serif py-6 text-body italic text-ink-3">
              Deadlines, renewals and payments Lexa finds will collect here, across all your documents.
            </p>
          ) : (
            <div className="relative">
              <ul className="scroll-quiet max-h-[520px] space-y-1 overflow-y-auto pb-6">
                {sortTracked(tracked).slice(0, 30).map((o) => {
                  const due = dueInWords(o.deadline);
                  return (
                    <li key={`${o.document_id}-${o.finding_ordinal}`}>
                      <Link href={`/app/d/${o.document_id}#f-${o.finding_ordinal}`} className="group block rounded-sm px-2 py-3 -mx-2 hover:bg-sheet">
                        <p className="flex items-start gap-2.5">
                          <span aria-hidden className={`mt-[8px] h-1.5 w-1.5 shrink-0 rounded-full ${o.attention === "high" ? "bg-vermilion" : o.attention === "review" ? "bg-ochre" : "bg-moss"}`} />
                          <span className="min-w-0 text-ui leading-snug [overflow-wrap:anywhere] group-hover:underline">
                            <span className="sr-only">{ATTENTION[o.attention].label}: </span>{o.title}
                          </span>
                        </p>
                        <p className="ml-4 mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-caption text-ink-3">
                          {due ? (
                            <span className={due.passed ? "text-ink-3" : due.soon ? "font-medium text-vermilion-deep" : "text-ink-2"}>
                              {due.words}<span className="font-normal text-ink-3"> · {o.deadline}</span>
                            </span>
                          ) : o.deadline ? (
                            <span><span className="text-ink-2">Time limit:</span> {o.deadline}</span>
                          ) : null}
                          {o.amount && <span><span className="text-ink-2">Amount:</span> {o.amount}</span>}
                          <span className="min-w-0 truncate">{o.filename}</span>
                        </p>
                      </Link>
                    </li>
                  );
                })}
              </ul>
              {/* Eased fade hints there is more to scroll, without a hard edge. */}
              {tracked.length > 6 && <div aria-hidden className="scrim-paper pointer-events-none absolute inset-x-0 bottom-0 h-12" />}
            </div>
          )}
        </aside>

        <section className="col-span-12" aria-labelledby="reading-list">
          <h2 id="reading-list" className="meta flex items-baseline justify-between pb-2">
            <span>Your reading list</span>
            {docs && <span className="font-mono text-ink-3">{docs.length}</span>}
          </h2>
          {loadError && <p role="alert" className="py-4 text-ui text-vermilion-deep">{loadError}</p>}
          {docs === null ? (
            <div className="space-y-px pt-2">{[0, 1, 2].map((i) => <div key={i} className="h-14 animate-pulse bg-paper-2" />)}</div>
          ) : docs.length === 0 ? (
            <p className="serif py-10 text-lead italic text-ink-3">Nothing here yet. Add something above, or try one of the samples.</p>
          ) : (
            <ul className="divide-y divide-rule">
              {docs.map((d) => (
                <li key={d.document_id} className="group grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 hover:bg-sheet/70 sm:grid-cols-[minmax(0,1fr)_13rem_6rem_auto] md:grid-cols-[minmax(0,1fr)_8rem_13rem_6rem_auto]">
                  <Link href={`/app/d/${d.document_id}`} className="block min-w-0 py-4">
                    <span className="serif block text-lead leading-tight [overflow-wrap:anywhere] group-hover:underline">{d.filename}</span>
                    {d.material_kind && <span className="mt-0.5 block text-caption text-ink-3">{d.material_kind}</span>}
                    <span className="mt-1.5 block sm:hidden"><StatusText doc={d} /></span>
                  </Link>
                  <span className="meta hidden md:block">{SOURCE_KIND[d.source_kind] ?? "File"}</span>
                  <span className="hidden sm:block"><StatusText doc={d} /></span>
                  <span className="meta hidden text-right sm:block">{friendlyDate(d.created_at)}</span>
                  <ConfirmButton
                    label={`Delete ${d.filename}`}
                    confirmLabel="Confirm delete"
                    onConfirm={async () => { await deleteDocument(d.document_id); bump(); }}
                    className="justify-self-end whitespace-nowrap rounded-sm p-2 text-ink-3 transition-colors hover:text-vermilion-deep"
                  >
                    <TrashIcon />
                  </ConfirmButton>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-6 text-caption text-ink-3">
            {ATTENTION.high.label} · {ATTENTION.review.label} · {ATTENTION.info.label} — counts, not a score. Lexa explains; it doesn&rsquo;t give legal advice.
          </p>
        </section>
      </div>
    </div>
  );
}
