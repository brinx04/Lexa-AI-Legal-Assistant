import type { Coverage } from "@/lib/types";

const list = (items: (string | number)[]) => new Intl.ListFormat("en", { type: "conjunction" }).format(items.map(String));

/**
 * Says plainly what this reading missed. An incomplete analysis that looks
 * complete is worse than none, so this sits above the findings.
 */
export default function CoverageNotice({ coverage: c, busy, onRetry, onShowSegment, labelOf }: {
  coverage: Coverage;
  busy: boolean;
  onRetry: () => void;
  onShowSegment: (segment: number) => void;
  /** The margin label the reader sees next to a segment. */
  labelOf: (segment: number) => string;
}) {
  if (c.complete && c.blank_pages.length === 0) return null;

  if (c.complete) {
    return (
      <p className="mb-6 text-ui text-ink-2">
        No text was found on page{c.blank_pages.length > 1 ? "s" : ""} {list(c.blank_pages)}. If there is something on
        {c.blank_pages.length > 1 ? " them" : " it"}, check it yourself.
      </p>
    );
  }

  // Reading again repeats the analysis. It can't bring back a page or an attachment that was never extracted.
  const retryHelps = c.unread_parts > 0 || c.unassessed > 0 || c.overview_failed || c.gaps_failed;

  return (
    <section role="status" aria-label="What this reading missed" className="mb-6 border-l-2 border-ochre bg-sheet px-5 py-4">
      <h2 className="text-body font-medium text-ink">This reading is incomplete</h2>
      <ul className="mt-2 space-y-1.5 text-ui text-ink-2">
        {c.unread_parts > 0 && (
          <li>
            {c.unread_parts === 1 ? "One part" : `${c.unread_parts} parts`} of the text couldn&rsquo;t be checked for commitments
            {c.unread_segments.length > 0 && (
              <>
                :{" "}
                {c.unread_segments.map(([first, last], i) => (
                  <span key={first}>
                    {i > 0 && ", "}
                    <button onClick={() => onShowSegment(first)} className="text-ink underline decoration-stone underline-offset-2 hover:decoration-ink">
                      {labelOf(first) === labelOf(last) ? labelOf(first) : `${labelOf(first)}–${labelOf(last)}`}
                    </button>
                  </span>
                ))}
              </>
            )}
            .
          </li>
        )}
        {c.unread_pages.length > 0 && (
          <li>
            Page{c.unread_pages.length > 1 ? "s" : ""} {list(c.unread_pages)} couldn&rsquo;t be read. Add a clearer copy to include
            {c.unread_pages.length > 1 ? " them" : " it"}.
          </li>
        )}
        {c.unread_attachments.length > 0 && <li>Attachments aren&rsquo;t read: {list(c.unread_attachments)}. Add them separately.</li>}
        {c.unassessed > 0 && (
          <li>
            {c.unassessed === 1 ? "One finding" : `${c.unassessed} findings`} couldn&rsquo;t be weighed, so
            {c.unassessed === 1 ? " it is" : " they are"} listed for review. That doesn&rsquo;t mean
            {c.unassessed === 1 ? " it is" : " they are"} minor.
          </li>
        )}
        {c.gaps_failed && <li>Lexa couldn&rsquo;t check for missing or contradictory terms.</li>}
        {c.overview_failed && <li>The summary couldn&rsquo;t be written.</li>}
      </ul>
      {retryHelps && (
        <button onClick={onRetry} disabled={busy} className="btn btn-line btn-sm mt-4">
          {busy ? "Starting…" : "Read again"}
        </button>
      )}
    </section>
  );
}
