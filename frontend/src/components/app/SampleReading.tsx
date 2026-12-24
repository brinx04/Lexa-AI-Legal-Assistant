"use client";

import type { SampleData } from "@/lib/types";
import AskPanel from "./workspace/AskPanel";
import Reading from "./workspace/Reading";

export default function SampleReading({ doc, segments, chat }: { doc: SampleData["document"]; segments: SampleData["segments"]; chat: SampleData["chat"] }) {
  return (
    <Reading doc={doc} segments={segments}
      ask={(onCite) => <AskPanel documentId={doc.document_id} enabled onCite={onCite} recorded={chat} />} />
  );
}
