"""Point-in-time and future-outcome leakage guards for Member 2 Feature Store."""

from __future__ import annotations

from contracts.schemas import EmployeeProfile, ScheduleFeed


def strip_future_leakage(
    profile: EmployeeProfile,
    schedule: ScheduleFeed | None = None,
) -> tuple[EmployeeProfile, list[str]]:
    """Return a deep copy of profile with future_* metadata removed and point-in-time verified.

    Args:
        profile: Input employee profile (never mutated in place).
        schedule: Optional HRMS schedule feed whose timestamp must not exceed profile.as_of_timestamp.

    Returns:
        Tuple of (cleaned EmployeeProfile copy, sorted list of stripped future_* metadata keys).

    Raises:
        ValueError: If schedule.as_of_timestamp > profile.as_of_timestamp (future schedule leakage).
    """
    if schedule is not None and schedule.as_of_timestamp > profile.as_of_timestamp:
        raise ValueError(
            f"Point-in-time leakage detected for {profile.employee_id}: "
            f"schedule.as_of_timestamp ({schedule.as_of_timestamp.isoformat()}) > "
            f"profile.as_of_timestamp ({profile.as_of_timestamp.isoformat()})."
        )

    cleaned = profile.model_copy(deep=True)
    stripped_keys = sorted(
        key for key in cleaned.raw_metadata if key.startswith("future_")
    )
    for key in stripped_keys:
        cleaned.raw_metadata.pop(key, None)

    return cleaned, stripped_keys
