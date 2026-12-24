"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, ask, getChat } from "@/lib/api";
import { DEMO } from "@/lib/site";
import type { ChatTurn, Citation } from "@/lib/types";
import { ArrowIcon } from "../../icons";
import Quote from "@/components/Quote";

const STARTERS = [
  "What happens if I want to leave early?",
  "What could this cost me beyond the headline price?",
  "Explain this like I'm not a lawyer.",
  "What should I ask before agreeing?",
];

/** Ask Lexa — answers come from this material only, with citations you can click. */
export default function AskPanel({ documentId, enabled, onCite, recorded }: {
  documentId: string;
  enabled: boolean;
  onCite: (c: Citation) => void;
  /** A finished conversation to show instead of a live one (public samples). */
  recorded?: ChatTurn[];
}) {
  const [turns, setTurns] = useState<ChatTurn[]>(recorded ?? []);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!enabled || recorded) return;
    getChat(documentId).then(setTurns).catch(() => {});
  }, [documentId, enabled, recorded]);

  useEffect(() => { if (!recorded) end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [turns, busy, recorded]);

  const send = async (question: string) => {
    const text = question.trim();
    if (!text || busy) return;
    setQ("");
    setTurns((t) => [...t, { role: "user", text }]);
    setBusy(true);
    try {
      const r = await ask(documentId, text);
      setTurns((t) => [...t, { role: "ai", text: r.answer, citations: r.citations ?? [], found_in_document: r.found_in_document }]);
    } catch (e) {
      setTurns((t) => [...t, { role: "ai", text: e instanceof ApiError ? e.message : "Lexa couldn't answer just now. Please try again." }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-full flex-col">
      <div className="scroll-quiet flex-1 space-y-6 overflow-y-auto px-5 py-6" aria-live="polite">
        {turns.length === 0 && (
          <div>
            <p className="serif text-subhead leading-snug">Ask about this material.</p>
            <p className="mt-2 text-ui text-ink-2">Answers come only from its text, with the passages they rely on.</p>
            <div className="mt-5 space-y-2">
              {STARTERS.map((s) => (
                <button key={s} disabled={!enabled} onClick={() => void send(s)} className="block w-full py-1.5 text-left text-ui text-ink-2 hover:text-ink disabled:opacity-50">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {turns.map((t, i) =>
          t.role === "user" ? (
            <div key={i} className="ml-8"><p className="meta">You</p><p className="mt-1 text-ui text-ink [overflow-wrap:anywhere]">{t.text}</p></div>
          ) : (
            <div key={i} className="text-ui leading-relaxed text-ink">
              <p className="meta mb-1.5 text-label">Lexa{t.found_in_document === false ? " · not addressed in this material" : ""}</p>
              <p className="whitespace-pre-wrap">{t.text}</p>
              {!!t.citations?.length && (
                <ul className="mt-3 space-y-1.5">
                  {t.citations.map((c, k) => (
                    <li key={k}>
                      <button onClick={() => onCite(c)} className="group block pl-3 text-left">
                        <Quote className="serif text-ui italic text-ink-2 group-hover:text-ink">{c.quote}</Quote>
                        <span className="meta text-label">{c.section_label ? `§${c.section_label}` : `S${c.segment}`}{c.page ? ` · p.${c.page}` : ""} · show in text</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ),
        )}
        {busy && <p className="meta animate-pulse text-label">Reading the relevant passages…</p>}
        <div ref={end} />
      </div>
      {recorded ? (
        <p className="border-t rule px-5 py-4 text-caption text-ink-3">These answers were given by Lexa when this sample was read. {DEMO ? "This demo can’t take new ones." : "New questions need an account."}</p>
      ) : (
      <form onSubmit={(e) => { e.preventDefault(); void send(q); }} className="border-t rule p-3">
        <label htmlFor="ask" className="sr-only">Ask a question about this material</label>
        <div className="flex items-end gap-2">
          <textarea
            id="ask"
            rows={1}
            value={q}
            disabled={!enabled}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(q); } }}
            placeholder={enabled ? "Ask a question…" : "Available once reading is complete"}
            className="field max-h-32 min-h-[2.75rem] resize-none"
          />
          <button type="submit" disabled={!enabled || busy || !q.trim()} className="btn btn-ink h-11 w-11 shrink-0 p-0" aria-label="Ask">
            <ArrowIcon />
          </button>
        </div>
      </form>
      )}
    </div>
  );
}
