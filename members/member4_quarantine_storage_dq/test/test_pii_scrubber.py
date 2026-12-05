from datetime import datetime
from contracts.schemas import EmployeeProfile, JourneyTrack
from members.member4_quarantine_storage_dq.pii_scrubber import (
    scrub_text,
    scrub_profile_pii,
)


def test_scrub_text_masks_all_required_pii():
    raw = (
        "Email: vikram.personal99@gmail.com, Phone: +91-9845012345, "
        "Aadhaar: 4821-9302-1184, PAN: ABCDE1234F"
    )
    masked, types = scrub_text(raw)

    assert "[MASKED_AADHAAR]" in masked
    assert "[MASKED_PAN]" in masked
    assert "[MASKED_PHONE]" in masked
    assert "[MASKED_EMAIL]" in masked
    assert types == ["AADHAAR", "EMAIL", "PAN", "PHONE"]


def test_scrub_profile_masks_all_specified_fields_without_mutating_source():
    profile = EmployeeProfile(
        record_id="REC-TEST",
        employee_id="EMP-TEST",
        full_name="Test Employee",
        track=JourneyTrack.ONBOARDING,
        role_title="Data Engineer",
        target_jd_id="JD-DE-L2",
        target_jd_version="v2026.1",
        as_of_timestamp=datetime.fromisoformat("2026-11-24T09:30:00+05:30"),
        resume_summary="Contact test@example.com",
        week1_unsaid_notes=["Call +91-9845012345"],
        feedback_360_notes=["PAN ABCDE1234F"],
        poc_brief_text="Aadhaar 4821-9302-1184",
    )

    masked, types = scrub_profile_pii(profile)

    assert "[MASKED_EMAIL]" in masked.resume_summary
    assert "[MASKED_PHONE]" in masked.week1_unsaid_notes[0]
    assert "[MASKED_PAN]" in masked.feedback_360_notes[0]
    assert "[MASKED_AADHAAR]" in masked.poc_brief_text
    assert types == ["AADHAAR", "EMAIL", "PAN", "PHONE"]

    # The original object remains unchanged.
    assert "test@example.com" in profile.resume_summary
    assert "+91-9845012345" in profile.week1_unsaid_notes[0]


def test_scrub_text_with_no_pii_returns_empty_type_list():
    masked, types = scrub_text("No personal information is present.")
    assert masked == "No personal information is present."
    assert types == []
