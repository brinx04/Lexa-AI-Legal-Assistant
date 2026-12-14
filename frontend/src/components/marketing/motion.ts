"use client";

// GSAP setup shared by marketing sections. Registered once, client-side only.
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useGSAP } from "@gsap/react";

if (typeof window !== "undefined") {
  gsap.registerPlugin(ScrollTrigger, useGSAP);
}

export { gsap, ScrollTrigger, useGSAP };

/** Animations only run when the user hasn't asked for reduced motion. The
 *  markup's default state is the *finished* state, so reduced-motion and
 *  no-JS visitors see everything, just without movement. */
export const MOTION_OK = "(prefers-reduced-motion: no-preference)";
export const MOTION_OK_WIDE = "(prefers-reduced-motion: no-preference) and (min-width: 900px)";

/** Hidden state for an annotation before it is drawn (generous negative
 *  insets so round caps and loops outside the box are never trimmed). */
export const INK_HIDDEN = "inset(-40% 100% -40% -8%)";
const INK_SHOWN = "inset(-40% -8% -40% -8%)";

/** "Draw" annotation marks (class `ink` on the <svg>) with a left-to-right
 *  reveal. A clip reveal rather than stroke dashes: the strokes use
 *  non-scaling-stroke, which makes pathLength-normalised dashes unreliable. */
export function drawIn(tl: gsap.core.Timeline, targets: gsap.TweenTarget, at?: gsap.Position, duration = 0.6) {
  tl.fromTo(targets, { clipPath: INK_HIDDEN }, { clipPath: INK_SHOWN, duration, ease: "power2.inOut", stagger: 0.12 }, at);
  return tl;
}
