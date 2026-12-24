import Link from "next/link";

/** "Lexa" set in the serif, with the red pencil's tick under the x. */
export default function Wordmark({ href = "/", className = "", tone = "ink" }: { href?: string; className?: string; tone?: "ink" | "paper" }) {
  return (
    <Link href={href} aria-label="Lexa — home" className={`group inline-flex items-baseline ${className}`}>
      <span className={`display text-title leading-none tracking-[-0.03em] ${tone === "paper" ? "text-paper" : "text-ink"}`}>
        Le
        <span className="relative">
          x
          <svg aria-hidden viewBox="0 0 20 8" className="absolute -bottom-1 left-[-10%] w-[120%] overflow-visible">
            <path d="M1 5 C 6 2, 12 7, 19 3" pathLength={1} strokeDasharray="1" className="ink-stroke transition-[stroke-dashoffset] duration-500 group-hover:[stroke-dashoffset:1]" strokeWidth="1.8" />
          </svg>
        </span>
        a
      </span>
    </Link>
  );
}
