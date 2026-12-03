from __future__ import annotations

import json
import re
import sys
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

# Pattern -> (rule_description, skill_tag, journey_hint)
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
        "All Airflow/Spark workloads require FinOps cost_center tagging",
        "week1_unsaid_ops",
    ),
    (
        re.compile(r"\bairflow\b", re.I),
        "Airflow DAG authoring and SLA maintenance",
        "airflow",
    ),
    (
        re.compile(r"\bdpdp\b|pii\s+masking", re.I),
        "DPDP PII masking prior to silver layer persistence",
        "data_governance_dpdp",
    ),
    (
        re.compile(r"\bfastapi\b", re.I),
        "FastAPI async inference & ingestion service",
        "FastAPI",
    ),
    (
        re.compile(r"vector\s*db", re.I),
        "Vector DB indexing with deterministic metadata filters",
        "Vector DB",
    ),
    (
        re.compile(r"rag\s+evaluation", re.I),
        "Automated RAG Evaluation benchmarks in CI",
        "RAG Evaluation",
    ),
    (
        re.compile(r"\brbac\b", re.I),
        "Role-based access control (RBAC) tenant isolation",
        "rbac_security",
    ),
    (
        re.compile(r"\badr\b|architecture\s+decision\s+record", re.I),
        "Formal Architecture Decision Record (ADR) authoring",
        "ADR",
    ),
    (
        re.compile(r"finops\s+dr", re.I),
        "Multi-region FinOps DR tabletop & RPO/RTO bounds",
        "FinOps DR",
    ),
    (
        re.compile(r"llm\s+governance", re.I),
        "Enterprise LLM Governance review & risk mitigation",
        "LLM Governance",
    ),
]


def redact_pii(text: str) -> str:
    """Redact raw email addresses and phone numbers before downstream indexing."""
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return redacted


def load_job_descriptions(jd_path: Path | None = None) -> list[dict[str, Any]]:
    """Load target Job Description records from the catalogue."""
    path = jd_path or DEFAULT_JD_PATH
    payload = json.loads(path.read_text(encoding="utf-8"))
    return list(payload.get("job_descriptions", []))


def _extract_metadata(raw_text: str, filename: str) -> dict[str, str]:
    """Extract employee_id, title, source_system, captured_at, and journey_track."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    title = lines[0].lstrip("#").strip() if lines else filename

    emp_match = re.search(r"\b(EMP-\d+)\b", raw_text, re.I)
    employee_id = emp_match.group(1).upper() if emp_match else "UNKNOWN"

    src_match = re.search(r"^Source System:\s*(.+)$", raw_text, re.I | re.M)
    source_system = src_match.group(1).strip() if src_match else "adhoc_filesystem"

    cap_match = re.search(r"^Captured At:\s*(.+)$", raw_text, re.I | re.M)
    captured_at = cap_match.group(1).strip() if cap_match else "1970-01-01T00:00:00Z"

    lower_name = filename.lower()
    lower_text = raw_text.lower()
    if "poc" in lower_name or "work-stack shift" in lower_text:
        track = JourneyTrack.POC_SHIFT
    elif "promotion" in lower_name or "360" in lower_text:
        track = JourneyTrack.PROMOTION
    else:
        track = JourneyTrack.ONBOARDING

    return {
        "title": title,
        "employee_id": employee_id,
        "source_system": source_system,
        "captured_at": captured_at,
        "journey_track": track.value,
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
    journey_track: JourneyTrack,
    jds: list[dict[str, Any]],
) -> tuple[str | None, float, list[str]]:
    """Score unstructured doc against JD catalogue using TF-IDF + skill/track alignment."""
    if not jds:
        return None, 0.0, []

    jd_corpus = [
        " ".join(
            [
                jd.get("jd_id", ""),
                jd.get("title", ""),
                " ".join(jd.get("required_skills", [])),
                " ".join(jd.get("responsibilities", [])),
                jd.get("description", ""),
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

    best_idx = 0
    best_combined = -1.0
    lower_skills = {s.lower() for s in extracted_skills}

    for idx, jd in enumerate(jds):
        jd_skills = {s.lower() for s in jd.get("required_skills", [])}
        overlap = len(lower_skills & jd_skills) / max(len(jd_skills), 1)
        track_bonus = 0.25 if jd.get("journey_track") == journey_track.value else 0.0
        combined = float(sims[idx]) + 0.5 * overlap + track_bonus
        if combined > best_combined:
            best_combined = combined
            best_idx = idx

    best_jd = jds[best_idx]
    reconciled_jd_id = best_jd.get("jd_id")
    score = round(min(float(sims[best_idx]) + 0.35, 1.0), 4)

    jd_resp_text = (
        f"{best_jd.get('description', '')} {' '.join(best_jd.get('responsibilities', []))}"
    ).lower()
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
    track = JourneyTrack(meta["journey_track"])

    jd_list = jds if jds is not None else load_job_descriptions()
    reconciled_jd_id, score, unsaid_deltas = _reconcile_against_jds(
        redacted_text=redacted_text,
        extracted_skills=skills,
        journey_track=track,
        jds=jd_list,
    )

    doc_id = f"DOC-{file_path.stem.upper()}"
    return UnstructuredDoc(
        doc_id=doc_id,
        employee_id=meta["employee_id"],
        journey_track=track,
        title=meta["title"],
        source_file=file_path.name,
        source_system=meta["source_system"],
        captured_at=meta["captured_at"],
        raw_content_pii_redacted=redacted_text,
        extracted_rules=rules,
        extracted_skills=skills,
        reconciled_jd_id=reconciled_jd_id,
        reconciliation_score=score,
        unsaid_deltas=unsaid_deltas,
    )


def reconcile_all_adhoc_docs(
    adhoc_dir: Path | None = None,
    jd_path: Path | None = None,
) -> list[UnstructuredDoc]:
    """Parse and reconcile all documents in data/adhoc_docs/ deterministically."""
    target_dir = adhoc_dir or DEFAULT_ADHOC_DIR
    jds = load_job_descriptions(jd_path)
    files = sorted(
        p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"}
    )
    return [parse_adhoc_doc(path, jds=jds) for path in files]


if __name__ == "__main__":
    docs = reconcile_all_adhoc_docs()
    print(json.dumps([d.model_dump() for d in docs], indent=2))
