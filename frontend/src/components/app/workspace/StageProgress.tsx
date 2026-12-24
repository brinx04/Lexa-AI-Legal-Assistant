"use client";

import { STAGES } from "@/lib/labels";

/** Real pipeline progress, persisted server-side and pushed over SSE. */
export default function StageProgress({ stage }: { stage: string | null }) {
  const steps = STAGES.filter((s) => s.key !== "COMPLETED");
  const current = Math.max(0, steps.findIndex((s) => s.key === stage));
  return (
    <div className="sheet mx-auto max-w-2xl p-8 md:p-10" role="status" aria-live="polite">
      <p className="meta">Reading in progress</p>
      <p className="serif mt-2 text-title leading-tight">{steps[current]?.label ?? "Queued"}…</p>
      <p className="mt-1 text-ui text-ink-2">{steps[current]?.detail}</p>
      <div className="relative mt-6 h-[2px] bg-paper-3">
        <div
          className="absolute inset-0 origin-left bg-vermilion transition-transform duration-700 ease-out"
          style={{ transform: `scaleX(${(current + 0.5) / steps.length})` }}
        />
      </div>
      <ol className="mt-8 grid gap-x-8 gap-y-2.5 sm:grid-cols-2">
        {steps.map((s, i) => (
          <li key={s.key} className={`flex items-center gap-3 text-ui ${i < current ? "text-ink-2" : i === current ? "text-ink" : "text-ink-3"}`}>
            <span className={`grid h-5 w-5 shrink-0 place-items-center rounded-full border font-mono text-label ${
              i < current ? "border-ink bg-ink text-paper" : i === current ? "border-vermilion text-vermilion" : "rule"
            }`}>
              {i < current ? "✓" : i + 1}
            </span>
            {s.label}
          </li>
        ))}
      </ol>
      <p className="mt-8 text-caption text-ink-3">Most documents take under a minute. You can leave this page — it&rsquo;ll be on your Desk.</p>
    </div>
  );
}
