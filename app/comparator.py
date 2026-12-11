"""Protocol parsing, criteria benchmarking, and draft gap analysis (100% open-source)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import io
import re
from typing import Iterable

from app.ctgov_client import TrialSummary

CRITERIA_THEMES: dict[str, tuple[str, ...]] = {
    "Pregnancy / Lactation": ("pregnan", "lactat", "breastfeed", "nursing"),
    "Renal Function (eGFR / CrCl)": ("egfr", "renal", "kidney", "creatinine", "dialysis"),
    "Hepatic Function (ALT / AST / Liver)": ("hepatic", "liver", "alt", "ast", "bilirubin", "cirrhosis"),
    "Cardiovascular History": ("myocardial", "stroke", "heart failure", "nyha", "arrhythmia", "cardiac"),
    "HbA1c / Glycemic Threshold": ("hba1c", "a1c", "glucose", "diabetes"),
    "Prior / Concomitant Therapy": ("prior", "concomitant", "washout", "stable dose", "metformin"),
    "Age Limits": ("aged", "years of age", "age >=", "age <="),
    "Malignancy History": ("malignancy", "cancer", "neoplasm", "tumor"),
    "Informed Consent": ("consent",),
}


@dataclass
class ParsedCriteria:
    """Inclusion and exclusion bullet lines split from a trial's eligibility text."""

    inclusion: list[str]
    exclusion: list[str]


def split_eligibility_criteria(raw_text: str) -> ParsedCriteria:
    """Split ClinicalTrials.gov free-text eligibility into inclusion and exclusion lists."""
    if not raw_text or not raw_text.strip():
        return ParsedCriteria(inclusion=[], exclusion=[])

    text = raw_text.replace("\r\n", "\n")
    inc_match = re.search(r"inclusion\s+criteria\s*:?", text, flags=re.IGNORECASE)
    exc_match = re.search(r"exclusion\s+criteria\s*:?", text, flags=re.IGNORECASE)

    inc_block = ""
    exc_block = ""

    if inc_match and exc_match:
        if inc_match.start() < exc_match.start():
            inc_block = text[inc_match.end() : exc_match.start()]
            exc_block = text[exc_match.end() :]
        else:
            exc_block = text[exc_match.end() : inc_match.start()]
            inc_block = text[inc_match.end() :]
    elif inc_match:
        inc_block = text[inc_match.end() :]
    elif exc_match:
        exc_block = text[exc_match.end() :]
    else:
        inc_block = text

    return ParsedCriteria(
        inclusion=_clean_lines(inc_block),
        exclusion=_clean_lines(exc_block),
    )


def _clean_lines(block: str) -> list[str]:
    lines: list[str] = []
    for raw in block.splitlines():
        cleaned = re.sub(r"^\s*[-*•\d.)]+\s*", "", raw).strip()
        if len(cleaned) >= 4:
            lines.append(cleaned)
    return lines


def summarize_theme_frequency(trials: Iterable[TrialSummary]) -> list[dict[str, object]]:
    """Count how many retrieved trials mention each clinical eligibility theme."""
    trial_list = list(trials)
    counts: Counter[str] = Counter()
    citations: dict[str, list[str]] = {theme: [] for theme in CRITERIA_THEMES}

    for trial in trial_list:
        lower_text = trial.eligibility_criteria.lower()
        for theme, keywords in CRITERIA_THEMES.items():
            if any(kw in lower_text for kw in keywords):
                counts[theme] += 1
                citations[theme].append(trial.nct_id)

    total = max(len(trial_list), 1)
    rows = []
    for theme, count in counts.most_common():
        rows.append(
            {
                "Theme": theme,
                "Trials Matching": count,
                "Coverage (%)": round((count / total) * 100, 1),
                "NCT Citations": ", ".join(citations[theme]),
            }
        )
    return rows


def summarize_primary_endpoints(trials: Iterable[TrialSummary]) -> list[dict[str, str]]:
    """Return a flat, cited table of primary endpoints across trials."""
    rows: list[dict[str, str]] = []
    for trial in trials:
        if not trial.primary_outcomes:
            rows.append(
                {
                    "NCT ID": trial.nct_id,
                    "Phase": trial.phase_label,
                    "Primary Outcome": "Not listed",
                }
            )
            continue
        for outcome in trial.primary_outcomes:
            rows.append(
                {
                    "NCT ID": trial.nct_id,
                    "Phase": trial.phase_label,
                    "Primary Outcome": outcome,
                }
            )
    return rows


def analyze_draft_against_benchmarks(
    draft_text: str, trials: list[TrialSummary]
) -> dict[str, object]:
    """Compare a user's draft protocol text against themes seen in benchmark trials."""
    draft_lower = (draft_text or "").lower()
    benchmark_themes = summarize_theme_frequency(trials)

    covered: list[dict[str, object]] = []
    missing: list[dict[str, object]] = []

    for item in benchmark_themes:
        theme = str(item["Theme"])
        keywords = CRITERIA_THEMES[theme]
        is_present = any(kw in draft_lower for kw in keywords)
        entry = {
            "Theme": theme,
            "Benchmark Coverage (%)": item["Coverage (%)"],
            "Reference Trials": item["NCT Citations"],
        }
        if is_present:
            covered.append(entry)
        else:
            missing.append(entry)

    has_primary_section = any(
        token in draft_lower
        for token in ("primary endpoint", "primary outcome", "objective")
    )
    has_inc = "inclusion" in draft_lower
    has_exc = "exclusion" in draft_lower

    return {
        "has_inclusion_section": has_inc,
        "has_exclusion_section": has_exc,
        "has_primary_endpoint_section": has_primary_section,
        "covered_themes": covered,
        "missing_themes": missing,
    }


def extract_text_from_upload(filename: str, data: bytes) -> str:
    """Extract plain text from uploaded .txt/.md or .pdf (when pypdf is installed)."""
    lower = filename.lower()
    if lower.endswith((".txt", ".md", ".csv")):
        return data.decode("utf-8", errors="replace")

    if lower.endswith(".pdf"):
        try:
            from pypdf import PdfReader  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "PDF support requires 'pypdf'. Install it with: pip install pypdf"
            ) from exc

        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()

    raise ValueError(f"Unsupported file type '{filename}'. Upload .txt, .md, or .pdf.")


def build_markdown_report(query_label: str, trials: list[TrialSummary]) -> str:
    """Generate a clean Markdown benchmark report with NCT citations."""
    lines = [
        f"# CriteriaLens.com — Protocol Benchmark Report",
        f"**Query:** {query_label or 'Custom Selection'}  ",
        f"**Trials Analyzed:** {len(trials)}",
        "",
        "## Trial Overview",
        "| NCT ID | Phase | Status | Enrollment | Sponsor |",
        "|---|---|---|---:|---|",
    ]
    for t in trials:
        enroll = str(t.enrollment) if t.enrollment is not None else "N/A"
        lines.append(
            f"| [{t.nct_id}]({t.url}) | {t.phase_label} | {t.status} | {enroll} | {t.sponsor} |"
        )

    lines.extend(["", "## Primary Endpoints"])
    for t in trials:
        outcomes = "; ".join(t.primary_outcomes) if t.primary_outcomes else "Not listed"
        lines.append(f"- **{t.nct_id}**: {outcomes}")

    themes = summarize_theme_frequency(trials)
    lines.extend(["", "## Common Eligibility Themes"])
    if not themes:
        lines.append("- No recurring standard themes detected in eligibility text.")
    else:
        for row in themes:
            lines.append(
                f"- **{row['Theme']}** — {row['Coverage (%)']}% ({row['NCT Citations']})"
            )

    lines.extend(
        [
            "",
            "---",
            "*Generated by CriteriaLens.com open-source research support MVP. "
            "For informational benchmarking only; not medical or regulatory advice.*",
        ]
    )
    return "\n".join(lines)
