# Lexa design system

**Annotated evidence.** Lexa looks like a careful reader's copy of a document: paper, ink, and one red pencil. The
public site may be cinematic; the workspace stays calm. Every visual effect has to explain something. Every finding
stays attached to the sentence it came from.

Tokens live in [`frontend/src/app/globals.css`](../frontend/src/app/globals.css) (`@theme`). Component classes sit in
`@layer components`, so a Tailwind utility can always override them. `npm run lint:design` checks the rules a
machine can verify, and `npm run lint` runs it after ESLint.

## Tokens

| Group | Tokens | Notes |
| --- | --- | --- |
| Neutrals | `sheet` `paper` `paper-2` `paper-3` `rule` `stone` `ink-3` `ink-2` `ink` `ink-deep` | One hue (OKLCH h≈90). `stone` and `rule` are for lines only, never text on paper. |
| Accents | `vermilion-light` `vermilion` `vermilion-deep` · `ochre` · `moss` `moss-deep` | Vermilion is the pencil, kept for annotations and "needs your attention". Use `vermilion-light` on dark surfaces. |
| Type | `text-label` 12 · `caption` 13.5 · `ui` 14.5 · `body` 16 · `read` 17 · `lead` 19 · `subhead` 22 · `title` 27 · `figure` 44 · `figure-lg` 60 | Display headlines use `clamp()` sized to their column. |
| Faces | Newsreader (`.serif`, `.display`) · IBM Plex Sans · DM Mono (`.meta`, `font-mono`) | DM Mono's zero is slashed by default. |
| Shadows | `shadow-sheet` · `shadow-pop` · `shadow-lift` · `shadow-float` | Tinted umber on paper and deep ink on dark, never black. |
| Surfaces | `.sheet` · `.on-dark` · `.grain` | `.on-dark` sets ink background, paper text, a focus-ring colour and font smoothing. |
| Viewport | `h-screen-s` · `min-h-screen-s` | `100svh` with a `100vh` fallback. |

Contrast on paper: ink 15.1 · ink-2 7.7 · ink-3 5.1 · vermilion 4.9 · vermilion-deep 6.2 · ochre 5.2 ·
moss-deep 5.7. On ink: paper/70 or more ≥ 7.9 · vermilion-light 6.7 · stone 6.7.

## The 17 rules

An item marked ✓ is checked by `lint:design`. The rest are review rules.

1. **Fewer alignment lines.** Whitespace sets hierarchy first. A rule appears only where it carries meaning:
   tab baselines, a sticky header edge, the depicted page itself. List rows, section headers and stat blocks have no
   dividers.
2. **Meta tags and a preview image.** Every public page has a title, a description, Open Graph and Twitter
   tags, and the generated preview (`app/opengraph-image.tsx`), which shows the annotated page rather than a logo
   on a gradient. `/app` and `/signin` are `noindex`, and `robots.ts` disallows them.
3. **Smooth motion (60 fps target, never below 24).** Animate only `transform` and `opacity`, never width or height:
   progress bars use `scaleX`. No blend modes or backdrop filters on surfaces that scroll. Scroll scenes are scrubbed
   and use sticky positioning, not pin spacers. With reduced motion, everything renders in its finished state.
4. **All shades the same hue.** ✓ No raw colours in components. Neutrals step along the paper hue. Each accent keeps
   its hue across its shades. Tints use `color-mix(... transparent)`, which preserves hue.
5. **Buttons on one line.** `.btn` never wraps or shrinks. Related actions sit in `.actions` (one row while it fits)
   and stack only on narrow screens.
6. **Eased gradients.** Any fade uses eased stops (`.scrim-paper`, `.shade-sheet`), never a two-stop linear ramp.
   Gradients are only for depth or for showing that more content scrolls. Never decorative glow.
7. **Slashed zeros.** The mono face is DM Mono, whose default zero is slashed, so section and ID references can't
   confuse 0 and O. IBM Plex Mono was dropped: its zero is dotted, and the hosted build has no slashed alternate
   (verified in a browser). `slashed-zero` is still set for any fallback face that supports it.
8. **Fade overlaps as a group.** Elements that overlap fade through a shared parent, like the hero's `.stack-scene`.
   Depth in 3D stacks comes from an opaque veil (`.ps-veil`), not translucent cards that show through one another.
9. **Highlights stick out.** Evidence marks follow attention: "needs your attention" gets the strongest tint and a
   solid underline, "good to know" the lightest. The active mark adds a ring. "Needs your attention" findings
   keep their full-strength bar even when collapsed.
10. **One design system.** Use tokens and the component classes above. New values go into `@theme`, not into a
    single component.
11. **Keep the focus ring.** ✓ `:focus-visible` uses a 2px `vermilion-deep` outline on paper and paper on dark. Never
    `outline-none`. Fields keep the ring too.
12. **Nothing scrolls sideways.** ✓ No fixed widths over 340px without `max-w-full` or `min()`. Long strings
    (filenames, URLs, quotes) use `overflow-wrap: anywhere`. Grid columns that hold text use `minmax(0,1fr)`. Margin
    notes leave the column only where there is a margin. `body { overflow-x: clip }` is a guard, not a layout
    tool.
13. **No thin, small text.** ✓ Nothing below 12px. Text is never below 4.5:1 contrast, and below 70% paper on dark
    is forbidden. Font smoothing is applied only on dark surfaces, because on paper it thins the strokes. Metadata
    in mono is set at weight 500.
14. **Urgency in words.** Urgency comes from specifics: amounts, time limits, dates. The UI says "In 12 days" only
    when a full calendar date is stated (`dueInWords`). Relative deadlines are shown exactly as written. The
    model is told never to use alarm words, exclamation marks or invented deadlines (`_URGENCY` in
    `backend/app/agents/prompts.py`). Nothing is ever made to look more urgent than the text makes it.
15. **Full screens in svh.** ✓ Use `h-screen-s` and `min-h-screen-s`. Never `dvh` (it jumps as mobile browser
    bars move) and never bare `h-screen`.
16. **Tint shadows on colour.** ✓ Use the shadow tokens only.
17. **Hang the quote marks.** Quoted clauses, citations and suggested questions use `<Quote>`
    (`components/Quote.tsx`) or `.hang`. The opening mark hangs in the margin, natively with
    `hanging-punctuation` where supported and through a negative indent elsewhere. A quote mark replaces the left
    rule that evidence used to have.

## Also never

- The default purple "AI" look, glassmorphism, or generic dashboard templates.
- Scores, gauges or decorative data visualisations. Lexa shows counts, words and evidence.
- Motion that makes legal text harder to read, or that hides information until an animation finishes.
- A finding without its evidence.
