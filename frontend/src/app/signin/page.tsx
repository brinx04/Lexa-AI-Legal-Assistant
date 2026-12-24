import Link from "next/link";
import type { Metadata } from "next";
import { Suspense } from "react";
import SignInPanel from "@/components/app/SignInPanel";
import Wordmark from "@/components/Wordmark";

export const metadata: Metadata = { title: "Sign in", robots: { index: false, follow: true } };

export default function SignInPage() {
  return (
    <main className="grain grid min-h-screen-s grid-cols-1 lg:grid-cols-[1.15fr_1fr]">
      <section className="on-dark relative hidden flex-col justify-between p-12 lg:flex">
        <Wordmark tone="paper" />
        <blockquote className="max-w-xl">
          <p className="hang display text-[clamp(2.6rem,4.4vw,4.4rem)] text-paper">
            &ldquo;Read before you sign&rdquo; <span className="italic text-stone">— now with a second pair of eyes.</span>
          </p>
        </blockquote>
        <p className="meta text-stone">Lexa · Understand what you&rsquo;re agreeing to</p>
      </section>

      <section className="flex flex-col justify-center px-6 py-16 sm:px-14">
        <div className="mx-auto w-full max-w-sm">
          <div className="lg:hidden"><Wordmark /></div>
          <h1 className="display mt-10 text-figure lg:mt-0">Sign in</h1>
          <p className="mt-3 text-body leading-relaxed text-ink-2">
            Your documents, findings and questions are kept private to your account.
          </p>
          <Suspense>
            <SignInPanel />
          </Suspense>
          <p className="mt-6 text-ui text-ink-2">
            Just looking? <Link href="/sample/offer" className="link">Open a sample</Link>, no account needed.
          </p>
          <ul className="mt-12 space-y-3 text-caption leading-relaxed text-ink-2">
            <li className="grid grid-cols-[1.25rem_1fr]"><span className="font-mono text-vermilion">§</span>Original files are deleted once their text has been read.</li>
            <li className="grid grid-cols-[1.25rem_1fr]"><span className="font-mono text-vermilion">§</span>Text is analysed by an AI model provider (currently Google Gemini).</li>
            <li className="grid grid-cols-[1.25rem_1fr]"><span className="font-mono text-vermilion">§</span>Lexa explains; it doesn&rsquo;t give legal advice.</li>
          </ul>
        </div>
      </section>
    </main>
  );
}
