"""
Make eval cases from CUAD, contracts labelled by legal experts.

    curl -LO https://github.com/TheAtticusProject/cuad/raw/main/data.zip
    python -m evals.import_cuad data.zip

Takes every contract of CUAD's own test split that is short enough to be affordable and has
enough labels a reader of a contract would care about. The rule picks, not a person, so easy
contracts can't be favoured. Also writes the contract used by scripts/measure/reading_time.py.
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SHA256 = "f8161d18bea4e9c05e78fa6dda61c19c846fb8087ea969c172753bc2f45b999a"
MAX_CHARS, MIN_LABELS = 16_500, 3
SOURCE = "CUAD v1, The Atticus Project, CC BY 4.0, https://doi.org/10.5281/zenodo.4595826"

# CUAD's label -> the Lexa categories that would be a fair name for it. This mapping is ours, not theirs.
# Left out: names and dates, and labels about licence details that have no counterpart in Lexa.
CATEGORIES = {
    "Governing Law": ["dispute"],
    "Anti-Assignment": ["restriction"],
    "Cap On Liability": ["liability"],
    "Uncapped Liability": ["liability"],
    "Liquidated Damages": ["financial", "liability"],
    "Insurance": ["obligation", "liability", "conditional_obligation"],
    "Audit Rights": ["right", "obligation", "other_party_discretion"],
    "Revenue/Profit Sharing": ["financial", "obligation"],
    "Minimum Commitment": ["financial", "obligation"],
    "Exclusivity": ["restriction"],
    "Non-Compete": ["restriction"],
    "No-Solicit Of Customers": ["restriction"],
    "No-Solicit Of Employees": ["restriction"],
    "Non-Disparagement": ["restriction"],
    "Termination For Convenience": ["termination", "right", "other_party_discretion"],
    "Renewal Term": ["auto_renewal", "termination", "deadline"],
    "Notice Period To Terminate Renewal": ["auto_renewal", "termination", "deadline"],
    "Change Of Control": ["termination", "restriction", "other_party_discretion"],
    "Covenant Not To Sue": ["waiver", "restriction"],
    "Ip Ownership Assignment": ["ip_ownership"],
    "Joint Ip Ownership": ["ip_ownership"],
    "License Grant": ["ip_ownership", "right"],
    "Warranty Duration": ["representation", "deadline", "right"],
    "Post-Termination Services": ["obligation", "termination", "conditional_obligation"],
}


def main(path: str) -> None:
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        sys.exit("This isn't the file these cases were made from.")
    with zipfile.ZipFile(path) as z:
        contracts = json.loads(z.read("test.json"))["data"]
    out = ROOT / "cuad"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.json"):
        old.unlink()
    for c in contracts:
        paragraph = c["paragraphs"][0]
        text = paragraph["context"]
        labels = {q["id"].split("__")[-1]: [a["text"] for a in q["answers"]] for q in paragraph["qas"] if q["answers"]}
        expected = [{"id": k, "categories": CATEGORIES[k], "passages": v} for k, v in labels.items() if k in CATEGORIES]
        if len(text) > MAX_CHARS or len(expected) < MIN_LABELS:
            continue
        name = re.sub(r"[^a-z0-9]+", "_", c["title"].split("_")[0].lower()).strip("_")
        case = {"source": SOURCE, "title": c["title"], "text": text, "expected": expected}
        (out / f"{name}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{name}: {len(text)} characters, {len(expected)} labels")

    # About 500 words a page: the contract closest to 5,000 words.
    ten = min(contracts, key=lambda c: abs(len(c["paragraphs"][0]["context"].split()) - 5000))
    text = ten["paragraphs"][0]["context"]
    (ROOT.parent / "scripts/measure/contract_10_pages.json").write_text(
        json.dumps({"source": f"{ten['title']}. {SOURCE}", "text": text}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"10 pages: {ten['title'][:60]}, {len(text.split())} words")


if __name__ == "__main__":
    main(sys.argv[1])
