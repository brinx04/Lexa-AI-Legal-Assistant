"use client";

// Live updates: Kafka → Go notifier → SSE → here. Events are treated as a
// "something changed" signal; pages re-fetch authoritative state from the API
// when their version bumps (duplicate or replayed events are harmless).
//
// `version` bumps on every event; `versionFor(id)` only on events about that
// document, plus reconnects/poll ticks (which carry no document id).

import { createContext, useCallback, useContext, useState } from "react";
import { useDocumentEvents, type DocumentEvent } from "@/hooks/useDocumentEvents";

interface LiveState {
  version: number;
  versionFor: (documentId: string) => number;
  transport: "connecting" | "live" | "polling";
  bump: () => void;
}

const LiveContext = createContext<LiveState>({ version: 0, versionFor: () => 0, transport: "connecting", bump: () => {} });

export function LiveProvider({ children }: { children: React.ReactNode }) {
  const [version, setVersion] = useState(0);
  const [general, setGeneral] = useState(0);
  const [perDoc, setPerDoc] = useState<Record<string, number>>({});

  const onEvent = useCallback((evt: DocumentEvent | null) => {
    setVersion((v) => v + 1);
    if (evt?.document_id) {
      const id = evt.document_id;
      setPerDoc((m) => ({ ...m, [id]: (m[id] ?? 0) + 1 }));
    } else {
      setGeneral((g) => g + 1);
    }
  }, []);
  const { transport } = useDocumentEvents(onEvent);

  const bump = useCallback(() => { setVersion((v) => v + 1); setGeneral((g) => g + 1); }, []);
  const versionFor = useCallback((id: string) => general + (perDoc[id] ?? 0), [general, perDoc]);

  return <LiveContext.Provider value={{ version, versionFor, transport, bump }}>{children}</LiveContext.Provider>;
}

export const useLive = () => useContext(LiveContext);
