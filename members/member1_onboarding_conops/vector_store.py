from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import UnstructuredDoc
from members.member1_onboarding_conops.doc_reconciler import (
    DEFAULT_ADHOC_DIR,
    DEFAULT_JD_PATH,
    load_job_descriptions,
    parse_and_reconcile_adhoc_docs,
)

DEFAULT_MODULES_PATH = REPO_ROOT / "data" / "catalogues" / "learning_modules.json"
DEFAULT_VECTOR_DIR = REPO_ROOT / "storage" / "vector"
INDEX_FILENAME = "tfidf_index.joblib"
CORPUS_META_FILENAME = "corpus_metadata.json"


def _load_learning_modules(modules_path: Path | None = None) -> list[dict[str, Any]]:
    path = modules_path or DEFAULT_MODULES_PATH
    payload = json.loads(path.read_text(encoding="utf-8"))
    return list(payload.get("learning_modules", []))


def _build_corpus_records(
    jd_catalogue_path: Path | None = None,
    modules_catalogue_path: Path | None = None,
    adhoc_docs: list[UnstructuredDoc] | None = None,
) -> list[dict[str, Any]]:
    """Collect deterministic corpus chunks from active JDs, modules, and PII-safe UnstructuredDocs."""
    records: list[dict[str, Any]] = []

    jds = sorted(load_job_descriptions(jd_catalogue_path), key=lambda x: x["jd_id"])
    for jd in jds:
        req_skills = list(jd.get("required_skills", {}).keys())
        resps = jd.get("core_responsibilities", [])
        chunk = (
            f"JD {jd['jd_id']} ({jd.get('version', '')}) - {jd['title']} ({jd.get('department', '')}). "
            f"Required skills: {', '.join(req_skills)}. "
            f"Responsibilities: {' '.join(resps)}."
        )
        records.append(
            {
                "doc_id": jd["jd_id"],
                "doc_type": "job_description",
                "title": jd["title"],
                "chunk_text": chunk,
                "source_system": "hr_jd_catalogue",
                "captured_at": jd.get("version", "v2026.1"),
                "reconciled_jd_id": jd["jd_id"],
                "metadata": {"required_skills": jd.get("required_skills", {})},
            }
        )

    modules = sorted(_load_learning_modules(modules_catalogue_path), key=lambda x: x["module_id"])
    for mod in modules:
        skills_cov = mod.get("skills_covered", [])
        prereqs = mod.get("prerequisites", [])
        deliverable = mod.get("rubric", {}).get("hands_on_deliverable", "")
        chunk = (
            f"Learning Module {mod['module_id']} - {mod['title']}. "
            f"Skills: {', '.join(skills_cov)}. "
            f"Prerequisites: {', '.join(prereqs)}. "
            f"Deliverable: {deliverable}"
        )
        records.append(
            {
                "doc_id": mod["module_id"],
                "doc_type": "learning_module",
                "title": mod["title"],
                "chunk_text": chunk,
                "source_system": "lms_catalogue",
                "captured_at": "v2026.1",
                "reconciled_jd_id": None,
                "metadata": {
                    "duration_hours": mod.get("duration_hours"),
                    "skills_covered": skills_cov,
                    "prerequisites": prereqs,
                    "track_tags": mod.get("track_tags", []),
                },
            }
        )

    docs = sorted(
        adhoc_docs
        if adhoc_docs is not None
        else parse_and_reconcile_adhoc_docs(adhoc_dir=DEFAULT_ADHOC_DIR, jd_catalogue_path=jd_catalogue_path),
        key=lambda d: d.doc_id,
    )
    for doc in docs:
        chunk = (
            f"{doc.title} (Employee: {doc.employee_id}, Reconciled JD: {doc.reconciled_jd_id}). "
            f"Extracted Skills: {', '.join(doc.extracted_skills)}. "
            f"Content: {doc.content}"
        )
        records.append(
            {
                "doc_id": doc.doc_id,
                "doc_type": doc.doc_type,
                "title": doc.title,
                "chunk_text": chunk,
                "source_system": doc.source_system,
                "captured_at": doc.captured_at.isoformat(),
                "reconciled_jd_id": doc.reconciled_jd_id,
                "metadata": {
                    "employee_id": doc.employee_id,
                    "track": doc.track.value if doc.track else None,
                    "extracted_skills": doc.extracted_skills,
                },
            }
        )

    return records


def build_vector_index(
    jd_catalogue_path: Path | None = None,
    modules_catalogue_path: Path | None = None,
    adhoc_docs: list[UnstructuredDoc] | None = None,
    output_dir: Path | None = None,
    index_dir: Path | None = None,
) -> Path:
    """Build deterministic TF-IDF index over JDs, learning modules, and PII-safe docs."""
    target_dir = output_dir or index_dir or DEFAULT_VECTOR_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    records = _build_corpus_records(
        jd_catalogue_path=jd_catalogue_path,
        modules_catalogue_path=modules_catalogue_path,
        adhoc_docs=adhoc_docs,
    )
    corpus_texts = [r["chunk_text"] for r in records]

    vectorizer = TfidfVectorizer(
        lowercase=True,
        ngram_range=(1, 2),
        norm="l2",
        sublinear_tf=True,
        token_pattern=r"(?u)\b[a-zA-Z0-9_]+\b",
    )
    tfidf_matrix = vectorizer.fit_transform(corpus_texts)

    artifact = {
        "vectorizer": vectorizer,
        "matrix": tfidf_matrix,
        "records": records,
    }
    joblib.dump(artifact, target_dir / INDEX_FILENAME)

    meta_summary = {
        "total_documents": len(records),
        "vocabulary_size": len(vectorizer.vocabulary_),
        "records": [
            {
                "doc_id": r["doc_id"],
                "doc_type": r["doc_type"],
                "source_system": r["source_system"],
                "captured_at": r["captured_at"],
                "reconciled_jd_id": r["reconciled_jd_id"],
            }
            for r in records
        ],
    }
    (target_dir / CORPUS_META_FILENAME).write_text(
        json.dumps(meta_summary, indent=2),
        encoding="utf-8",
    )
    return target_dir


def retrieve_similar_docs(
    query: str,
    top_k: int = 3,
    index_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Query the persisted TF-IDF index and return top_k chunks with provenance."""
    target_dir = index_dir or DEFAULT_VECTOR_DIR
    index_path = target_dir / INDEX_FILENAME
    if not index_path.exists():
        build_vector_index(output_dir=target_dir)

    artifact = joblib.load(index_path)
    vectorizer: TfidfVectorizer = artifact["vectorizer"]
    matrix = artifact["matrix"]
    records: list[dict[str, Any]] = artifact["records"]

    query_vec = vectorizer.transform([query])
    scores = cosine_similarity(query_vec, matrix).flatten()

    ranked_indices = sorted(
        range(len(records)),
        key=lambda idx: (-float(scores[idx]), records[idx]["doc_id"]),
    )[:top_k]

    results: list[dict[str, Any]] = []
    for idx in ranked_indices:
        rec = records[idx]
        results.append(
            {
                "doc_id": rec["doc_id"],
                "doc_type": rec["doc_type"],
                "title": rec["title"],
                "score": round(float(scores[idx]), 4),
                "source_system": rec["source_system"],
                "captured_at": rec["captured_at"],
                "reconciled_jd_id": rec["reconciled_jd_id"],
                "snippet": rec["chunk_text"][:280],
                "metadata": rec["metadata"],
            }
        )
    return results


if __name__ == "__main__":
    idx_dir = build_vector_index()
    print(f"Built vector index at: {idx_dir}")
    print(json.dumps(retrieve_similar_docs("Airflow FinOps CAB cost_center", top_k=3), indent=2))
