// Canonical public origin, used for absolute URLs in metadata (Open Graph
// images must be absolute). NEXT_PUBLIC_SITE_URL wins; NEXTAUTH_URL is the
// same origin in every deployment we ship.
export const siteUrl = (process.env.NEXT_PUBLIC_SITE_URL || process.env.NEXTAUTH_URL || "http://localhost:3000").replace(/\/$/, "");

export const SITE = {
  name: "Lexa",
  title: "Lexa — Understand what you're agreeing to",
  description:
    "Lexa reads contracts, checkout pages, emails and policies for the obligations, charges and rights hiding in them — and shows you the exact sentence behind every finding.",
};
