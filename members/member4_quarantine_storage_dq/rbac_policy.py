"""
Role-Based Access Control (RBAC) filters for Member 4.

The function returns a filtered copy of the payload. It never mutates the
caller's original dictionary.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from contracts.schemas import GovernanceRole


def _normalise_key(key: Any) -> str:
    """Normalise a dictionary key for consistent policy matching."""
    return str(key).strip().lower().replace("-", "_").replace(" ", "_")


def _remove_keys_recursive(
    value: Any,
    blocked_keys: set[str],
) -> Any:
    """
    Recursively remove dictionary keys in blocked_keys.

    Lists and nested dictionaries are copied so that the input payload
    remains unchanged.
    """
    if isinstance(value, dict):
        cleaned: dict[Any, Any] = {}
        for key, item in value.items():
            normalised = _normalise_key(key)
            if normalised in blocked_keys:
                continue
            cleaned[key] = _remove_keys_recursive(item, blocked_keys)
        return cleaned

    if isinstance(value, list):
        return [_remove_keys_recursive(item, blocked_keys) for item in value]

    if isinstance(value, tuple):
        return tuple(_remove_keys_recursive(item, blocked_keys) for item in value)

    return deepcopy(value)


def _remove_future_metadata(value: Any) -> Any:
    """Remove raw_metadata entries whose keys begin with future_."""
    if isinstance(value, dict):
        return {
            key: _remove_future_metadata(item)
            for key, item in value.items()
            if not _normalise_key(key).startswith("future_")
        }
    if isinstance(value, list):
        return [_remove_future_metadata(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_remove_future_metadata(item) for item in value)
    return deepcopy(value)


def filter_for_role(payload: dict, role: GovernanceRole) -> dict:
    """
    Return a role-filtered copy of payload using the Member 4 access rules.

    Policies:
      EMPLOYEE:
        Remove feedback_360_notes, interview_positives, interview_gaps,
        and raw_metadata.

      MANAGER:
        Retain plan, capacity, and Week-1 unsaid notes; remove raw contact
        and government-ID fields, and future_* keys inside raw_metadata.

      LD_PARTNER:
        Replace full_name with REDACTED_<employee_id> and remove
        appraisal_ratings.

      SME_ASSESSOR:
        Remove appraisal_ratings, interview_positives, interview_gaps,
        approved_leave_days, and rotational_shift_flag.
    """
    if not isinstance(payload, dict):
        raise TypeError(
            f"payload must be dict, received {type(payload).__name__}"
        )

    if not isinstance(role, GovernanceRole):
        try:
            role = GovernanceRole(role)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Unsupported governance role: {role!r}") from exc

    result = deepcopy(payload)

    if role == GovernanceRole.EMPLOYEE:
        return _remove_keys_recursive(
            result,
            {
                "feedback_360_notes",
                "interview_positives",
                "interview_gaps",
                "promotion_flag",
                "promotion_flags",
                "raw_metadata",
            },
        )

    if role == GovernanceRole.MANAGER:
        cleaned = _remove_keys_recursive(
            result,
            {"email", "phone", "phone_number", "mobile", "aadhaar", "aadhaar_number", "pan", "pan_number"},
        )
        if "raw_metadata" in cleaned:
            cleaned["raw_metadata"] = _remove_future_metadata(cleaned["raw_metadata"])
        return cleaned

    if role == GovernanceRole.LD_PARTNER:
        cleaned = _remove_keys_recursive(result, {"appraisal_ratings"})
        if "full_name" in cleaned:
            emp_id = cleaned.get("employee_id", "UNKNOWN")
            cleaned["full_name"] = f"REDACTED_{emp_id}"
        return cleaned

    if role == GovernanceRole.SME_ASSESSOR:
        return _remove_keys_recursive(
            result,
            {
                "appraisal_ratings",
                "interview_positives",
                "interview_gaps",
                "approved_leave_days",
                "rotational_shift_flag",
            },
        )

    return result
