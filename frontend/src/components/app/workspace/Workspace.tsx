"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, deleteDocument, getDocument, getSource, reanalyse, reportFinding } from "@/lib/api";
import { SOURCE_KIND, friendlyDate } from "@/lib/labels";
import type { DocumentDetails, Segment } from "@/lib/types";
import { BackIcon, RefreshIcon, TrashIcon } from "../../icons";
import ConfirmButton from "../ConfirmButton";
import { useLive } from "../Live";
import AskPanel from "./AskPanel";
import Reading from "./Reading";
import StageProgress from "./StageProgress";
import Quote from "@/components/Quote";

export default function Workspace({ id }: { id: string }) {
  const router = useRouter();
  const { versionFor, bump } = useLive();
  const docVersion = versionFor(id);
  const [reloadKey, setReloadKey] = useState(0);
  const [doc, setDoc] = useState<DocumentDetails | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [error, setError] = useState<string | null>(null);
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
        <Reading doc={doc} segments={segments} busy={busyAction} onRetry={readAgain}
          onReport={async (ordinal, reason) => { await reportFinding(id, ordinal, reason); load(); }}
          ask={(onCite) => <AskPanel documentId={id} enabled={segments.length > 0} onCite={onCite} />} />
      )}
    </div>
  );
}
