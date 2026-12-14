"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Two-step destructive action: the first click arms it, the second confirms.
 * (v1 deleted documents on a single click of a hover-only icon.)
 */
export default function ConfirmButton({
  onConfirm,
  label,
  confirmLabel = "Click again to delete",
  className = "",
  children,
}: {
  onConfirm: () => void | Promise<void>;
  label: string;
  confirmLabel?: string;
  className?: string;
  children?: React.ReactNode;
}) {
  const [armed, setArmed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  return (
    <button
      type="button"
      aria-label={armed ? confirmLabel : label}
      onClick={(e) => {
        e.stopPropagation();
        e.preventDefault();
        if (armed) {
          setArmed(false);
          void onConfirm();
          return;
        }
        setArmed(true);
        timer.current = setTimeout(() => setArmed(false), 3500);
      }}
      onBlur={() => setArmed(false)}
      className={`${className} ${armed ? "text-vermilion-deep" : ""}`}
    >
      {armed ? <span className="text-caption font-medium">{confirmLabel}</span> : children ?? label}
    </button>
  );
}
