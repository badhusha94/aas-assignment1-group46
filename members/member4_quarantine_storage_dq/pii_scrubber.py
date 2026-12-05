"""
PII detection and masking for Member 4's data-quality pipeline.

The module follows the shared contracts in contracts/schemas.py and does not
modify the original EmployeeProfile object.
"""

from __future__ import annotations

import re
from typing import Iterable

from contracts.schemas import EmployeeProfile


# Order matters: Aadhaar is masked before the general phone-number pattern
# so its digit groups are not incorrectly classified as a phone number.
_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "AADHAAR",
        re.compile(r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}\b"),
    ),
    (
        "PAN",
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE),
    ),
    (
        "EMAIL",
        re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ),
    (
        "PHONE",
        re.compile(
            r"(?:\+91[-\s]?)?[6-9]\d{4}[-\s]?\d{5}\b"
            r"|\+?\d[\d\s-]{8,14}\d"
        ),
    ),
)

_MASK_TOKENS = {
    "AADHAAR": "[MASKED_AADHAAR]",
    "PAN": "[MASKED_PAN]",
    "PHONE": "[MASKED_PHONE]",
    "EMAIL": "[MASKED_EMAIL]",
}


def scrub_text(text: str) -> tuple[str, list[str]]:
    """
    Detect and mask Aadhaar, PAN, phone numbers, and email addresses.

    Returns:
        A tuple containing the masked text and sorted unique PII type names.
        PII type names are: AADHAAR, PAN, PHONE, and EMAIL.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be str, received {type(text).__name__}")

    masked_text = text
    detected_types: set[str] = set()

    for pii_type, pattern in _PII_PATTERNS:
        masked_text, count = pattern.subn(_MASK_TOKENS[pii_type], masked_text)
        if count:
            detected_types.add(pii_type)

    return masked_text, sorted(detected_types)


def _scrub_string_list(values: Iterable[str]) -> tuple[list[str], set[str]]:
    """Scrub each string in a profile list field."""
    cleaned_values: list[str] = []
    detected: set[str] = set()

    for value in values:
        cleaned_value, pii_types = scrub_text(value)
        cleaned_values.append(cleaned_value)
        detected.update(pii_types)

    return cleaned_values, detected


def scrub_profile_pii(
    profile: EmployeeProfile,
) -> tuple[EmployeeProfile, list[str]]:
    """
    Return a PII-masked copy of an EmployeeProfile.

    Scanned fields:
      - resume_summary
      - week1_unsaid_notes
      - feedback_360_notes
      - poc_brief_text

    The source profile is not mutated. The returned PII type list is sorted
    and unique across all scanned fields.
    """
    if not isinstance(profile, EmployeeProfile):
        raise TypeError(
            "profile must be an EmployeeProfile, "
            f"received {type(profile).__name__}"
        )

    detected_types: set[str] = set()
    updates: dict[str, object] = {}

    # Scalar text fields.
    for field_name in ("resume_summary", "poc_brief_text"):
        value = getattr(profile, field_name)
        if value is not None:
            cleaned_value, pii_types = scrub_text(value)
            updates[field_name] = cleaned_value
            detected_types.update(pii_types)

    # List-of-text fields.
    for field_name in ("week1_unsaid_notes", "feedback_360_notes"):
        cleaned_values, pii_types = _scrub_string_list(
            getattr(profile, field_name)
        )
        updates[field_name] = cleaned_values
        detected_types.update(pii_types)

    masked_profile = profile.model_copy(update=updates, deep=True)
    return masked_profile, sorted(detected_types)
