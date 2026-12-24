// Shared API shapes (mirror backend/app/api/serializers.py)

export type DocStatus = "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
export type Attention = "high" | "review" | "info";
export type Confidence = "high" | "medium" | "low";
export type Explicitness = "stated" | "implied" | "absent";

export interface DocumentMeta {
  document_id: string;
  filename: string;
  status: DocStatus;
  stage: string | null;
  source_kind: "file" | "text" | "url" | "email" | "image";
  created_at: string;
  error_message: string | null;
  material_kind: string | null;
  by_attention: Record<Attention, number> | null;
  /** The latest reading missed something; see RunInfo.coverage. */
  incomplete: boolean;
  legacy: boolean;
}

export interface EvidenceRef {
  segment: number | null;
  quote: string;
  char_start: number | null;
  char_end: number | null;
  verified: boolean;
}

/** Why a reader says a finding is wrong. */
export type ReportReason = "not_in_text" | "misread" | "not_important";

export interface Finding {
  id: string;
  ordinal: number;
  category: string;
  category_plain: string;
  category_legal: string;
  explicitness: Explicitness;
  explicitness_label: string;
  title: string;
  plain_explanation: string | null;
  why_it_matters: string | null;
  unclear: string[];
  questions: string[];
  attributes: Partial<Record<"bound_party" | "trigger" | "action" | "consequence" | "deadline" | "amount", string>>;
  severity: Record<string, number>;
  attention: Attention;
  confidence: Confidence;
  legal_context: { note?: string; references?: { title: string; url: string; source?: string; verified: boolean }[] } | null;
  related: { ordinal: number; relation: string }[];
  evidence: EvidenceRef[];
  reported?: ReportReason | null;
}

export interface KeyFact { label: string; value: string; segment: number }

export interface Overview {
  material_kind?: string;
  purpose?: string;
  summary?: string;
  parties?: { name: string; role: string; is_likely_reader: boolean }[];
  reader_position?: string;
  jurisdiction?: string;
  jurisdiction_basis?: string;
  key_dates?: KeyFact[];
  amounts?: KeyFact[];
  referenced_documents?: string[];
  referenced_links?: { text: string; url: string }[];
}

/** What a reading missed. `blank_pages` is information, not a failure. */
export interface Coverage {
  complete: boolean;
  unread_parts: number;
  /** [first, last] segment of every part the model couldn't check. */
  unread_segments: [number, number][];
  unread_pages: number[];
  blank_pages: number[];
  unread_attachments: string[];
  unassessed: number;
  overview_failed: boolean;
  gaps_failed: boolean;
}

export interface RunInfo {
  run_id: string;
  status: string;
  created_at: string;
  finished_at: string | null;
  pipeline_version: string;
  prompt_version: string;
  model: string | null;
  coverage: Coverage;
  metrics: { findings?: number; verified_signals?: number; dropped_unverified?: number; pipeline_seconds?: number };
}

export interface DocumentDetails extends DocumentMeta {
  source_url: string | null;
  page_count: number | null;
  char_count: number | null;
  reader: string | null;
  run: RunInfo | null;
  overview: Overview | null;
  findings: Finding[];
  runs: RunInfo[];
  legacy_result?: { summary: string | null; red_flags: { issue?: string; reasoning?: string; severity?: string; clause_reference?: string }[] };
}

export interface Segment {
  ordinal: number;
  page: number | null;
  section_label: string | null;
  heading: string | null;
  text: string;
}

export interface Citation {
  segment: number;
  quote: string;
  char_start: number | null;
  char_end: number | null;
  page: number | null;
  section_label: string | null;
}

export interface ChatTurn {
  role: "user" | "ai";
  text: string;
  citations?: Citation[];
  found_in_document?: boolean;
}

export interface Obligation {
  document_id: string;
  filename: string;
  finding_ordinal: number;
  title: string;
  category: string;
  deadline: string | null;
  amount: string | null;
  trigger: string | null;
  attention: Attention;
}

export interface CrossResult {
  id: string;
  status: "RUNNING" | "COMPLETED" | "FAILED";
  document_ids: string[];
  error: string | null;
  created_at: string;
  result: {
    overview: string;
    documents: { document_id: string; filename: string; label: string }[];
    items: {
      kind: "conflict" | "dependency" | "gap" | "overlap";
      title: string;
      explanation: string;
      questions: string[];
      attention: Attention;
      refs: { document_id: string; filename: string; segment: number; quote: string; verified: boolean }[];
    }[];
  } | null;
}

/** A finished reading, saved by backend/scripts/build_samples.py. */
export interface SampleData { document: DocumentDetails; segments: Segment[]; chat: ChatTurn[] }
