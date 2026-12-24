"use client";

import { useState } from "react";
import type { ReportReason } from "@/lib/types";

const REASONS: { key: ReportReason; label: string }[] = [
  { key: "misread", label: "It misreads the text" },
  { key: "not_in_text", label: "The text doesn't say this" },
  { key: "not_important", label: "True, but not important" },
];

/** Lets the reader say that a finding is wrong. Only the reason is stored, never any text. */
export default function ReportFinding({ reported, onReport }: {
  reported: ReportReason | null;
  onReport: (reason: ReportReason | null) => Promise<void>;
}) {
  const [asking, setAsking] = useState(false);
  const [failed, setFailed] = useState(false);

  const send = async (reason: ReportReason | null) => {
    setFailed(false);
    try { await onReport(reason); setAsking(false); } catch { setFailed(true); }
  };

  return (
    <div className="text-caption text-ink-2">
      {reported ? (
        <p>
          You reported this finding: {REASONS.find((r) => r.key === reported)?.label.toLowerCase()}.{" "}
          <button onClick={() => void send(null)} className="link text-ink">Undo</button>
        </p>
      ) : asking ? (
        <div role="group" aria-label="What is wrong with this finding?">
          <p>What&rsquo;s wrong with it?</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {REASONS.map((r) => <button key={r.key} onClick={() => void send(r.key)} className="btn btn-line btn-sm">{r.label}</button>)}
            <button onClick={() => setAsking(false)} className="btn btn-quiet btn-sm">Cancel</button>
          </div>
        </div>
      ) : (
        <button onClick={() => setAsking(true)} className="link">This is wrong</button>
      )}
      {failed && <p role="alert" className="mt-2 text-vermilion-deep">That couldn&rsquo;t be saved. Please try again.</p>}
    </div>
  );
}
