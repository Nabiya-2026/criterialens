# CriteriaLens.com — Open-Source Clinical Trial Protocol & Eligibility Intelligence

An **absolutely free, open-source** startup MVP + static product website inside one self-contained folder.

## What Is Included
- `app/` — Python + Streamlit MVP powered by the public **ClinicalTrials.gov API v2** (no API key required, zero PHI risk):
  - Live trial search by condition, intervention, phase, and status (plus built-in offline demo fallback).
  - Side-by-side inclusion/exclusion criteria parser and primary endpoint table.
  - Recurring eligibility theme analyzer with `NCT` citations.
  - Draft protocol gap checker (`.txt`, `.md`, `.pdf` via `pypdf`, or pasted text).
  - Zero-cost **Deterministic Q&A Mode** (no LLM required) plus optional **Local Ollama** or **Free-Tier Cloud API** support.
  - One-click `.md` benchmark report and `.csv` export.
- `website/` — Clean static startup website for **CriteriaLens.com** (`index.html` + `styles.css`), ready for **$0 hosting** on GitHub Pages or Cloudflare Pages.
- `tests/` — Offline unit tests (`python -m unittest`).

## Quick Start (100% Free Local Run)

1. Install dependencies (optional if `streamlit`, `requests`, and `pandas` are already installed; `pypdf` enables PDF uploads):
   ```bash
   pip install -r requirements.txt
   ```
2. Run the Streamlit app:
   ```bash
   streamlit run app/app.py
   ```
3. Preview the static startup website by opening `website/index.html` in a browser (or deploy `website/` for **$0** on GitHub Pages / Cloudflare Pages).
4. Run tests:
   ```bash
   python -m unittest discover -s tests -v
   ```

## Free Hosting & Kiro Notes
- **App hosting ($0):** Deploy `app/app.py` to **Streamlit Community Cloud** from a GitHub repo.
- **Website hosting ($0):** Deploy `website/` to **GitHub Pages** or **Cloudflare Pages**.
- **Domain:** Register `criterialens.com` (~$10/year on Cloudflare Registrar or Namecheap). Trademark checks on USPTO and IP India (Classes 9, 42, 44) returned no results — clear to register.
- **Kiro Startup Credits:** After registering the domain and setting up a matching email (`founder@criterialens.com`), create a new AWS account with that email and apply at [aws.amazon.com/startups/credits/kiro](https://aws.amazon.com/startups/credits/kiro).
- **Disclaimer:** Research-support tool using public ClinicalTrials.gov data only. Not intended for clinical diagnosis, patient eligibility decisions, or regulatory submissions.
