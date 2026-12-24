// SECURITY PROXY — browser → Next.js server → FastAPI
// ─────────────────────────────────────────────────────────────────────────────
// 1. Requires a verified NextAuth session. v1 forwarded anonymous requests
//    *with* the secret key and no identity — and the backend answered those
//    with every user's documents. Now: no session, no request.
// 2. Attaches LEXA_SECRET_API_KEY (server-side only) and X-User-Email from
//    the verified session. The browser can't set either.
// 3. Caps request size before buffering, and never logs user identities.
// ─────────────────────────────────────────────────────────────────────────────

import { NextRequest, NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { authOptions } from "@/lib/auth";

const FASTAPI_BASE_URL = process.env.NEXT_PUBLIC_API_URL;
const SECRET_KEY = process.env.LEXA_SECRET_API_KEY;
const MAX_BODY_BYTES = 16 * 1024 * 1024;
// Only the API surface the UI uses is reachable through the proxy.
const ALLOWED_ROOTS = new Set(["documents", "chat", "compare", "obligations", "limits"]);

async function proxyRequest(req: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  if (!FASTAPI_BASE_URL || !SECRET_KEY) {
    return NextResponse.json({ error: "Lexa is not configured on this server." }, { status: 500 });
  }

  const session = await getServerSession(authOptions);
  const userEmail = session?.user?.email;
  if (!userEmail) {
    return NextResponse.json({ error: "Please sign in." }, { status: 401 });
  }

  const { path } = await params;
  if (!path.length || !ALLOWED_ROOTS.has(path[0]) || path.some((p) => p === ".." || p.includes("/"))) {
    return NextResponse.json({ error: "Not found." }, { status: 404 });
  }

  const declared = Number(req.headers.get("content-length") ?? 0);
  if (declared > MAX_BODY_BYTES) {
    return NextResponse.json({ error: "That file is too large." }, { status: 413 });
  }

  const search = req.nextUrl.searchParams.toString();
  const target = `${FASTAPI_BASE_URL}/${path.map(encodeURIComponent).join("/")}${search ? `?${search}` : ""}`;

  const headers = new Headers();
  const contentType = req.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  headers.set("x-api-key", SECRET_KEY);
  headers.set("x-user-email", userEmail);

  let body: ArrayBuffer | undefined;
  if (req.method !== "GET" && req.method !== "HEAD") {
    body = await req.arrayBuffer();
    if (body.byteLength > MAX_BODY_BYTES) {
      return NextResponse.json({ error: "That file is too large." }, { status: 413 });
    }
  }

  try {
    const upstream = await fetch(target, { method: req.method, headers, body, cache: "no-store" });
    return new NextResponse(await upstream.arrayBuffer(), {
      status: upstream.status,
      headers: { "content-type": upstream.headers.get("content-type") ?? "application/json" },
    });
  } catch {
    return NextResponse.json({ error: "Lexa's analysis service is unreachable right now." }, { status: 502 });
  }
}

export const GET = proxyRequest;
export const POST = proxyRequest;
export const PUT = proxyRequest;
export const DELETE = proxyRequest;
