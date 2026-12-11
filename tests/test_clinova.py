"""Offline unit tests for CriteriaLens.com Protocol & Eligibility Intelligence."""

from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai_assistant import answer_deterministic
from app.comparator import (
    analyze_draft_against_benchmarks,
    build_markdown_report,
    extract_text_from_upload,
    split_eligibility_criteria,
    summarize_primary_endpoints,
    summarize_theme_frequency,
)
from app.ctgov_client import get_demo_studies, parse_study


class TestCriteriaLensMVP(unittest.TestCase):
    def setUp(self) -> None:
        self.demo_trials = get_demo_studies()

    def test_parse_study_v2_payload(self) -> None:
        raw = {
            "protocolSection": {
                "identificationModule": {
                    "nctId": "NCT09999999",
                    "briefTitle": "Sample Phase 2 Trial",
                },
                "statusModule": {"overallStatus": "RECRUITING"},
                "sponsorCollaboratorsModule": {"leadSponsor": {"name": "CriteriaLens Demo"}},
                "descriptionModule": {"briefSummary": "Testing parser."},
                "conditionsModule": {"conditions": ["Asthma"]},
                "designModule": {
                    "studyType": "INTERVENTIONAL",
                    "phases": ["PHASE2"],
                    "enrollmentInfo": {"count": 120},
                },
                "armsInterventionsModule": {
                    "interventions": [{"type": "DRUG", "name": "Inhaler X"}]
                },
                "outcomesModule": {
                    "primaryOutcomes": [
                        {"measure": "FEV1 change", "timeFrame": "Week 12"}
                    ]
                },
                "eligibilityModule": {
                    "sex": "ALL",
                    "minimumAge": "18 Years",
                    "maximumAge": "70 Years",
                    "healthyVolunteers": False,
                    "eligibilityCriteria": "Inclusion Criteria:\n- Age >= 18\nExclusion Criteria:\n- Pregnancy",
                },
            }
        }
        parsed = parse_study(raw)
        self.assertEqual(parsed.nct_id, "NCT09999999")
        self.assertEqual(parsed.enrollment, 120)
        self.assertEqual(parsed.phase_label, "PHASE2")
        self.assertEqual(parsed.primary_outcomes, ["FEV1 change (Week 12)"])
        self.assertEqual(parsed.interventions, ["Drug: Inhaler X"])

    def test_split_eligibility_criteria(self) -> None:
        text = (
            "Inclusion Criteria:\n"
            "- Adults aged 18 to 75 years\n"
            "- HbA1c >= 7.5%\n\n"
            "Exclusion Criteria:\n"
            "- Pregnancy or lactation\n"
            "- Severe renal impairment"
        )
        parsed = split_eligibility_criteria(text)
        self.assertEqual(len(parsed.inclusion), 2)
        self.assertEqual(len(parsed.exclusion), 2)
        self.assertIn("Pregnancy or lactation", parsed.exclusion)

    def test_theme_and_endpoint_summaries(self) -> None:
        themes = summarize_theme_frequency(self.demo_trials)
        theme_names = {row["Theme"] for row in themes}
        self.assertIn("Pregnancy / Lactation", theme_names)
        self.assertIn("Renal Function (eGFR / CrCl)", theme_names)

        endpoints = summarize_primary_endpoints(self.demo_trials)
        self.assertEqual(len(endpoints), 2)
        self.assertEqual(endpoints[0]["NCT ID"], "NCT00000001")

    def test_draft_gap_checker(self) -> None:
        draft = (
            "Inclusion Criteria:\n- Adults with HbA1c >= 7.5%\n"
            "Exclusion Criteria:\n- Pregnancy\n"
            "Primary Endpoint:\n- Change in HbA1c"
        )
        result = analyze_draft_against_benchmarks(draft, self.demo_trials)
        self.assertTrue(result["has_inclusion_section"])
        self.assertTrue(result["has_exclusion_section"])
        self.assertTrue(result["has_primary_endpoint_section"])
        covered = {item["Theme"] for item in result["covered_themes"]}
        missing = {item["Theme"] for item in result["missing_themes"]}
        self.assertIn("Pregnancy / Lactation", covered)
        self.assertIn("Renal Function (eGFR / CrCl)", missing)

    def test_deterministic_qa_cites_nct_ids(self) -> None:
        answer = answer_deterministic(
            "What are the primary endpoints and eGFR exclusions?",
            self.demo_trials,
        )
        self.assertIn("NCT00000001", answer)
        self.assertIn("HbA1c", answer)

    def test_report_and_text_extraction(self) -> None:
        report = build_markdown_report("Type 2 Diabetes", self.demo_trials)
        self.assertIn("CriteriaLens.com", report)
        self.assertIn("NCT00000001", report)

        txt = extract_text_from_upload("draft.txt", b"Inclusion Criteria:\n- Age >= 18")
        self.assertIn("Inclusion Criteria", txt)

        with self.assertRaises(ValueError):
            extract_text_from_upload("draft.docx", b"binary")


if __name__ == "__main__":
    unittest.main()
