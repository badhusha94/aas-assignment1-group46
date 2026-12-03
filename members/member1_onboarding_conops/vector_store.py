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

from members.member1_onboarding_conops.doc_reconciler import (
    DEFAULT_ADHOC_DIR,
    DEFAULT_JD_PATH,
    load_job_descriptions,
    reconcile_all_adhoc_docs,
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
    jd_path: Path | None = None,
    modules_path: Path | None = None,
    adhoc_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Collect deterministic corpus chunks from JDs, modules, and PII-safe UnstructuredDocs."""
    records: list[dict[str, Any]] = []

    jds = sorted(load_job_descriptions(jd_path), key=lambda x: x["jd_id"])
    for jd in jds:
        chunk = (
            f"JD {jd['jd_id']} - {jd['title']} ({jd.get('department', '')}). "
            f"Required skills: {', '.join(jd.get('required_skills', []))}. "
            f"Responsibilities: {' '.join(jd.get('responsibilities', []))}. "
            f"{jd.get('description', '')}"
        )
        records.append(
            {
                "doc_type": "job_description",
                "source_id": jd["jd_id"],
                "title": jd["title"],
                "chunk_text": chunk,
                "source_file": (jd_path or DEFAULT_JD_PATH).name,
                "source_system": "hr_catalogue",
                "captured_at": "catalogue_v1",
                "metadata": {
                    "journey_track": jd.get("journey_track"),
                    "required_skills": jd.get("required_skills", []),
                },
            }
        )

    modules = sorted(_load_learning_modules(modules_path), key=lambda x: x["module_id"])
    for mod in modules:
        chunk = (
            f"Learning Module {mod['module_id']} - {mod['title']}. "
            f"Skills: {', '.join(mod.get('skills', []))}. "
            f"Prerequisites: {', '.join(mod.get('prereqs', []))}. "
            f"{mod.get('description', '')}"
        )
        records.append(
            {
                "doc_type": "learning_module",
                "source_id": mod["module_id"],
                "title": mod["title"],
                "chunk_text": chunk,
                "source_file": (modules_path or DEFAULT_MODULES_PATH).name,
                "source_system": "lms_catalogue",
                "captured_at": "catalogue_v1",
                "metadata": {
                    "hours": mod.get("hours"),
                    "skills": mod.get("skills", []),
                    "prereqs": mod.get("prereqs", []),
                    "journey_tracks": mod.get("journey_tracks", []),
                },
            }
        )

    docs = sorted(
        reconcile_all_adhoc_docs(adhoc_dir=adhoc_dir, jd_path=jd_path),
        key=lambda d: d.doc_id,
    )
    for doc in docs:
        chunk = (
            f"{doc.title} (Employee: {doc.employee_id}, Reconciled JD: {doc.reconciled_jd_id}). "
            f"Extracted Skills: {', '.join(doc.extracted_skills)}. "
            f"Extracted Rules: {'; '.join(doc.extracted_rules)}. "
            f"Content: {doc.raw_content_pii_redacted}"
        )
        records.append(
            {
                "doc_type": "unstructured_doc",
                "source_id": doc.doc_id,
                "title": doc.title,
                "chunk_text": chunk,
                "source_file": doc.source_file,
                "source_system": doc.source_system,
                "captured_at": doc.captured_at,
                "metadata": {
                    "employee_id": doc.employee_id,
                    "journey_track": doc.journey_track.value,
                    "reconciled_jd_id": doc.reconciled_jd_id,
                    "extracted_skills": doc.extracted_skills,
                },
            }
        )

    return records


def build_vector_index(
    jd_path: Path | None = None,
    modules_path: Path | None = None,
    adhoc_dir: Path | None = None,
    index_dir: Path | None = None,
) -> dict[str, Any]:
    """Build deterministic TF-IDF index over JDs, learning modules, and PII-safe docs."""
    target_dir = index_dir or DEFAULT_VECTOR_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    records = _build_corpus_records(
        jd_path=jd_path,
        modules_path=modules_path,
        adhoc_dir=adhoc_dir,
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
        "doc_types": {
            "job_description": sum(1 for r in records if r["doc_type"] == "job_description"),
            "learning_module": sum(1 for r in records if r["doc_type"] == "learning_module"),
            "unstructured_doc": sum(1 for r in records if r["doc_type"] == "unstructured_doc"),
        },
        "records": [
            {
                "doc_type": r["doc_type"],
                "source_id": r["source_id"],
                "source_file": r["source_file"],
                "source_system": r["source_system"],
                "captured_at": r["captured_at"],
            }
            for r in records
        ],
    }
    (target_dir / CORPUS_META_FILENAME).write_text(
        json.dumps(meta_summary, indent=2),
        encoding="utf-8",
    )
    return meta_summary


def retrieve_similar_docs(
    query: str,
    top_k: int = 3,
    index_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Query the persisted TF-IDF index and return top_k chunks with provenance."""
    target_dir = index_dir or DEFAULT_VECTOR_DIR
    index_path = target_dir / INDEX_FILENAME
    if not index_path.exists():
        build_vector_index(index_dir=target_dir)

    artifact = joblib.load(index_path)
    vectorizer: TfidfVectorizer = artifact["vectorizer"]
    matrix = artifact["matrix"]
    records: list[dict[str, Any]] = artifact["records"]

    query_vec = vectorizer.transform([query])
    scores = cosine_similarity(query_vec, matrix).flatten()

    # Deterministic tie-break: sort by (-score, source_id)
    ranked_indices = sorted(
        range(len(records)),
        key=lambda idx: (-float(scores[idx]), records[idx]["source_id"]),
    )[:top_k]

    results: list[dict[str, Any]] = []
    for idx in ranked_indices:
        rec = records[idx]
        results.append(
            {
                "source_id": rec["source_id"],
                "doc_type": rec["doc_type"],
                "title": rec["title"],
                "score": round(float(scores[idx]), 4),
                "chunk_text": rec["chunk_text"],
                "provenance": {
                    "source_file": rec["source_file"],
                    "source_system": rec["source_system"],
                    "captured_at": rec["captured_at"],
                },
                "metadata": rec["metadata"],
            }
        )
    return results


if __name__ == "__main__":
    summary = build_vector_index()
    print("Built vector index:", json.dumps(summary, indent=2))
    print("\nQuery: Airflow FinOps CAB cost_center")
    print(json.dumps(retrieve_similar_docs("Airflow FinOps CAB cost_center", top_k=3), indent=2))
