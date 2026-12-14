import type { Attention } from "@/lib/types";
import { ATTENTION } from "@/lib/labels";

const DOT: Record<Attention, string> = { high: "bg-vermilion", review: "bg-ochre", info: "bg-moss" };

/** Counts by attention level — deliberately not a score. */
export default function AttentionTally({ counts, compact = false }: { counts: Partial<Record<Attention, number>> | null; compact?: boolean }) {
  if (!counts) return null;
  const order: Attention[] = ["high", "review", "info"];
  return (
    <span className="inline-flex items-center gap-3">
      {order.map((k) =>
        counts[k] ? (
          <span key={k} className="inline-flex items-center gap-1.5 text-caption text-ink-2" title={ATTENTION[k].label}>
            <span className={`h-2 w-2 rounded-full ${DOT[k]}`} />
            <span className="font-mono">{counts[k]}</span>
            {!compact && <span className="text-ink-3">{ATTENTION[k].short.toLowerCase()}</span>}
          </span>
        ) : null,
      )}
    </span>
  );
}
