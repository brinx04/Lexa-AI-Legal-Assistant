import type { MetadataRoute } from "next";
import { SAMPLES } from "@/lib/samples";
import { siteUrl } from "@/lib/site";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: siteUrl, changeFrequency: "monthly", priority: 1 },
    ...SAMPLES.map((s) => ({ url: `${siteUrl}/sample/${s.id}`, changeFrequency: "monthly" as const, priority: 0.8 })),
  ];
}
