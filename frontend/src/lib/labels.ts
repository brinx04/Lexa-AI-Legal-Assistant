// Plain-language labels. Users see what something means for them first;
// the professional term is available second, never first.

import type { Attention, Confidence } from "./types";

export const ATTENTION: Record<Attention, { label: string; short: string; tone: string; mark: string }> = {
  high: { label: "Needs your attention", short: "Attention", tone: "text-vermilion-deep", mark: "mark-high" },
  review: { label: "Worth a closer look", short: "Closer look", tone: "text-ochre", mark: "mark-review" },
  info: { label: "Good to know", short: "Good to know", tone: "text-moss-deep", mark: "mark-info" },
};

export const CONFIDENCE: Record<Confidence, string> = {
  high: "Lexa is confident in this reading",
  medium: "Lexa is fairly confident — check the wording",
  low: "Lexa is unsure — treat this as a prompt to look closer",
};

export const STAGES: { key: string; label: string; detail: string }[] = [
  { key: "UPLOADED", label: "Received", detail: "Queued for reading" },
  { key: "EXTRACTING", label: "Reading the text", detail: "Pulling text out of the file — scans are read with OCR" },
  { key: "SEGMENTING", label: "Finding the structure", detail: "Clauses, headings and paragraphs, with page numbers" },
  { key: "UNDERSTANDING", label: "Understanding context", detail: "What this is, who's involved, key dates and amounts" },
  { key: "DETECTING", label: "Looking for commitments", detail: "Obligations, charges, rights, restrictions, consent" },
  { key: "VERIFYING", label: "Checking every quote", detail: "Findings that can't be traced to the text are dropped" },
  { key: "ASSESSING", label: "Explaining consequences", detail: "What it means, what's unclear, what to ask" },
  { key: "INDEXING", label: "Preparing questions", detail: "So you can ask Lexa about this material" },
  { key: "COMPLETED", label: "Ready", detail: "" },
];

export const SOURCE_KIND: Record<string, string> = {
  file: "File",
  text: "Pasted text",
  url: "Web page",
  email: "Email",
  image: "Image",
};

export const ATTRIBUTE_LABELS: Record<string, string> = {
  bound_party: "Who it binds",
  trigger: "When it applies",
  action: "What happens",
  consequence: "If not followed",
  deadline: "Time limit",
  amount: "Amount",
};

export const RELATION_LABELS: Record<string, string> = {
  modifies: "changes",
  depends_on: "depends on",
  conflicts_with: "conflicts with",
  same_topic: "see also",
};

export function friendlyDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  const days = Math.floor((Date.now() - d.getTime()) / 86_400_000);
  if (days < 1) return d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
  if (days < 7) return d.toLocaleDateString("en-IN", { weekday: "short" });
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: days > 300 ? "numeric" : undefined });
}

export function greeting(): string {
  const h = new Date().getHours();
  return h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

// ── Urgency in words ──────────────────────────────────────────────────────────
// Real urgency comes from specifics, never from alarm styling. We only turn a
// deadline into "in 12 days" when the material states a full calendar date;
// relative or conditional deadlines ("24 hours before renewal", "by Friday")
// are shown exactly as written, because we can't know when they fall.

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

/** Parse an explicit date (day, month and year all stated). Returns null otherwise. */
export function explicitDate(text: string | null | undefined): Date | null {
  if (!text) return null;
  const t = text.toLowerCase();
  let m = t.match(/\b(\d{4})-(\d{2})-(\d{2})\b/);
  if (m) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  m = t.match(/\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([a-z]{3,9})\.?,?\s+(\d{4})\b/);
  if (m && MONTHS.includes(m[2].slice(0, 3))) return new Date(Number(m[3]), MONTHS.indexOf(m[2].slice(0, 3)), Number(m[1]));
  m = t.match(/\b([a-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b/);
  if (m && MONTHS.includes(m[1].slice(0, 3))) return new Date(Number(m[3]), MONTHS.indexOf(m[1].slice(0, 3)), Number(m[2]));
  return null;
}

/** "Today", "Tomorrow", "In 12 days", "Passed 3 days ago" — or null when no explicit date. */
export function dueInWords(text: string | null | undefined, now = new Date()): { words: string; soon: boolean; passed: boolean } | null {
  const d = explicitDate(text);
  if (!d || Number.isNaN(d.getTime())) return null;
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const days = Math.round((d.getTime() - start.getTime()) / 86_400_000);
  if (days === 0) return { words: "Today", soon: true, passed: false };
  if (days === 1) return { words: "Tomorrow", soon: true, passed: false };
  if (days > 1) return { words: `In ${days} days`, soon: days <= 14, passed: false };
  return { words: `Passed ${-days} day${days === -1 ? "" : "s"} ago`, soon: false, passed: true };
}
