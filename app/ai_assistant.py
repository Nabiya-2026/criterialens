"""Zero-cost cited Q&A assistant supporting deterministic retrieval, local Ollama, and free-tier APIs."""

from __future__ import annotations

import os
import re
from typing import Iterable
import requests

from app.ctgov_client import TrialSummary
from app.comparator import split_eligibility_criteria


STOPWORDS = {
    "what", "which", "where", "when", "who", "how", "are", "the", "and", "for",
    "with", "from", "that", "this", "across", "trials", "trial", "study", "studies",
    "have", "used", "common", "between", "about", "there", "into", "their",
}


def build_evidence_snippets(
    question: str, trials: Iterable[TrialSummary], max_snippets: int = 8
) -> list[dict[str, str]]:
    """Retrieve the most relevant lines from loaded trials using lightweight keyword scoring."""
    tokens = [
        tok for tok in re.findall(r"[a-z0-9]+", question.lower())
        if len(tok) > 2 and tok not in STOPWORDS
    ]

    candidates: list[tuple[int, str, str, str]] = []
    for trial in trials:
        parsed = split_eligibility_criteria(trial.eligibility_criteria)
        pool: list[tuple[str, str]] = []
        for outcome in trial.primary_outcomes:
            pool.append(("Primary Endpoint", outcome))
        for item in parsed.inclusion:
            pool.append(("Inclusion", item))
        for item in parsed.exclusion:
            pool.append(("Exclusion", item))
        if trial.brief_summary:
            pool.append(("Summary", trial.brief_summary[:280]))

        for section, text in pool:
            lower = text.lower()
            score = sum(2 for tok in tokens if tok in lower)
            if section == "Primary Endpoint" and any(
                w in question.lower() for w in ("endpoint", "outcome", "measure", "primary")
            ):
                score += 3
            if section in ("Inclusion", "Exclusion") and any(
                w in question.lower() for w in ("criteria", "eligib", "inclu", "exclu", "age", "egfr")
            ):
                score += 2
            if score > 0 or not tokens:
                candidates.append((score, trial.nct_id, section, text))

    candidates.sort(key=lambda item: item[0], reverse=True)
    selected = candidates[:max_snippets]
    return [
        {"nct_id": nct, "section": sec, "text": txt}
        for _, nct, sec, txt in selected
    ]


def answer_deterministic(question: str, trials: list[TrialSummary]) -> str:
    """Answer purely from retrieved trial snippets with NCT citations (no LLM needed)."""
    if not trials:
        return "No trials are loaded yet. Search ClinicalTrials.gov or load the demo trials first."

    snippets = build_evidence_snippets(question, trials)
    if not snippets:
        return (
            "No direct keyword matches were found in the currently loaded trials. "
            "Try terms like `endpoint`, `HbA1c`, `eGFR`, `age`, `exclusion`, or `pregnancy`."
        )

    lines = [
        "**Evidence retrieved from loaded ClinicalTrials.gov records (Deterministic Mode):**",
        "",
    ]
    for item in snippets:
        lines.append(f"- **[{item['nct_id']}] ({item['section']}):** {item['text']}")
    return "\n".join(lines)


def answer_with_ollama(
    question: str,
    trials: list[TrialSummary],
    model: str = "llama3.2",
    base_url: str = "http://localhost:11434",
) -> str:
    """Query a local free Ollama instance grounded strictly on retrieved trial snippets."""
    snippets = build_evidence_snippets(question, trials, max_snippets=10)
    context = "\n".join(
        f"[{s['nct_id']} | {s['section']}] {s['text']}" for s in snippets
    )
    prompt = (
        "You are CriteriaLens, a clinical research protocol assistant. "
        "Answer ONLY using the provided ClinicalTrials.gov snippets and cite [NCT...] IDs.\n\n"
        f"Evidence:\n{context}\n\nQuestion: {question}"
    )
    resp = requests.post(
        f"{base_url.rstrip('/')}/api/generate",
        json={"model": model, "prompt": prompt, "stream": False},
        timeout=45,
    )
    resp.raise_for_status()
    return resp.json().get("response", "").strip() or answer_deterministic(question, trials)


def answer_with_openai_compatible(
    question: str,
    trials: list[TrialSummary],
    api_key: str,
    base_url: str,
    model: str,
) -> str:
    """Query a free-tier OpenAI-compatible endpoint (e.g., Groq or Gemini OpenAI endpoint)."""
    if not api_key.strip():
        raise ValueError("API key is empty.")

    snippets = build_evidence_snippets(question, trials, max_snippets=10)
    context = "\n".join(
        f"[{s['nct_id']} | {s['section']}] {s['text']}" for s in snippets
    )
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are CriteriaLens, a clinical trial benchmark assistant. "
                    "Use only the provided evidence and always cite [NCT...] identifiers."
                ),
            },
            {
                "role": "user",
                "content": f"Evidence:\n{context}\n\nQuestion: {question}",
            },
        ],
    }
    resp = requests.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    choices = data.get("choices", [])
    if not choices:
        return answer_deterministic(question, trials)
    return choices[0].get("message", {}).get("content", "").strip()


def run_qa(
    question: str,
    trials: list[TrialSummary],
    mode: str = "deterministic",
    ollama_url: str | None = None,
    ollama_model: str | None = None,
    api_key: str | None = None,
    api_base_url: str | None = None,
    api_model: str | None = None,
) -> str:
    """Dispatch Q&A to deterministic mode, local Ollama, or free-tier OpenAI-compatible API."""
    if mode == "ollama":
        return answer_with_ollama(
            question,
            trials,
            model=ollama_model or os.getenv("OLLAMA_MODEL", "llama3.2"),
            base_url=ollama_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        )
    if mode == "cloud_api":
        return answer_with_openai_compatible(
            question,
            trials,
            api_key=api_key or os.getenv("LLM_API_KEY", ""),
            base_url=api_base_url
            or os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
            model=api_model or os.getenv("LLM_MODEL", "llama-3.1-8b-instant"),
        )
    return answer_deterministic(question, trials)
