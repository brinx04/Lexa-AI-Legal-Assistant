import type { Metadata } from "next";
import Link from "next/link";
import SampleReading from "@/components/app/SampleReading";
import Wordmark from "@/components/Wordmark";
import { SAMPLES } from "@/lib/samples";
import { DEMO } from "@/lib/site";
import type { SampleData } from "@/lib/types";

// Public and static: no login, no API call and no model call. The readings were
// produced by the real pipeline (backend/scripts/build_samples.py).
export const dynamicParams = false;
export const generateStaticParams = () => SAMPLES.map(({ id }) => ({ id }));

type Props = { params: Promise<{ id: string }> };

const load = async (id: string) => (await import(`@/data/samples/${id}.json`)).default as unknown as SampleData;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const label = SAMPLES.find((s) => s.id === id)?.label ?? "Sample";
  return {
    title: `Sample reading: ${label.toLowerCase().replace("hr", "HR")}`,
    description: "A finished Lexa reading of a fictional document. Every finding links to the sentence it came from.",
    alternates: { canonical: `/sample/${id}` },
  };
}

export default async function SamplePage({ params }: Props) {
  const { id } = await params;
  const { document: doc, segments, chat } = await load(id);
  const readOn = new Date(doc.run!.created_at!).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

  return (
    <div className="min-h-screen-s">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:bg-ink focus:px-3 focus:py-2 focus:text-paper">
        Skip to content
      </a>
      <header className="sticky top-0 z-40 border-b rule bg-paper">
        <div className="mx-auto flex h-14 max-w-[1600px] items-center justify-between gap-6 px-4 md:px-8">
          <Wordmark />
          {DEMO
            ? <span className="meta text-label">Sample demo</span>
            : <Link href="/signin" className="rounded-sm px-3 py-1.5 text-ui text-ink-2 hover:text-ink">Sign in</Link>}
        </div>
      </header>
      <main id="main" className="mx-auto max-w-[1600px] px-4 md:px-8">
        <nav aria-label="Samples" className="flex flex-wrap gap-x-5 gap-y-1 pt-6 text-ui">
          {SAMPLES.map((s) => (
            <Link key={s.id} href={`/sample/${s.id}`} aria-current={s.id === id ? "page" : undefined}
              className={`py-1 ${s.id === id ? "text-ink underline decoration-vermilion decoration-2 underline-offset-8" : "text-ink-3 hover:text-ink"}`}>
              {s.label}
            </Link>
          ))}
        </nav>
        <div className="pb-6 pt-5">
          <h1 className="display py-1 text-[clamp(1.9rem,3vw,2.8rem)]">{doc.filename}</h1>
          <p className="mt-2 max-w-3xl text-body text-ink-2">
            A fictional document and Lexa&rsquo;s unedited reading of it. Open a finding to see the sentence it came from.
          </p>
          <p className="meta mt-3 text-label">Read on {readOn} by {doc.run!.model?.split(",").join(" and ")}, pipeline v{doc.run!.pipeline_version}</p>
        </div>
        <SampleReading doc={doc} segments={segments} chat={chat} />
      </main>
    </div>
  );
}
