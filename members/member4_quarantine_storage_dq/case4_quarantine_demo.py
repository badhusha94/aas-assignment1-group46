"""Runnable demonstration of Case 4 adversarial quarantine and PII masking.

Run from the project root:
    python -m members.member4_quarantine_storage_dq.case4_quarantine_demo
"""
from __future__ import annotations

import json
from pathlib import Path

from contracts.schemas import EmployeeProfile, QualityStatus
from .quality_gates import evaluate_quality_gate


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def run_case4_demo(data_dir: Path | None = None,
                   quarantine_dir: Path | None = None) -> dict:
    """Evaluate the three intentionally malformed records and show outcomes."""
    root = Path(data_dir) if data_dir is not None else _project_root() / "data"
    output_dir = (Path(quarantine_dir) if quarantine_dir is not None
                  else _project_root() / "storage" / "quarantine")

    raw_case = _load_json(root / "profiles" / "case4_malformed_quarantine.json")
    raw_records = raw_case.get("malformed_records", [])
    if not isinstance(raw_records, list) or not raw_records:
        raise ValueError("Case 4 file must contain a non-empty malformed_records list")

    jd_catalogue = _load_json(root / "catalogues" / "job_descriptions.json")
    jd_entries = jd_catalogue.get("job_descriptions", [])
    active_jds = {"job_descriptions": jd_entries}

    schedule_payload = _load_json(root / "schedules" / "hrms_schedule_feeds.json")
    schedule_entries = schedule_payload.get("schedule_feeds", [])
    schedule_ids = {
        item["employee_id"] for item in schedule_entries
        if isinstance(item, dict) and item.get("employee_id")
    }

    results = []
    for raw in raw_records:
        profile = EmployeeProfile.model_validate(raw)
        result = evaluate_quality_gate(
            profile=profile,
            active_jds=active_jds,
            schedule_employee_ids=schedule_ids,
            quarantine_dir=output_dir,
        )
        results.append(result)

    expected_ids = {"REC-4001", "REC-4002", "REC-4003"}
    observed_ids = {result.record_id for result in results}
    if observed_ids != expected_ids:
        raise AssertionError(
            f"Expected Case 4 records {sorted(expected_ids)}, got {sorted(observed_ids)}"
        )

    for result in results:
        if result.status != QualityStatus.QUARANTINED:
            raise AssertionError(f"{result.record_id} should have been quarantined")

    rec4001_path = output_dir / "REC-4001.json"
    rec4001_text = rec4001_path.read_text(encoding="utf-8")
    required_masks = (
        "[MASKED_AADHAAR]", "[MASKED_PAN]",
        "[MASKED_PHONE]", "[MASKED_EMAIL]",
    )
    missing_masks = [token for token in required_masks if token not in rec4001_text]
    if missing_masks:
        raise AssertionError(f"REC-4001 quarantine output missing masks: {missing_masks}")

    # Confirm that the original sensitive values are not present in quarantine.
    forbidden_values = (
        "4821-9302-1184", "ABCDE1234F",
        "+91-9845012345", "vikram.personal99@gmail.com",
    )
    leaked_values = [value for value in forbidden_values if value in rec4001_text]
    if leaked_values:
        raise AssertionError(f"PII leakage detected in quarantine output: {leaked_values}")

    summary = {
        "records_processed": len(results),
        "quarantined_count": sum(
            result.status == QualityStatus.QUARANTINED for result in results
        ),
        "all_quarantined": all(
            result.status == QualityStatus.QUARANTINED for result in results
        ),
        "rec4001_mask_tokens_verified": list(required_masks),
        "original_pii_absent": not leaked_values,
        "quarantine_dir": str(output_dir),
        "records": [
            {
                "record_id": result.record_id,
                "employee_id": result.employee_id,
                "status": result.status.value,
                "failure_reasons": result.failure_reasons,
                "pii_fields_masked": result.pii_fields_masked,
                "quarantine_path": result.quarantine_path,
            }
            for result in results
        ],
    }

    print("\n=== CASE 4: ADVERSARIAL QUARANTINE DEMO ===")
    print(f"Records processed : {summary['records_processed']}")
    print(f"Quarantined       : {summary['quarantined_count']}")
    print(f"PII masks verified: {', '.join(required_masks)}")
    print(f"Original PII absent from REC-4001 quarantine: {summary['original_pii_absent']}")
    for item in summary["records"]:
        print(f"\n{item['record_id']} ({item['employee_id']}) -> {item['status']}")
        print("  Failed checks:", ", ".join(item["failure_reasons"]) or "None")
        print("  PII types:", ", ".join(item["pii_fields_masked"]) or "None")
        print("  Quarantine:", item["quarantine_path"])

    return summary


if __name__ == "__main__":
    run_case4_demo()
