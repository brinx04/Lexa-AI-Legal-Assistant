import type { NextConfig } from "next";

// Without a backend the site is a sample demo: no sign-in, no uploads. Decided when building,
// because the public pages are static. The Docker image always belongs to a backend whose
// address is only known when it starts, so its Dockerfile sets LEXA_HAS_BACKEND.
const demo = !process.env.NEXT_PUBLIC_API_URL && !process.env.LEXA_HAS_BACKEND;

const nextConfig: NextConfig = {
  env: { NEXT_PUBLIC_DEMO: demo ? "1" : "" },
  async redirects() {
    return demo ? ["/app/:path*", "/signin"].map((source) => ({ source, destination: "/sample/offer", permanent: false })) : [];
  },
  async rewrites() {
    // The API routes exist in the code, but have nothing to talk to.
    return { beforeFiles: demo ? [{ source: "/api/:path*", destination: "/not-in-the-demo" }] : [], afterFiles: [], fallback: [] };
  },
  // Standalone output: `next build` emits a self-contained server bundle in
  // .next/standalone, so the Docker image ships without node_modules bloat.
  // Vercel packages the site itself.
  output: process.env.VERCEL ? undefined : "standalone",
  // Pin the workspace root — a stray lockfile elsewhere on disk must never
  // make Turbopack re-root the project (breaks the RSC client manifest).
  turbopack: {
    root: __dirname,
  },
};

export default nextConfig;
