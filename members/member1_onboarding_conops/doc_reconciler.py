from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import JourneyTrack, UnstructuredDoc

DEFAULT_ADHOC_DIR = REPO_ROOT / "data" / "adhoc_docs"
DEFAULT_JD_PATH = REPO_ROOT / "data" / "catalogues" / "job_descriptions.json"

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-\s]?)?\b\d{5}[-\s]?\d{5}\b|\b\d{3}[-\s]?\d{3}[-\s]?\d{4}\b")

# Pattern -> (rule_description, canonical_skill_tag)
SKILL_EXTRACTION_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(r"finops_dp_", re.I),
        "Airflow DAG IDs must use the finops_dp_ prefix",
        "week1_unsaid_ops",
    ),
    (
        re.compile(r"monday\s+cab\s+release\s+sign-off", re.I),
        "Production changes require Monday CAB release sign-off",
        "week1_unsaid_ops",
    ),
    (
        re.compile(r"cost_center", re.I),
        "All Airflow/Snowflake workloads require FinOps cost_center tagging",
        "week1_unsaid_ops",
    ),
    (
        re.compile(r"\bairflow\b", re.I),
        "Airflow DAG authoring and SLA maintenance",
        "apache_airflow",
    ),
    (
        re.compile(r"\bdpdp\b|pii\s+masking|pii\s+must\s+be\s+masked", re.I),
        "DPDP PII masking prior to silver/vector persistence",
        "dpdp_data_governance",
    ),
    (
        re.compile(r"\bpython\b", re.I),
        "Python 3.11 microservice development",
        "python",
    ),
    (
        re.compile(r"\bfastapi\b", re.I),
        "FastAPI async inference & ingestion service",
        "fastapi",
    ),
    (
        re.compile(r"vector\s*(?:db|database)", re.I),
        "Vector DB indexing with RBAC metadata filters",
        "vector_databases",
    ),
    (
        re.compile(r"rag\s+evaluation", re.I),
        "Automated RAG Evaluation benchmarks (groundedness, faithfulness, Recall@5)",
        "rag_evaluation",
    ),
    (
        re.compile(r"llm\s*/\s*rag\s+governance|llm\s+governance", re.I),
        "Enterprise LLM & RAG governance guardrails",
        "llm_rag_governance",
    ),
    (
        re.compile(r"\badr\b|architecture\s+decision\s+record|trade-?offs", re.I),
        "Formal Architecture Decision Record (ADR) & trade-off analysis",
        "system_architecture_tradeoffs",
    ),
    (
        re.compile(r"finops|multi-region\s+dr", re.I),
        "Multi-region DR FinOps modeling & RPO/RTO bounds",
        "multi_region_dr_finops",
    ),
    (
        re.compile(r"\barb\b|architecture\s+review\s+board|stakeholder", re.I),
        "Executive ARB & stakeholder architecture communication",
        "executive_stakeholder_comms",
    ),
]


def redact_pii(text: str) -> str:
    """Redact raw email addresses and phone numbers before downstream indexing."""
    redacted = EMAIL_RE.sub("[MASKED_EMAIL]", text)
    redacted = PHONE_RE.sub("[MASKED_PHONE]", redacted)
    return redacted


def load_job_descriptions(jd_path: Path | None = None) -> list[dict[str, Any]]:
    """Load active target Job Description records from the catalogue."""
    path = jd_path or DEFAULT_JD_PATH
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [jd for jd in payload.get("job_descriptions", []) if jd.get("status") == "ACTIVE"]


def _extract_metadata(raw_text: str, filename: str) -> dict[str, Any]:
    """Extract employee_id, title, doc_type, source_system, captured_at, and track."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    title = lines[0].lstrip("#").strip() if lines else filename

    emp_match = re.search(r"\b(EMP-\d+)\b", raw_text, re.I)
    employee_id = emp_match.group(1).upper() if emp_match else None

    src_match = re.search(r"^Source(?:\s+System)?:\s*(.+)$", raw_text, re.I | re.M)
    source_system = src_match.group(1).strip() if src_match else "adhoc_filesystem"

    cap_match = re.search(r"^Captured(?:\s+At)?:\s*(.+)$", raw_text, re.I | re.M)
    if cap_match:
        captured_at = datetime.fromisoformat(cap_match.group(1).strip())
    else:
        captured_at = datetime(2026, 11, 24, 9, 0, tzinfo=timezone.utc)

    lower_name = filename.lower()
    lower_text = raw_text.lower()
    if "poc" in lower_name or "work-stack" in lower_text:
        track = JourneyTrack.WORKSTACK_POC
        doc_type = "poc_brief"
    elif "promotion" in lower_name or "360" in lower_text:
        track = JourneyTrack.PROMOTION
        doc_type = "meeting_note"
    else:
        track = JourneyTrack.ONBOARDING
        doc_type = "week1_kt_transcript"

    return {
        "title": title,
        "employee_id": employee_id,
        "doc_type": doc_type,
        "source_system": source_system,
        "captured_at": captured_at,
        "track": track,
    }


def _extract_rules_and_skills(text: str) -> tuple[list[str], list[str]]:
    """Extract operational rules and canonical skill tags from redacted text."""
    rules: list[str] = []
    skills: list[str] = []
    for pattern, rule_desc, skill_tag in SKILL_EXTRACTION_RULES:
        if pattern.search(text):
            if rule_desc not in rules:
                rules.append(rule_desc)
            if skill_tag not in skills:
                skills.append(skill_tag)
    return rules, skills


def _reconcile_against_jds(
    redacted_text: str,
    extracted_skills: list[str],
    track: JourneyTrack,
    jds: list[dict[str, Any]],
) -> tuple[str | None, float, list[str]]:
    """Score unstructured doc against active JDs using TF-IDF + skill/track alignment."""
    if not jds:
        return None, 0.0, []

    jd_corpus = [
        " ".join(
            [
                jd.get("jd_id", ""),
                jd.get("title", ""),
                " ".join(jd.get("required_skills", {}).keys()),
                " ".join(jd.get("core_responsibilities", [])),
            ]
        )
        for jd in jds
    ]
    doc_repr = f"{redacted_text} {' '.join(extracted_skills)}"

    vectorizer = TfidfVectorizer(
        lowercase=True,
        ngram_range=(1, 2),
        token_pattern=r"(?u)\b[a-zA-Z0-9_]+\b",
    )
    matrix = vectorizer.fit_transform([doc_repr, *jd_corpus])
    sims = cosine_similarity(matrix[0:1], matrix[1:]).flatten()

    track_jd_hints = {
        JourneyTrack.ONBOARDING: "JD-DE-L2",
        JourneyTrack.PROMOTION: "JD-ARCH-L3",
        JourneyTrack.WORKSTACK_POC: "JD-POC-GENAI",
    }

    best_idx = 0
    best_combined = -1.0
    lower_skills = {s.lower() for s in extracted_skills}

    for idx, jd in enumerate(jds):
        jd_skills = {s.lower() for s in jd.get("required_skills", {}).keys()}
        overlap = len(lower_skills & jd_skills) / max(len(jd_skills), 1)
        track_bonus = 0.25 if jd.get("jd_id") == track_jd_hints.get(track) else 0.0
        combined = float(sims[idx]) + 0.5 * overlap + track_bonus
        if combined > best_combined:
            best_combined = combined
            best_idx = idx

    best_jd = jds[best_idx]
    reconciled_jd_id = best_jd.get("jd_id")
    score = round(min(float(sims[best_idx]) + 0.35, 1.0), 4)

    jd_resp_text = " ".join(best_jd.get("core_responsibilities", [])).lower()
    unsaid_deltas = [
        skill
        for skill in extracted_skills
        if skill == "week1_unsaid_ops" or skill.lower() not in jd_resp_text
    ]
    return reconciled_jd_id, score, unsaid_deltas


def parse_adhoc_doc(
    file_path: Path,
    jds: list[dict[str, Any]] | None = None,
) -> UnstructuredDoc:
    """Parse a single unstructured document into a provenance-tracked UnstructuredDoc."""
    raw_text = file_path.read_text(encoding="utf-8")
    meta = _extract_metadata(raw_text, file_path.name)
    redacted_text = redact_pii(raw_text)
    rules, skills = _extract_rules_and_skills(redacted_text)
    track: JourneyTrack = meta["track"]

    jd_list = jds if jds is not None else load_job_descriptions()
    reconciled_jd_id, _score, _unsaid_deltas = _reconcile_against_jds(
        redacted_text=redacted_text,
        extracted_skills=skills,
        track=track,
        jds=jd_list,
    )

    doc_id = f"DOC-{file_path.stem.upper()}"
    return UnstructuredDoc(
        doc_id=doc_id,
        employee_id=meta["employee_id"],
        track=track,
        doc_type=meta["doc_type"],
        source_system=meta["source_system"],
        captured_at=meta["captured_at"],
        title=meta["title"],
        content=redacted_text,
        extracted_skills=skills,
        reconciled_jd_id=reconciled_jd_id,
    )


def parse_and_reconcile_adhoc_docs(
    adhoc_dir: Path | None = None,
    jd_catalogue_path: Path | None = None,
) -> list[UnstructuredDoc]:
    """Parse and reconcile all documents in data/adhoc_docs/ deterministically."""
    target_dir = adhoc_dir or DEFAULT_ADHOC_DIR
    jds = load_job_descriptions(jd_catalogue_path)
    files = sorted(
        p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"}
    )
    return [parse_adhoc_doc(path, jds=jds) for path in files]


reconcile_all_adhoc_docs = parse_and_reconcile_adhoc_docs


if __name__ == "__main__":
    docs = parse_and_reconcile_adhoc_docs()
    print(json.dumps([d.model_dump(mode="json") for d in docs], indent=2))
