"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiError, getLimits, type Limits, submitText, submitUrl, uploadFile } from "@/lib/api";
import { SAMPLES } from "@/lib/samples";
import { LinkIcon, UploadIcon } from "../icons";

type Mode = "file" | "text" | "url";

const ACCEPT = ".pdf,.docx,.txt,.md,.eml,.png,.jpg,.jpeg,.webp";
const MAX_MB = 15;

/**
 * "What would you like to understand?" — one place to bring anything.
 * Users don't pick a document category; Lexa works that out.
 */
export default function Composer() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("file");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [reader, setReader] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const [limits, setLimits] = useState<Limits | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  // Only for display: the server refuses what isn't allowed.
  useEffect(() => { getLimits().then(setLimits).catch(() => {}); }, []);

  const go = async (fn: () => Promise<{ document_id: string }>) => {
    setBusy(true);
    setError(null);
    try {
      const res = await fn();
      router.push(`/app/d/${res.document_id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  };

  const onFile = (file: File | undefined) => {
    if (!file) return;
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`Files up to ${MAX_MB} MB can be read. Try splitting it, or paste the relevant part.`);
      return;
    }
    void go(() => uploadFile(file, reader));
  };

  const tabs: { key: Mode; label: string }[] = [
    { key: "file", label: "Upload" },
    { key: "text", label: "Paste text" },
    { key: "url", label: "Web page" },
  ];

  if (limits?.samples_only) {
    return (
      <section className="sheet p-6">
        <h2 className="serif text-subhead leading-tight">This demo can&rsquo;t take your documents yet</h2>
        <p className="mt-3 max-w-2xl text-body text-ink-2">
          Lexa runs on Google&rsquo;s free AI plan here. Under its terms, Google may use what it receives to improve its
          products, and people may read it. That isn&rsquo;t acceptable for your documents, so the server refuses them.
        </p>
        <p className="mt-5 text-body">Open a finished reading instead:</p>
        <ul className="mt-2 space-y-1.5">
          {SAMPLES.map((s) => <li key={s.id}><Link href={`/sample/${s.id}`} className="link text-body">{s.label}</Link></li>)}
        </ul>
      </section>
    );
  }
  const left = limits ? Math.max(0, limits.documents.limit - limits.documents.used) : null;

  return (
    <section
      aria-labelledby="composer-title"
      className="sheet relative"
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDrag(false); }}
      onDrop={(e) => { e.preventDefault(); setDrag(false); onFile(e.dataTransfer.files?.[0]); }}
    >
      <div className="flex items-end justify-between gap-4 border-b rule px-6 pt-5">
        <h2 id="composer-title" className="sr-only">Add something to read</h2>
        <div role="tablist" aria-label="How to add material" className="flex gap-5">
          {tabs.map((t) => (
            <button
              key={t.key}
              role="tab"
              aria-selected={mode === t.key}
              onClick={() => { setMode(t.key); setError(null); }}
              className={`relative pb-3 text-ui transition-colors ${mode === t.key ? "text-ink" : "text-ink-3 hover:text-ink"}`}
            >
              {t.label}
              {mode === t.key && <span className="absolute inset-x-0 -bottom-px h-[2px] bg-ink" />}
            </button>
          ))}
        </div>
        <span className="meta hidden pb-3 text-label sm:block">
          {left !== null && left <= 3 ? `${left} of ${limits!.documents.limit} left today` : "Any material with terms in it"}
        </span>
      </div>

      <div className="p-6">
        {mode === "file" && (
          <button
            type="button"
            onClick={() => fileInput.current?.click()}
            disabled={busy}
            className={`group flex w-full flex-col items-center justify-center gap-3 rounded-[2px] border border-dashed px-6 py-12 text-center transition-colors
              ${drag ? "border-vermilion bg-vermilion/5" : "border-stone hover:border-ink hover:bg-paper/60"}`}
          >
            <UploadIcon className={`h-5 w-5 ${drag ? "text-vermilion" : "text-ink-3 group-hover:text-ink"}`} />
            <span className="serif text-subhead leading-tight">{busy ? "Reading…" : drag ? "Drop to read it" : "Drop a file here, or choose one"}</span>
            <span className="meta text-label">PDF · Word · Email (.eml) · Photo or screenshot · Text — up to {MAX_MB} MB</span>
            <input ref={fileInput} type="file" accept={ACCEPT} className="hidden" onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = ""; }} />
          </button>
        )}

        {mode === "text" && (
          <form onSubmit={(e) => { e.preventDefault(); if (text.trim().length >= 20) void go(() => submitText(text, reader)); }}>
            <label htmlFor="paste" className="sr-only">Text to read</label>
            <textarea
              id="paste"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste terms, an email, a chat message, a policy…"
              className="field serif h-48 resize-y text-body leading-relaxed"
            />
            <div className="mt-3 flex items-center justify-between">
              <span className="meta text-label">{text.trim().length.toLocaleString()} characters</span>
              <button type="submit" disabled={busy || text.trim().length < 20} className="btn btn-ink">
                {busy ? "Reading…" : "Read this"}
              </button>
            </div>
          </form>
        )}

        {mode === "url" && (
          <form onSubmit={(e) => { e.preventDefault(); if (url.trim()) void go(() => submitUrl(url.trim(), reader)); }}>
            <label htmlFor="url" className="meta mb-2 block text-label">Address of a public page — terms, checkout, privacy policy</label>
            <div className="flex gap-2">
              <div className="relative flex-1">
                <LinkIcon className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-3" />
                <input id="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="example.com/terms" className="field pl-9" inputMode="url" autoComplete="off" />
              </div>
              <button type="submit" disabled={busy || !url.trim()} className="btn btn-ink">{busy ? "Fetching…" : "Read page"}</button>
            </div>
            <p className="mt-2 text-caption text-ink-3">Pages behind a login can&rsquo;t be fetched — paste their text instead.</p>
          </form>
        )}

        <div className="mt-5 grid gap-2 sm:grid-cols-[auto_1fr] sm:items-center sm:gap-4">
          <label htmlFor="reader" className="text-caption text-ink-2">
            Who are you in this? <span className="text-ink-3">(optional)</span>
          </label>
          <input
            id="reader"
            value={reader}
            onChange={(e) => setReader(e.target.value)}
            maxLength={200}
            placeholder="e.g. I'm the tenant · I'm the candidate · I'm signing up"
            className="field py-2"
          />
        </div>

        {error && <p role="alert" className="mt-4 border-l-2 border-vermilion pl-3 text-caption text-vermilion-deep">{error}</p>}
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 bg-paper-2/60 px-6 py-3.5">
        <span className="meta text-label">No document handy? See a finished reading of</span>
        {SAMPLES.map((s) => (
          <Link key={s.id} href={`/sample/${s.id}`} className="link text-caption text-ink-2 hover:text-ink">
            {s.label.toLowerCase().replace("hr", "HR")}
          </Link>
        ))}
      </div>
    </section>
  );
}
