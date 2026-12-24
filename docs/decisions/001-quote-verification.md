# 1. How a quote earns "verified"

**Problem.** Near matches were accepted at 86% overall similarity. "30 days" against "90 days" scored 0.988 and
"shall not" against "shall" 0.956, so a changed meaning could be shown as verified evidence.

**Options**
- Exact matches only. Safest, but one scanning error or dropped article loses a real finding.
- A higher threshold. Doesn't work: the wrong quotes above score higher than many harmless typos.
- Ask a second model to judge. Slower, costs money, and the check itself could be wrong.
- Compare word by word, and refuse differences that can change meaning.

**Choice.** Word by word. Numbers must be identical, in order. Negations, conditions ("unless", "only", "before") and
the must/may distinction must match. Employer/employee style swaps and added content words are refused. Typos,
punctuation and small filler words are allowed. The page shows the matched source text, never the model's wording.

**Added 2026-12-24: exact, but cut short.** "be entitled to a refund" is an exact quote from "shall not be entitled to a
refund", scored 1.0, and says the opposite. Rejecting such quotes would lose real findings, so the sentence is shown instead:
if the part left out holds a negation or a condition ("not", "no", "unless", "except", "only if" and similar), the shown quote
grows to the whole sentence. If the sentence began in an earlier segment ("The tenant shall not:"), that part is shown too.
Full stops in "Rs." or "8.1." don't count as the end of a sentence. When in doubt it shows too much rather than too little.
Two findings from one sentence stay separate, because duplicates are judged by what the model quoted.

**Trade-off.** Some genuine findings with sloppy quotes are now dropped, and counted as dropped. On 33 quotes from six
synthetic cases (2026-12-24, `gemini-3.5-flash-lite`) none were lost, but all 33 were exact, so this says little about
scanned documents. The word lists are English only. A condition in a
separate sentence ("This does not apply if…") isn't pulled in; the highlighted passage in the full text lets a reader see it.
