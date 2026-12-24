// Client-side API bridge. Talks to the Next.js proxy, never to FastAPI
// directly — the proxy verifies the session and attaches the secret key.

import type {
  ChatTurn, CrossResult, DocumentDetails, DocumentMeta, Obligation, ReportReason, Segment,
} from "./types";

const PROXY = "/api/proxy";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${PROXY}${path}`, { cache: "no-store", ...init });
  if (!res.ok) {
    let message = res.status === 429 ? "You're going a little fast — wait a moment and try again." : "Something went wrong. Please try again.";
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") message = body.detail;
      else if (typeof body?.error === "string" && res.status !== 429) message = body.error;
    } catch { /* non-JSON error */ }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body),
});

export interface Limits {
  samples_only: boolean;
  documents: { used: number; limit: number };
  questions: { used: number; limit: number };
}
export const getLimits = () => call<Limits>("/limits");

export interface CreateResult { document_id: string; status: string; queued: boolean; duplicate: boolean }

export function uploadFile(file: File, reader?: string) {
  const form = new FormData();
  form.append("file", file);
  if (reader) form.append("reader", reader);
  return call<CreateResult>("/documents/upload", { method: "POST", body: form });
}

export const submitText = (text: string, reader?: string, title?: string) =>
  call<CreateResult>("/documents/text", json({ text, reader: reader || null, title: title || null }));

export const submitUrl = (url: string, reader?: string) =>
  call<CreateResult>("/documents/url", json({ url, reader: reader || null }));

export const listDocuments = () => call<DocumentMeta[]>("/documents");
export const getDocument = (id: string) => call<DocumentDetails>(`/documents/${id}`);
export const getSource = (id: string) => call<{ segments: Segment[] }>(`/documents/${id}/source`);
export const reanalyse = (id: string) => call<{ queued: boolean }>(`/documents/${id}/analyze`, { method: "POST" });
export const reportFinding = (id: string, ordinal: number, reason: ReportReason | null) =>
  call<{ reported: ReportReason | null }>(`/documents/${id}/findings/${ordinal}/feedback`, { ...json({ reason }), method: "PUT" });
export const deleteDocument = (id: string) => call<{ deleted: string }>(`/documents/${id}`, { method: "DELETE" });

export const getObligations = () => call<Obligation[]>("/obligations");

export const getChat = (id: string) => call<ChatTurn[]>(`/chat/${id}`);
export const ask = (id: string, question: string) =>
  call<{ answer: string; citations: ChatTurn["citations"]; found_in_document: boolean }>("/chat", json({ document_id: id, question }));

export const startCompare = (ids: string[]) => call<CrossResult>("/compare", json({ document_ids: ids }));
export const listCompares = () => call<CrossResult[]>("/compare");
export const getCompare = (id: string) => call<CrossResult>(`/compare/${id}`);
