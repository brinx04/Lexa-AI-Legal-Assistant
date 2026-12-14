# Lexa roadmap

What comes next, in priority order. Each item names the reason it isn't built yet: what is missing, not just effort.

## Now: trust and measurement

1. **Lawyer-annotated eval set.** The six cases in `backend/evals/cases/` were written by us. Their expected findings
   reflect our judgement, not a practitioner's. Next: 30–50 real-world documents (offer letters, rental agreements,
   SaaS terms, loan app notices), each annotated independently by two qualified reviewers. Track recall, false-alarm rate
   and attention-level agreement per pipeline version, and block prompt changes that regress them.
2. **User feedback on findings.** "This is wrong / this missed something" on each finding, stored against the
   `AnalysisRun`. Feeds the eval set; never used to train on user documents without consent.
3. **Retention controls.** A per-account setting to auto-delete text, findings and chat after N days. A visible export
   of everything stored.

## Next: better reading

4. **Reranker.** Hybrid retrieval (vector + full-text, RRF) is in place. A cross-encoder reranker over the top ~30 candidates
   would improve Ask answers on long documents. Waiting on eval data that measures answer quality first.
5. **Authoritative legal corpus.** Legal context today is general and model-written. Indian Kanoon results are shown only as
   *unverified related reading*: keyword search can't tell whether a judgment supports a point. The real fix is a
   curated, versioned corpus (India Code bare acts, official notifications, consumer-protection and RBI digital-lending
   guidelines, DPDP Act and Rules) with section-level retrieval. A finding may cite a provision only if the provision's text
   is retrieved and shown. Needs licensing and an update process before it can be trusted.
6. **Document versions.** Upload a revised draft and see which commitments changed, were added or were removed, using
   the stable segment and evidence model.
7. **Deadline export.** Things-to-keep-track-of items as calendar events (`.ics`), only when a concrete date is stated.

## Later: meeting people where terms appear

8. **Browser extension.** Read the checkout, sign-up or consent screen you're looking at, without copy-paste. Most binding
   terms people meet aren't in documents. Needs a strict privacy design: page text is read only on click and is
   never captured passively.
9. **Audio and calls.** Recorded sales calls and verbal offers transcribed and read for commitments. Needs consent
   handling per jurisdiction.
10. **Multilingual reading.** Hindi and regional-language terms (and mixed-language messages), with evidence still verified
    against the original script.

## Deliberately not planned

- **A numeric "safety score".** It can't be justified per document and invites false reassurance. Attention levels plus
  evidence are more honest.
- **Verdicts of illegality or enforceability.** Those depend on facts and law Lexa can't see. Lexa flags things and
  suggests questions; it doesn't adjudicate.
- **More agents for their own sake.** New model stages are added only when an eval shows they improve recall or
  precision on verified evidence.
- **WebGL on the marketing site.** CSS 3D on real text gives the effect without hurting accessibility or mobile
  performance.
