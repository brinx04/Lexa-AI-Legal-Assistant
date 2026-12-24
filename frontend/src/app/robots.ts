import type { MetadataRoute } from "next";
import { siteUrl } from "@/lib/site";

// Only the public site is indexable; the workspace and auth routes are private.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/app", "/api", "/signin"] },
    sitemap: `${siteUrl}/sitemap.xml`,
  };
}
