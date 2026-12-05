"""
Deterministic quality gates for Member 4's employee-data pipeline.

PII is scrubbed before validation and before a failed record is written to
quarantine. A quarantined record never receives cleaned_profile.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from contracts.schemas import (
    EmployeeProfile,
    QualityGateResult,
    QualityStatus,
)
from members.member4_quarantine_storage_dq.pii_scrubber import scrub_profile_pii


_CONTRADICTION_PHRASES = (
    "probation risk",
    "fails basic",
    "do not recommend",
)


def _jd_is_active(
    active_jds: dict[str, dict],
    jd_id: str,
    jd_version: str,
) -> bool:
    """
    Check whether the exact JD ID/version pair is present and ACTIVE.

    Supports the common forms:
      {(jd_id, version): {"status": "ACTIVE"}}
      {"jd_id|version": {"status": "ACTIVE"}}
      {"jd_id": {"version": version, "status": "ACTIVE"}}
      {"job_descriptions": [ ... ]}
      {"jd_id": [ {"version": ..., "status": ...}, ... ]}
    """
    # Tuple key form.
    entry = active_jds.get((jd_id, jd_version))  # type: ignore[arg-type]
    if isinstance(entry, dict):
        return str(entry.get("status", "")).upper() == "ACTIVE"

    # Composite string key form.
    for separator in ("|", "::", ":"):
        entry = active_jds.get(f"{jd_id}{separator}{jd_version}")
        if isinstance(entry, dict):
            return str(entry.get("status", "")).upper() == "ACTIVE"

    # List catalogue form, including {"job_descriptions": [...]}.
    catalogue = active_jds.get("job_descriptions")
    if isinstance(catalogue, list):
        for item in catalogue:
            if (
                isinstance(item, dict)
                and item.get("jd_id") == jd_id
                and item.get("version") == jd_version
            ):
                return str(item.get("status", "")).upper() == "ACTIVE"

    # JD ID mapped to a single version object or list of versions.
    entry = active_jds.get(jd_id)
    entries = entry if isinstance(entry, list) else [entry]
    for item in entries:
        if (
            isinstance(item, dict)
            and item.get("version") == jd_version
            and str(item.get("status", "")).upper() == "ACTIVE"
        ):
            return True

    # Generic mapping whose values contain jd_id/version fields.
    for item in active_jds.values():
        if isinstance(item, dict) and (
            item.get("jd_id") == jd_id
            and item.get("version") == jd_version
            and str(item.get("status", "")).upper() == "ACTIVE"
        ):
            return True

    return False


def _feedback_is_contradictory(profile: EmployeeProfile) -> bool:
    """Flag high appraisal ratings that conflict with negative feedback."""
    if not profile.appraisal_ratings:
        return False

    if mean(profile.appraisal_ratings) < 4.5:
        return False

    feedback_texts = (
        list(profile.interview_gaps)
        + list(profile.feedback_360_notes)
        + list(profile.interview_positives)
        + list(profile.week1_unsaid_notes)
    )
    combined_text = " ".join(feedback_texts).casefold()
    return any(phrase in combined_text for phrase in _CONTRADICTION_PHRASES)


def _write_quarantine_record(
    profile: EmployeeProfile,
    failure_reasons: list[str],
    quarantine_dir: Path,
) -> Path:
    """Write only the scrubbed profile and validation failures to quarantine."""
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    destination = quarantine_dir / f"{profile.record_id}.json"

    payload = {
        "record_id": profile.record_id,
        "employee_id": profile.employee_id,
        "status": QualityStatus.QUARANTINED.value,
        "profile": profile.model_dump(mode="json"),
        "failure_reasons": failure_reasons,
    }

    # Atomic replace avoids leaving a partially-written quarantine file.
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary.replace(destination)
    return destination


def evaluate_quality_gate(
    profile: EmployeeProfile,
    active_jds: dict[str, dict],
    schedule_employee_ids: set[str],
    quarantine_dir: Path | None = None,
) -> QualityGateResult:
    """
    Scrub PII, execute five deterministic checks, and pass or quarantine.

    The five check names are recorded in checks_passed or failure_reasons.
    A failure in any check quarantines the record.
    """
    if not isinstance(profile, EmployeeProfile):
        raise TypeError(
            "profile must be EmployeeProfile, "
            f"received {type(profile).__name__}"
        )

    # Scrub first so both clean records and quarantine output are masked.
    masked_profile, pii_types = scrub_profile_pii(profile)

    checks_passed: list[str] = []
    failure_reasons: list[str] = []

    def record_check(check_name: str, passed: bool) -> None:
        if passed:
            checks_passed.append(check_name)
        else:
            failure_reasons.append(check_name)

    # 1. DPDP consent.
    record_check(
        "DPDP_CONSENT",
        masked_profile.pii_consent_granted is True,
    )

    # 2. Mandatory target JD fields and at least one declared skill.
    mandatory_ok = (
        bool(masked_profile.target_jd_id.strip())
        and masked_profile.target_jd_version is not None
        and bool(masked_profile.target_jd_version.strip())
        and bool(masked_profile.skills)
    )
    record_check("MANDATORY_FIELDS", mandatory_ok)

    # 3. Exact target JD ID/version must exist and be ACTIVE.
    active_jd_ok = (
        bool(masked_profile.target_jd_id.strip())
        and masked_profile.target_jd_version is not None
        and _jd_is_active(
            active_jds,
            masked_profile.target_jd_id,
            masked_profile.target_jd_version,
        )
    )
    record_check("ACTIVE_JD_VERSION", active_jd_ok)

    # 4. High appraisal average must not conflict with critical negative notes.
    record_check(
        "FEEDBACK_CONTRADICTION",
        not _feedback_is_contradictory(masked_profile),
    )

    # 5. An HRMS schedule feed must exist for the employee.
    record_check(
        "SCHEDULE_FEED_PRESENT",
        masked_profile.employee_id in schedule_employee_ids,
    )

    checked_at = datetime.now(timezone.utc)

    if failure_reasons:
        output_dir = (
            Path(quarantine_dir)
            if quarantine_dir is not None
            else Path("storage") / "quarantine"
        )
        quarantine_path = _write_quarantine_record(
            masked_profile,
            failure_reasons,
            output_dir,
        )
        return QualityGateResult(
            record_id=masked_profile.record_id,
            employee_id=masked_profile.employee_id,
            status=QualityStatus.QUARANTINED,
            checked_at=checked_at,
            checks_passed=checks_passed,
            failure_reasons=failure_reasons,
            pii_fields_masked=pii_types,
            quarantine_path=str(quarantine_path),
            cleaned_profile=None,
        )

    status = (
        QualityStatus.PASSED_WITH_MASKING
        if pii_types
        else QualityStatus.PASSED
    )
    return QualityGateResult(
        record_id=masked_profile.record_id,
        employee_id=masked_profile.employee_id,
        status=status,
        checked_at=checked_at,
        checks_passed=checks_passed,
        failure_reasons=[],
        pii_fields_masked=pii_types,
        quarantine_path=None,
        cleaned_profile=masked_profile,
    )
