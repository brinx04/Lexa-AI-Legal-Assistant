// frontend/src/app/api/events/route.ts
//
// SSE STREAMING PROXY — browser ⇆ Go notifier service
// ─────────────────────────────────────────────────────────────────────────────
// The generic /api/proxy route buffers whole responses (arrayBuffer), which
// would deadlock a never-ending SSE stream. This dedicated route pipes the
// notifier's response body straight through, chunk by chunk, while still
// injecting the authenticated user's identity server-side — the browser can
// never subscribe to another user's event stream.
//
//   EventSource("/api/events")
//        └─▶ this route (adds X-User-Key, a hash of the session's email)
//               └─▶ Go notifier GET /events/stream  (Kafka-driven)
// ─────────────────────────────────────────────────────────────────────────────

import { NextRequest, NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { authOptions } from "@/lib/auth";
import { userKey } from "@/lib/user-key";

const NOTIFIER_URL = process.env.NOTIFIER_URL ?? "http://localhost:8090";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const session = await getServerSession(authOptions);
  const userEmail = session?.user?.email;

  if (!userEmail) {
    return NextResponse.json({ error: "Unauthenticated" }, { status: 401 });
  }

  // Set to empty where no notifier runs. The browser then refreshes on a timer.
  if (!NOTIFIER_URL) return new Response(null, { status: 204 });

  try {
    const upstream = await fetch(`${NOTIFIER_URL}/events/stream`, {
      headers: {
        "x-user-key": userKey(userEmail),
        accept: "text/event-stream",
      },
      cache: "no-store",
      // Abort the upstream connection when the browser disconnects
      signal: req.signal,
    });

    if (!upstream.ok || !upstream.body) {
      return NextResponse.json({ error: "Notifier unavailable" }, { status: 502 });
    }

    return new Response(upstream.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    // Notifier down → 502 tells the client hook to fall back to polling
    return NextResponse.json({ error: "Notifier unreachable" }, { status: 502 });
  }
}
