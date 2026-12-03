from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import GovernanceRole, JourneyTrack, UnstructuredDoc
from members.member1_onboarding_conops.case1_e2e_demo import run_case1_e2e
from members.member1_onboarding_conops.doc_reconciler import reconcile_all_adhoc_docs
from members.member1_onboarding_conops.vector_store import (
    build_vector_index,
    retrieve_similar_docs,
)

MEMBER_DIR = Path(__file__).resolve().parent


def test_conops_and_metrics_specs_exist_and_meet_thresholds():
    conops_text = (MEMBER_DIR / "conops_spec.md").read_text(encoding="utf-8")
    for required_term in [
        "Onboarding",
        "Promotion",
        "PoC",
        "employee",
        "reporting_manager",
        "ld_partner",
        "sme_assessor",
        "Batch",
        "On-Demand",
        "Event-Driven",
        "auto-approve",
        "probation",
        "PII",
    ]:
        assert required_term.lower() in conops_text.lower()

    metrics = json.loads((MEMBER_DIR / "metrics_spec.json").read_text(encoding="utf-8"))
    all_metrics = (
        metrics["business_metrics"]
        + metrics["ml_ai_metrics"]
        + metrics["non_functional_requirements"]
    )
    by_name = {m["name"]: m for m in all_metrics}
    assert by_name["plan_relevance"]["target"] >= 0.85
    assert by_name["rubric_clarity"]["target"] >= 4.2
    assert by_name["schedule_update_latency_ms"]["target"] <= 500
    assert by_name["skill_lift"]["target"] >= 1.0
    assert by_name["shift_leave_fairness_parity_diff"]["target"] <= 0.05
    assert by_name["auditability"]["target"] == 1.0


def test_all_three_adhoc_docs_parse_into_unstructured_doc_with_provenance():
    docs = reconcile_all_adhoc_docs()
    assert len(docs) == 3
    by_file = {d.source_file: d for d in docs}

    expected_files = {
        "week1_kt_transcript_emp1001.md",
        "poc_architecture_brief_emp3088.md",
        "promotion_360_meeting_note_emp2042.txt",
    }
    assert set(by_file.keys()) == expected_files

    for doc in docs:
        assert isinstance(doc, UnstructuredDoc)
        assert doc.source_system and doc.source_system != ""
        assert doc.captured_at and doc.captured_at != ""
        assert "@" not in doc.raw_content_pii_redacted
        assert "+91-9876543210" not in doc.raw_content_pii_redacted


def test_emp1001_week1_unsaid_ops_and_jd_reconciliation():
    docs = {d.employee_id: d for d in reconcile_all_adhoc_docs()}

    emp1001 = docs["EMP-1001"]
    assert emp1001.journey_track == JourneyTrack.ONBOARDING
    assert "week1_unsaid_ops" in emp1001.extracted_skills
    assert emp1001.reconciled_jd_id == "JD-DE-L2"

    emp3088 = docs["EMP-3088"]
    assert emp3088.journey_track == JourneyTrack.POC_SHIFT
    assert {"FastAPI", "Vector DB", "RAG Evaluation"}.issubset(set(emp3088.extracted_skills))
    assert emp3088.reconciled_jd_id == "JD-AI-POC-L3"

    emp2042 = docs["EMP-2042"]
    assert emp2042.journey_track == JourneyTrack.PROMOTION
    assert {"ADR", "FinOps DR", "LLM Governance"}.issubset(set(emp2042.extracted_skills))
    assert emp2042.reconciled_jd_id == "JD-STAFF-ARCH-L4"


def test_vector_store_retrieves_relevant_modules_and_jds(tmp_path: Path):
    summary = build_vector_index(index_dir=tmp_path)
    assert summary["total_documents"] >= 14  # 3 JDs + 8 modules + 3 adhoc docs
    assert (tmp_path / "tfidf_index.joblib").exists()
    assert (tmp_path / "corpus_metadata.json").exists()

    hits_airflow = retrieve_similar_docs(
        "Airflow FinOps CAB cost_center", top_k=3, index_dir=tmp_path
    )
    assert len(hits_airflow) == 3
    ids_airflow = {h["source_id"] for h in hits_airflow}
    assert any(
        sid in ids_airflow
        for sid in {"MOD-ONB-01", "MOD-ONB-02", "JD-DE-L2", "DOC-WEEK1_KT_TRANSCRIPT_EMP1001"}
    )
    for hit in hits_airflow:
        assert hit["score"] > 0.0
        assert "source_file" in hit["provenance"]
        assert "source_system" in hit["provenance"]

    hits_rag = retrieve_similar_docs("RAG vector RBAC", top_k=3, index_dir=tmp_path)
    assert len(hits_rag) == 3
    ids_rag = {h["source_id"] for h in hits_rag}
    assert any(
        sid in ids_rag
        for sid in {"MOD-POC-01", "MOD-POC-02", "JD-AI-POC-L3", "DOC-POC_ARCHITECTURE_BRIEF_EMP3088"}
    )


def test_case1_e2e_demo_pathway_and_evt_crunch_1001():
    report = run_case1_e2e()
    assert report["employee"]["employee_id"] == "EMP-1001"
    assert report["reconciliation"]["reconciled_jd_id"] == "JD-DE-L2"
    assert "week1_unsaid_ops" in report["reconciliation"]["extracted_skills"]
    assert report["module_pathway"] == [
        "MOD-GOV-DPDP",
        "MOD-ONB-01",
        "MOD-ONB-02",
        "MOD-ONB-03",
    ]
    assert len(report["evaluation_criteria"]) == 4
    assert all(c["task"] and c["pass_threshold"] and c["reviewer"] for c in report["evaluation_criteria"])
    crunch = report["crunch_reschedule"]
    assert crunch["event_id"] == "EVT-CRUNCH-1001"
    assert crunch["capacity_change"] == "6.0 -> 1.5 hrs/wk"
    assert crunch["schedule_update_latency_ms"] < 500
    assert crunch["hitl_approver"] == GovernanceRole.REPORTING_MANAGER.value
    assert any(w["mode"] == "event_driven_crunch" and w["weekly_budget_hours"] == 1.5 for w in crunch["weekly_plan"])
