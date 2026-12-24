// Hand-drawn annotation marks — Lexa's signature. Each mark wraps a run of
// text and draws a red-pencil stroke around/under it. Marks are "drawn" with
// a clip reveal (class `ink` on the <svg> is the animation hook; see drawIn).

import type { ReactNode } from "react";

type Kind = "underline" | "circle" | "box" | "strike";

// Explicit width AND height: an absolutely positioned <svg> is a replaced
// element, so left+right alone would size it from its aspect ratio instead.
const PATHS: Record<Kind, { d: string; viewBox: string; className: string }> = {
  underline: {
    viewBox: "0 0 100 12",
    d: "M1 7 C 18 4, 34 9, 52 6 S 84 4, 99 7",
    className: "left-[-2%] w-[104%] bottom-[-0.32em] h-[0.42em]",
  },
  circle: {
    viewBox: "0 0 100 44",
    d: "M10 23 C 9 8, 88 3, 95 20 C 99 36, 28 42, 10 30 C 3 24, 14 10, 40 7",
    className: "left-[-14%] w-[128%] top-[-38%] h-[176%]",
  },
  box: {
    viewBox: "0 0 100 40",
    d: "M3 5 L 97 3 L 98 36 L 2 37 Z",
    className: "left-[-6%] w-[112%] top-[-22%] h-[144%]",
  },
  strike: {
    viewBox: "0 0 100 12",
    d: "M1 7 C 30 5, 70 8, 99 5",
    className: "left-[-2%] w-[104%] top-[30%] h-[0.4em]",
  },
};

export function Ink({
  kind = "underline",
  children,
  width = 2,
  className = "",
}: {
  kind?: Kind;
  children: ReactNode;
  width?: number;
  className?: string;
}) {
  const p = PATHS[kind];
  return (
    <span className={`relative inline whitespace-nowrap ${className}`}>
      {children}
      <svg
        aria-hidden
        viewBox={p.viewBox}
        preserveAspectRatio="none"
        className={`ink pointer-events-none absolute overflow-visible ${p.className}`}
      >
        <path
          className="ink-stroke"
          d={p.d}
          strokeWidth={width}
          vectorEffect="non-scaling-stroke"
        />
      </svg>
    </span>
  );
}

/** A margin note in the red pencil's voice. `onDark` switches to the light vermilion (6.7:1 on ink). */
export function MarginNote({ n, children, className = "", onDark = false }: { n: number | string; children: ReactNode; className?: string; onDark?: boolean }) {
  const tone = onDark ? "text-vermilion-light" : "text-vermilion-deep";
  return (
    <p className={`note serif italic leading-snug ${tone} ${className}`}>
      <span className={`mr-1 align-super font-mono text-label not-italic leading-none ${tone}`}>{n}</span>
      {children}
    </p>
  );
}

/** Small superscript reference number placed in running text. */
export function Ref({ n }: { n: number | string }) {
  return <sup className="ml-0.5 font-mono text-label not-italic leading-none text-vermilion-deep">{n}</sup>;
}
