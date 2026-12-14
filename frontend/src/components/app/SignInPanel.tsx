"use client";

import { signIn } from "next-auth/react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { GoogleIcon } from "../icons";

export default function SignInPanel() {
  const params = useSearchParams();
  const [busy, setBusy] = useState(false);
  const raw = params.get("callbackUrl") || "/app";
  const callbackUrl = raw.startsWith("/") && !raw.startsWith("//") ? raw : "/app";
  const error = params.get("error");

  return (
    <div className="mt-8">
      {error && (
        <p role="alert" className="mb-4 border-l-2 border-vermilion bg-sheet px-3 py-2 text-caption text-vermilion-deep">
          Sign-in didn&rsquo;t complete. Please try again.
        </p>
      )}
      <button
        onClick={() => { setBusy(true); void signIn("google", { callbackUrl }); }}
        disabled={busy}
        className="btn btn-line h-12 w-full bg-sheet text-body"
      >
        {busy ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-ink-3 border-t-ink" /> : <GoogleIcon className="h-4 w-4" />}
        {busy ? "Opening Google…" : "Continue with Google"}
      </button>
    </div>
  );
}
