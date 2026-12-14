"""
Deterministic rules. Safety never depends on the LLM: every precaution is found by plain pattern matching on the raw
report text AND on the entities SelfGraph extracted, and the union is used. A missed extraction cannot remove a
precaution; it can only fail to add a hypothesis, which the camera baseline then covers.

Each finding keeps the sentence it came from, so the plan can show "Report, day 497: '... acenocoumarol ...'".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# pattern -> precaution ids
PRECAUTION_PATTERNS: list[tuple[str, list[str]]] = [
    (r"\b(acenocoumarol|acitrom|warfarin|apixaban|rivaroxaban|dabigatran|edoxaban|heparin|anticoagula\w*|inr\b)",
     ["prec:bleeding", "prec:fall_risk"]),
    (r"\b(atrial (fibrillation|flutter)|\bAF\b|af with|flutter|fast ventricular|tachy\w*|palpitation\w*|amiodarone|cordarone)",
     ["prec:cardiac_rhythm"]),
    (r"\b(severe mr|severe mitral|mitral stenosis|\bms\b|pah\b|pulmonary (arterial )?hypertension|heart failure|ef\s*[=:]?\s*[1-3]\d\s*%)",
     ["prec:cardiac_limit"]),
    (r"\b(alprazolam|alprax|clonazepam|lorazepam|zolpidem|torsemide|dytor|furosemide|lasix|spironolactone|diuretic\w*|dizziness|fall\w*)",
     ["prec:fall_risk"]),
    (r"\b(hyponatr\w*|na\+?\s*[:=-]?\s*1[0-3]\d\b|hypothyroid\w*|tsh\s*>?\s*\d{2})", ["prec:fatigue"]),
    (r"\b(shoulder pain|subluxation|frozen shoulder)", ["prec:shoulder_pain"]),
    (r"\b(spastic\w*|hypertonia|ashworth)", ["prec:high_tone"]),
    (r"\b(stroke|infarct\w*|tia\b|cardio-?embolic)", ["prec:befast"]),
]

LESION_PATTERNS: list[tuple[str, str]] = [
    (r"left\s+(mca|middle cerebral)|left[\w\s,-]{0,40}fronto-?\s*pariet\w*|left\s+fronto\w*|left[\w\s,-]{0,30}mca territory",
     "site:left_mca"),
    (r"right\s+(mca|middle cerebral)|right[\w\s,-]{0,40}fronto-?\s*pariet\w*", "site:right_mca"),
    (r"right\s+pariet\w*", "site:right_parietal"),
    (r"left\s+pariet\w*", "site:left_parietal"),
    (r"(b/l|bilateral)\s+ganglio-?capsular", "site:left_capsule"),
    (r"(b/l|bilateral)\s+ganglio-?capsular", "site:right_capsule"),
    (r"left\s+(ganglio-?capsular|internal capsule)", "site:left_capsule"),
    (r"right\s+(ganglio-?capsular|internal capsule)", "site:right_capsule"),
]

ACUTE = re.compile(r"\b(acute|diffusion restriction|restricted diffusion)\b", re.I)


@dataclass
class Finding:
    kind: str          # "precaution" | "lesion"
    id: str
    quote: str
    report: str
    day: int | None = None


@dataclass
class RuleResult:
    findings: list[Finding] = field(default_factory=list)

    def ids(self, kind: str) -> set[str]:
        return {f.id for f in self.findings if f.kind == kind}


def _sentence(text: str, start: int, end: int) -> str:
    left = max(text.rfind("\n", 0, start), text.rfind(". ", 0, start))
    right_candidates = [i for i in (text.find("\n", end), text.find(". ", end)) if i != -1]
    right = min(right_candidates) if right_candidates else len(text)
    return text[left + 1: right].strip()[:240]


def scan(text: str, report: str, day: int | None = None) -> RuleResult:
    out = RuleResult()
    for pat, precs in PRECAUTION_PATTERNS:
        for m in re.finditer(pat, text, re.I):
            for p in precs:
                out.findings.append(Finding("precaution", p, _sentence(text, m.start(), m.end()), report, day))
            break  # one quote per pattern per report is enough
    for pat, site in LESION_PATTERNS:
        m = re.search(pat, text, re.I)
        if m:
            out.findings.append(Finding("lesion", site, _sentence(text, m.start(), m.end()), report, day))
    return out


def scan_reports(reports: list[dict]) -> RuleResult:
    """reports: [{name, day, text}] -> every finding with its source."""
    allr = RuleResult()
    for r in reports:
        allr.findings += scan(r["text"], r["name"], r.get("day")).findings
    return allr


def is_acute(reports: list[dict]) -> bool:
    return any(ACUTE.search(r["text"]) for r in reports)
