"""CriteriaLens.com — Open-Source Clinical Trial Protocol & Eligibility Intelligence MVP."""

from __future__ import annotations

import os
from pathlib import Path
import sys

import pandas as pd
import streamlit as st

# Ensure the project root is importable when launched via `streamlit run app/app.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai_assistant import run_qa
from app.comparator import (
    analyze_draft_against_benchmarks,
    build_markdown_report,
    extract_text_from_upload,
    split_eligibility_criteria,
    summarize_primary_endpoints,
    summarize_theme_frequency,
)
from app.ctgov_client import get_demo_studies, search_studies

st.set_page_config(
    page_title="CriteriaLens.com — Protocol & Eligibility Intelligence",
    page_icon="🧬",
    layout="wide",
)

st.title("🧬 CriteriaLens.com — Clinical Trial Protocol Intelligence")
st.caption(
    "100% Open-Source MVP powered by public ClinicalTrials.gov v2 data. "
    "Research-support tool only — not medical or regulatory advice."
)

if "trials" not in st.session_state:
    st.session_state["trials"] = get_demo_studies()
    st.session_state["query_label"] = "Offline Demo Trials (Type 2 Diabetes)"

with st.sidebar:
    st.header("1. Search Live Trials")
    condition = st.text_input("Condition / Disease", value="Type 2 Diabetes")
    intervention = st.text_input("Intervention / Drug (optional)", value="")
    phase = st.selectbox("Phase", ["ALL", "PHASE1", "PHASE2", "PHASE3", "PHASE4"])
    status = st.selectbox(
        "Recruitment Status",
        ["ALL", "RECRUITING", "ACTIVE_NOT_RECRUITING", "COMPLETED"],
    )
    page_size = st.slider("Max Trials to Fetch", min_value=2, max_value=25, value=8)

    col_a, col_b = st.columns(2)
    with col_a:
        fetch_clicked = st.button("Fetch Live", type="primary", use_container_width=True)
    with col_b:
        demo_clicked = st.button("Demo Data", use_container_width=True)

    if fetch_clicked:
        with st.spinner("Querying ClinicalTrials.gov v2 API..."):
            try:
                results = search_studies(
                    condition=condition,
                    intervention=intervention,
                    phase=phase,
                    status=status,
                    page_size=page_size,
                )
                st.session_state["trials"] = results
                label_parts = [p for p in (condition, intervention) if p.strip()]
                st.session_state["query_label"] = " + ".join(label_parts) or "Live Search"
                st.success(f"Loaded {len(results)} live trials.")
            except Exception as exc:
                st.error(f"Could not fetch live trials: {exc}")

    if demo_clicked:
        st.session_state["trials"] = get_demo_studies()
        st.session_state["query_label"] = "Offline Demo Trials (Type 2 Diabetes)"
        st.info("Loaded built-in offline demo trials.")

    st.divider()
    st.header("2. AI Assistant Mode (Optional)")
    ai_choice = st.radio(
        "Choose Mode",
        [
            "Deterministic (Free, No LLM)",
            "Local Ollama (Free)",
            "Free Cloud API (Groq / Gemini / OpenAI-compatible)",
        ],
    )

    ai_mode = "deterministic"
    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2")
    api_base = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    api_model = os.getenv("LLM_MODEL", "llama-3.1-8b-instant")
    api_key = os.getenv("LLM_API_KEY", "")

    if ai_choice.startswith("Local Ollama"):
        ai_mode = "ollama"
        ollama_url = st.text_input("Ollama URL", value=ollama_url)
        ollama_model = st.text_input("Ollama Model", value=ollama_model)
    elif ai_choice.startswith("Free Cloud"):
        ai_mode = "cloud_api"
        api_base = st.text_input("Base URL", value=api_base)
        api_model = st.text_input("Model Name", value=api_model)
        api_key = st.text_input("API Key", value=api_key, type="password")

trials = st.session_state["trials"]
query_label = st.session_state["query_label"]

if not trials:
    st.warning("No trials matched your search. Broaden the condition or load Demo Data.")
    st.stop()

enrollments = [t.enrollment for t in trials if isinstance(t.enrollment, int)]
median_enrollment = int(pd.Series(enrollments).median()) if enrollments else 0

m1, m2, m3, m4 = st.columns(4)
m1.metric("Trials Loaded", len(trials))
m2.metric("Median Enrollment", median_enrollment if median_enrollment else "N/A")
m3.metric("Distinct Sponsors", len({t.sponsor for t in trials}))
m4.metric("Active Query", query_label[:24])

tab1, tab2, tab3 = st.tabs(
    [
        "📊 Trials Overview & Export",
        "🧪 Criteria & Endpoint Benchmarks",
        "📝 Draft Protocol Check & Q&A",
    ]
)

with tab1:
    overview_rows = [
        {
            "NCT ID": t.nct_id,
            "Title": t.title,
            "Phase": t.phase_label,
            "Status": t.status,
            "Enrollment": t.enrollment,
            "Sponsor": t.sponsor,
            "Age Range": f"{t.min_age} – {t.max_age}",
            "Link": t.url,
        }
        for t in trials
    ]
    overview_df = pd.DataFrame(overview_rows)
    st.dataframe(overview_df, use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        md_report = build_markdown_report(query_label, trials)
        st.download_button(
            "⬇️ Download Benchmark Report (.md)",
            data=md_report,
            file_name="criterialens_benchmark_report.md",
            mime="text/markdown",
        )
    with c2:
        st.download_button(
            "⬇️ Download Trials Table (.csv)",
            data=overview_df.to_csv(index=False),
            file_name="criterialens_trials.csv",
            mime="text/csv",
        )

with tab2:
    left, right = st.columns(2)
    with left:
        st.subheader("Common Eligibility Themes")
        theme_rows = summarize_theme_frequency(trials)
        if theme_rows:
            theme_df = pd.DataFrame(theme_rows)
            st.dataframe(theme_df, use_container_width=True, hide_index=True)
        else:
            st.info("No recurring eligibility themes matched in these trials.")

    with right:
        st.subheader("Primary Endpoints Across Trials")
        endpoint_rows = summarize_primary_endpoints(trials)
        st.dataframe(pd.DataFrame(endpoint_rows), use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Inspect Inclusion vs. Exclusion Criteria")
    selected_nct = st.selectbox(
        "Select a Trial",
        options=[f"{t.nct_id} — {t.title[:70]}" for t in trials],
    )
    chosen_trial = next(t for t in trials if selected_nct.startswith(t.nct_id))
    parsed = split_eligibility_criteria(chosen_trial.eligibility_criteria)

    inc_col, exc_col = st.columns(2)
    with inc_col:
        st.markdown(f"**Inclusion Criteria ({len(parsed.inclusion)})**")
        if parsed.inclusion:
            for item in parsed.inclusion:
                st.markdown(f"- {item}")
        else:
            st.caption("No structured inclusion lines parsed.")

    with exc_col:
        st.markdown(f"**Exclusion Criteria ({len(parsed.exclusion)})**")
        if parsed.exclusion:
            for item in parsed.exclusion:
                st.markdown(f"- {item}")
        else:
            st.caption("No structured exclusion lines parsed.")

with tab3:
    st.subheader("Compare a Draft Protocol Against Benchmark Trials")
    st.caption(
        "Use synthetic or public text only. Never upload real patient information (PHI)."
    )
    uploaded = st.file_uploader(
        "Upload draft protocol (.txt, .md, or .pdf)", type=["txt", "md", "pdf"]
    )
    default_draft = (
        "Inclusion Criteria:\n"
        "- Adults aged 18 to 75 years with Type 2 Diabetes\n"
        "- HbA1c between 7.5% and 10.0%\n\n"
        "Exclusion Criteria:\n"
        "- Severe renal impairment (eGFR < 30 mL/min)\n"
        "- Pregnancy or breastfeeding\n\n"
        "Primary Endpoint:\n"
        "- Change from baseline in HbA1c at Week 24"
    )
    draft_text = st.text_area("Or paste draft protocol / criteria text", value=default_draft, height=180)

    if uploaded is not None:
        try:
            draft_text = extract_text_from_upload(uploaded.name, uploaded.read())
            st.success(f"Extracted {len(draft_text)} characters from {uploaded.name}.")
        except Exception as exc:
            st.error(str(exc))

    if st.button("Run Benchmark Gap Check"):
        gap = analyze_draft_against_benchmarks(draft_text, trials)
        g1, g2, g3 = st.columns(3)
        g1.metric("Inclusion Section", "Found" if gap["has_inclusion_section"] else "Missing")
        g2.metric("Exclusion Section", "Found" if gap["has_exclusion_section"] else "Missing")
        g3.metric(
            "Primary Endpoint Section",
            "Found" if gap["has_primary_endpoint_section"] else "Missing",
        )

        c_cov, c_miss = st.columns(2)
        with c_cov:
            st.markdown("**Covered Benchmark Themes**")
            if gap["covered_themes"]:
                st.dataframe(pd.DataFrame(gap["covered_themes"]), use_container_width=True, hide_index=True)
            else:
                st.info("No benchmark themes detected in draft.")
        with c_miss:
            st.markdown("**Potentially Missing Benchmark Themes**")
            if gap["missing_themes"]:
                st.dataframe(pd.DataFrame(gap["missing_themes"]), use_container_width=True, hide_index=True)
            else:
                st.success("All common benchmark themes from these trials are addressed.")

    st.divider()
    st.subheader("Ask Questions Across Loaded Trials (With NCT Citations)")
    question = st.text_input(
        "Your question",
        value="What are the common exclusion criteria and primary endpoints across these trials?",
    )
    if st.button("Ask CriteriaLens Assistant"):
        with st.spinner("Retrieving cited evidence..."):
            try:
                answer = run_qa(
                    question=question,
                    trials=trials,
                    mode=ai_mode,
                    ollama_url=ollama_url,
                    ollama_model=ollama_model,
                    api_key=api_key,
                    api_base_url=api_base,
                    api_model=api_model,
                )
                st.markdown(answer)
            except Exception as exc:
                st.warning(f"LLM call failed ({exc}). Falling back to Deterministic Mode:")
                st.markdown(run_qa(question=question, trials=trials, mode="deterministic"))

