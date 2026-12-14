import type { ReactNode } from "react";

/**
 * Quoted source text, with typographic marks that hang into the margin so the
 * words themselves stay flush with the column. Use for every extracted clause,
 * citation and suggested question — evidence should look like evidence.
 */
export default function Quote({ children, className = "", inline = false }: { children: ReactNode; className?: string; inline?: boolean }) {
  if (inline) return <span className={className}>&ldquo;{children}&rdquo;</span>;
  return <span className={`hang block [overflow-wrap:anywhere] ${className}`}>&ldquo;{children}&rdquo;</span>;
}
