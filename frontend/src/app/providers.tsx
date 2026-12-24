"use client";

// frontend/src/app/providers.tsx
// NextAuth's SessionProvider uses React Context and must live in a client
// component. We wrap it here and import it from the server-side layout.tsx.

import { SessionProvider } from "next-auth/react";
import { DEMO } from "@/lib/site";

export default function Providers({ children }: { children: React.ReactNode }) {
  // In the demo nobody can sign in. Saying so here means the page never asks a server who did.
  if (DEMO) return <SessionProvider session={null} refetchOnWindowFocus={false}>{children}</SessionProvider>;
  return <SessionProvider>{children}</SessionProvider>;
}
