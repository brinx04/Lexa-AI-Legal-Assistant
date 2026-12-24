# Evaluation

Two sets, always reported separately because they were labelled by different people.

| Set | Documents | Labels | Who labelled them |
| --- | --- | --- | --- |
| `cuad/` | 10 real contracts filed with the US SEC | 42 | Legal experts, for [CUAD](https://doi.org/10.5281/zenodo.4595826) (The Atticus Project, CC BY 4.0) |
| `cases/` | 6 invented texts: offer, lease, checkout page, privacy notice, email, NDA | 27 | The author of Lexa. **Not expert labels** |

The CUAD contracts were picked by a rule in `import_cuad.py`, not by hand. Changes to the originals: only some labels are
kept, and each is mapped to Lexa's categories. That mapping was made for Lexa and isn't part of CUAD.

**What the numbers mean** (`scoring.py`, tested in `tests/test_eval_scoring.py`)

- **Recall:** expected items found and filed sensibly. "Passage recall" ignores what Lexa called them.
- **False alarms:** high-attention findings beyond what the case allows. Only the written set has such limits, so for CUAD this
  is not measured.
- **Dropped:** share of what the model proposed that was thrown away because its quote isn't in the document.

There is no "verified evidence" score: a finding with a quote that can't be found is never shown, so it would always be 100%.

**Which model.** Only `gemini-3.5-flash-lite`, without a fallback, so a result never mixes two. A document that Google's limits
interrupted is read again, not scored as wrong; at the daily limit the script saves its progress and continues the next day.
Prompts are not tuned on the CUAD contracts.

**What they don't show.** CUAD covers business contracts under US law, while Lexa's users bring offers and leases, often
Indian. Ten documents are few: one item more or less moves CUAD recall by 2.4 points. One run doesn't show how much results vary.

**Adding a case.** Copy one in `cases/`. Use text you are allowed to publish and without real people's data, write down what
should be found *before* running Lexa, and set `max_high` to the number of findings that deserve high attention.
"This is wrong" reports (`scripts/feedback_report.py`) show which categories need more cases.
