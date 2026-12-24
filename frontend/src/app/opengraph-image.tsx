import { ImageResponse } from "next/og";

// The social preview: the page itself, annotated — not a logo on a gradient.
// Fonts are fetched (as TTF) from Google Fonts at build time; if that fails
// (offline build), the image still renders with the default face.

export const alt = "Lexa — The fine print shouldn't decide for you.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const PAPER = "#f2efe7";
const INK = "#1b1a17";
const INK_2 = "#4d4a44";
const INK_3 = "#68645b";
const VERMILION = "#b63d2e";
const VERMILION_DEEP = "#9e3324";

async function googleFont(family: string, axes: string, text: string): Promise<ArrayBuffer | null> {
  try {
    const css = await (await fetch(`https://fonts.googleapis.com/css2?family=${family}:${axes}&text=${encodeURIComponent(text)}`)).text();
    const url = css.match(/src: url\((.+?)\) format\('(?:opentype|truetype)'\)/)?.[1];
    return url ? await (await fetch(url)).arrayBuffer() : null;
  } catch {
    return null;
  }
}

export default async function OpengraphImage() {
  const serifText = "LexaThe fine printshouldn’t decidefor you.Do nothing for 7 days and you’ve agreed to pay monthly.1";
  const monoText = "NOTES ON THE FINE PRINTCONTRACTS · CHECKOUT PAGES · EMAILS · POLICIES§ 2";
  const [serif, serifItalic, mono] = await Promise.all([
    googleFont("Newsreader", "opsz,wght@72,400", serifText),
    googleFont("Newsreader", "ital,opsz,wght@1,72,400", serifText),
    googleFont("DM+Mono", "wght@500", monoText),
  ]);
  const fonts = [
    serif && { name: "Serif", data: serif, style: "normal" as const, weight: 400 as const },
    serifItalic && { name: "Serif", data: serifItalic, style: "italic" as const, weight: 400 as const },
    mono && { name: "Mono", data: mono, style: "normal" as const, weight: 500 as const },
  ].filter(Boolean) as { name: string; data: ArrayBuffer; style: "normal" | "italic"; weight: 400 | 500 }[];

  const meta = { fontFamily: "Mono", fontSize: 18, letterSpacing: 1.6, color: INK_3 };

  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", background: PAPER, padding: "64px 72px", fontFamily: "Serif", color: INK }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <div style={{ display: "flex", fontSize: 46, letterSpacing: -1.2 }}>Lexa</div>
          <div style={{ display: "flex", ...meta }}>NOTES ON THE FINE PRINT</div>
        </div>

        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between" }}>
          <div style={{ display: "flex", flexDirection: "column", fontSize: 104, lineHeight: 0.98, letterSpacing: -3 }}>
            <div style={{ display: "flex" }}>The fine print</div>
            <div style={{ display: "flex", position: "relative", fontStyle: "italic", color: INK_2 }}>
              shouldn’t decide
              {/* the red pencil */}
              <svg width="560" height="30" viewBox="0 0 560 30" style={{ position: "absolute", left: 0, bottom: -14 }}>
                <path d="M4 18 C 110 8, 220 26, 330 14 S 500 8, 556 17" fill="none" stroke={VERMILION} strokeWidth="5" strokeLinecap="round" />
              </svg>
            </div>
            <div style={{ display: "flex" }}>
              for you<span style={{ color: VERMILION }}>.</span>
            </div>
          </div>
          <div style={{ display: "flex", width: 260, marginBottom: 18, fontStyle: "italic", fontSize: 28, lineHeight: 1.25, color: VERMILION_DEEP, transform: "rotate(-2deg)" }}>
            <span style={{ fontFamily: "Mono", fontStyle: "normal", fontSize: 16, marginRight: 6, marginTop: 2 }}>1</span>
            Do nothing for 7 days and you’ve agreed to pay monthly.
          </div>
        </div>

        <div style={{ display: "flex", ...meta, color: INK_2 }}>CONTRACTS · CHECKOUT PAGES · EMAILS · POLICIES</div>
      </div>
    ),
    { ...size, fonts },
  );
}
