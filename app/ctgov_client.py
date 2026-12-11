"""Lightweight client for the public ClinicalTrials.gov REST API v2."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import requests

CTGOV_BASE_URL = "https://clinicaltrials.gov/api/v2/studies"


@dataclass
class TrialSummary:
    """Normalized clinical trial record extracted from ClinicalTrials.gov v2 JSON."""

    nct_id: str
    title: str
    status: str
    phases: list[str] = field(default_factory=list)
    study_type: str = ""
    enrollment: int | None = None
    sponsor: str = ""
    conditions: list[str] = field(default_factory=list)
    interventions: list[str] = field(default_factory=list)
    primary_outcomes: list[str] = field(default_factory=list)
    secondary_outcomes: list[str] = field(default_factory=list)
    sex: str = ""
    min_age: str = ""
    max_age: str = ""
    healthy_volunteers: bool | None = None
    eligibility_criteria: str = ""
    brief_summary: str = ""

    @property
    def url(self) -> str:
        return f"https://clinicaltrials.gov/study/{self.nct_id}"

    @property
    def phase_label(self) -> str:
        return ", ".join(self.phases) if self.phases else "N/A"


def parse_study(raw_study: dict[str, Any]) -> TrialSummary:
    """Convert a raw ClinicalTrials.gov API v2 study object into a TrialSummary."""
    ps = raw_study.get("protocolSection", {})
    ident = ps.get("identificationModule", {})
    status_mod = ps.get("statusModule", {})
    sponsor_mod = ps.get("sponsorCollaboratorsModule", {})
    desc_mod = ps.get("descriptionModule", {})
    cond_mod = ps.get("conditionsModule", {})
    design_mod = ps.get("designModule", {})
    arms_mod = ps.get("armsInterventionsModule", {})
    outcomes_mod = ps.get("outcomesModule", {})
    elig_mod = ps.get("eligibilityModule", {})

    enrollment_info = design_mod.get("enrollmentInfo", {})
    lead_sponsor = sponsor_mod.get("leadSponsor", {})

    interventions = [
        f"{item.get('type', '').title()}: {item.get('name', '')}".strip(": ")
        for item in arms_mod.get("interventions", [])
        if item.get("name")
    ]
    primary_outcomes = [
        f"{o.get('measure', '')} ({o.get('timeFrame', 'N/A')})".strip()
        for o in outcomes_mod.get("primaryOutcomes", [])
        if o.get("measure")
    ]
    secondary_outcomes = [
        f"{o.get('measure', '')} ({o.get('timeFrame', 'N/A')})".strip()
        for o in outcomes_mod.get("secondaryOutcomes", [])
        if o.get("measure")
    ]

    return TrialSummary(
        nct_id=ident.get("nctId", "UNKNOWN"),
        title=ident.get("briefTitle") or ident.get("officialTitle") or "Untitled Study",
        status=status_mod.get("overallStatus", "UNKNOWN"),
        phases=design_mod.get("phases", []),
        study_type=design_mod.get("studyType", ""),
        enrollment=enrollment_info.get("count"),
        sponsor=lead_sponsor.get("name", "Unknown"),
        conditions=cond_mod.get("conditions", []),
        interventions=interventions,
        primary_outcomes=primary_outcomes,
        secondary_outcomes=secondary_outcomes,
        sex=elig_mod.get("sex", "ALL"),
        min_age=elig_mod.get("minimumAge", "N/A"),
        max_age=elig_mod.get("maximumAge", "N/A"),
        healthy_volunteers=elig_mod.get("healthyVolunteers"),
        eligibility_criteria=elig_mod.get("eligibilityCriteria", ""),
        brief_summary=desc_mod.get("briefSummary", ""),
    )


def search_studies(
    condition: str = "",
    intervention: str = "",
    phase: str = "",
    status: str = "",
    page_size: int = 10,
    timeout: int = 15,
) -> list[TrialSummary]:
    """Query the public ClinicalTrials.gov v2 API and return normalized TrialSummary objects."""
    params: dict[str, Any] = {
        "pageSize": max(1, min(page_size, 50)),
        "format": "json",
    }
    if condition.strip():
        params["query.cond"] = condition.strip()
    if intervention.strip():
        params["query.intr"] = intervention.strip()
    if status.strip() and status != "ALL":
        params["filter.overallStatus"] = status.strip()

    # ClinicalTrials.gov v2 supports phase filtering via filter.advanced
    if phase.strip() and phase != "ALL":
        params["filter.advanced"] = f"AREA[Phase]{phase.strip()}"

    response = requests.get(CTGOV_BASE_URL, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    return [parse_study(item) for item in payload.get("studies", [])]


def fetch_study_by_nct(nct_id: str, timeout: int = 15) -> TrialSummary:
    """Fetch a single study by its NCT identifier (e.g. NCT04852770)."""
    clean_id = nct_id.strip().upper()
    response = requests.get(f"{CTGOV_BASE_URL}/{clean_id}", timeout=timeout)
    response.raise_for_status()
    return parse_study(response.json())


def get_demo_studies() -> list[TrialSummary]:
    """Return synthetic/sample normalized trials for offline testing without internet."""
    return [
        TrialSummary(
            nct_id="NCT00000001",
            title="Phase 2 Study of Oral Agent A vs Placebo in Type 2 Diabetes",
            status="RECRUITING",
            phases=["PHASE2"],
            study_type="INTERVENTIONAL",
            enrollment=240,
            sponsor="Demo Clinical Research Group",
            conditions=["Type 2 Diabetes Mellitus"],
            interventions=["Drug: Oral Agent A", "Drug: Matched Placebo"],
            primary_outcomes=["Change from baseline in HbA1c (Week 24)"],
            secondary_outcomes=[
                "Change in fasting plasma glucose (Week 24)",
                "Proportion of participants achieving HbA1c < 7.0% (Week 24)",
            ],
            sex="ALL",
            min_age="18 Years",
            max_age="75 Years",
            healthy_volunteers=False,
            eligibility_criteria=(
                "Inclusion Criteria:\n"
                "- Adults aged 18 to 75 years with diagnosed Type 2 Diabetes Mellitus\n"
                "- HbA1c between 7.5% and 10.5% at screening\n"
                "- Stable metformin dose for at least 12 weeks prior to randomization\n"
                "- eGFR >= 45 mL/min/1.73 m2\n\n"
                "Exclusion Criteria:\n"
                "- Type 1 diabetes mellitus or history of diabetic ketoacidosis\n"
                "- Severe hepatic impairment (ALT or AST > 3x ULN)\n"
                "- Pregnancy or breastfeeding\n"
                "- Recent myocardial infarction or stroke within 6 months"
            ),
            brief_summary="Randomized double-blind Phase 2 dose-ranging study evaluating glycemic efficacy.",
        ),
        TrialSummary(
            nct_id="NCT00000002",
            title="Phase 3 Multicenter Efficacy and Safety Trial in Type 2 Diabetes",
            status="ACTIVE_NOT_RECRUITING",
            phases=["PHASE3"],
            study_type="INTERVENTIONAL",
            enrollment=620,
            sponsor="Demo BioTherapeutics",
            conditions=["Type 2 Diabetes Mellitus"],
            interventions=["Drug: Agent B 10mg", "Drug: Standard of Care"],
            primary_outcomes=["Mean change in HbA1c from baseline (Week 52)"],
            secondary_outcomes=[
                "Body weight change from baseline (Week 52)",
                "Incidence of hypoglycemia events (Up to Week 52)",
            ],
            sex="ALL",
            min_age="18 Years",
            max_age="80 Years",
            healthy_volunteers=False,
            eligibility_criteria=(
                "Inclusion Criteria:\n"
                "- Diagnosis of Type 2 Diabetes Mellitus for at least 6 months\n"
                "- HbA1c 7.0% to 10.0% at screening\n"
                "- BMI between 23 and 45 kg/m2\n\n"
                "Exclusion Criteria:\n"
                "- History of Type 1 diabetes or ketoacidosis\n"
                "- eGFR < 30 mL/min/1.73 m2 or renal dialysis\n"
                "- Pregnancy or lactation\n"
                "- Uncontrolled hypertension or NYHA Class III/IV heart failure"
            ),
            brief_summary="Confirmatory 52-week Phase 3 trial assessing glycemic control and safety.",
        ),
    ]
