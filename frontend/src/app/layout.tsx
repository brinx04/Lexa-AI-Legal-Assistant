import type { Metadata, Viewport } from "next";
import { DM_Mono, IBM_Plex_Sans, Newsreader } from "next/font/google";
import { SITE, siteUrl } from "@/lib/site";
import Providers from "./providers";
import "./globals.css";

// Newsreader: an editorial serif with optical sizes and true italics — large
// headlines, long-form source text and margin notes all from one family.
// IBM Plex: an institutional, slightly technical sans + mono for the
// instrument side of the product (labels, metadata, section numbers).
const newsreader = Newsreader({
  variable: "--font-newsreader",
  subsets: ["latin"],
  style: ["normal", "italic"],
  axes: ["opsz"],
  display: "swap",
});

const plexSans = IBM_Plex_Sans({
  variable: "--font-plex-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  display: "swap",
});

// DM Mono: slashed zero by default, so clause and ID references can never
// confuse 0 and O (Plex Mono's zero is dotted, with no slashed alternate in
// the hosted build).
const mono = DM_Mono({
  variable: "--font-mono-face",
  subsets: ["latin"],
  weight: ["400", "500"],
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: { default: SITE.title, template: "%s · Lexa" },
  description: SITE.description,
  applicationName: SITE.name,
  openGraph: {
    type: "website",
    siteName: SITE.name,
    title: SITE.title,
    description: SITE.description,
    url: "/",
    locale: "en_IN",
  },
  twitter: { card: "summary_large_image", title: SITE.title, description: SITE.description },
  formatDetection: { telephone: false, email: false, address: false },
};

export const viewport: Viewport = { themeColor: "#f2efe7", colorScheme: "light" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${newsreader.variable} ${plexSans.variable} ${mono.variable}`}>
      <body className="min-h-screen-s">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
