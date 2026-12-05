import pytest
from copy import deepcopy

from contracts.schemas import GovernanceRole
from members.member4_quarantine_storage_dq.rbac_policy import filter_for_role


@pytest.fixture
def sample_payload():
    return {
        "employee_id": "EMP-1001",
        "full_name": "Aarav Mehta",
        "plan": {"modules": ["Python", "SQL"]},
        "capacity": {"hours_per_week": 6},
        "week1_unsaid_notes": ["Learn the internal deployment process"],
        "feedback_360_notes": ["Needs more stakeholder communication"],
        "interview_positives": ["Strong Python"],
        "interview_gaps": ["Limited SQL"],
        "appraisal_ratings": [4.8, 4.5],
        "approved_leave_days": 3,
        "rotational_shift_flag": True,
        "email": "aarav@example.com",
        "phone_number": "9876543210",
        "aadhaar_number": "123456781234",
        "raw_metadata": {
            "source": "HRMS",
            "future_promotion_outcome": "PROMOTED",
            "nested": {"future_score": 0.99, "source_version": "v1"},
        },
    }


def test_employee_cannot_see_restricted_feedback_or_raw_metadata(sample_payload):
    result = filter_for_role(sample_payload, GovernanceRole.EMPLOYEE)

    for key in (
        "feedback_360_notes",
        "interview_positives",
        "interview_gaps",
        "raw_metadata",
    ):
        assert key not in result


def test_manager_keeps_plan_capacity_and_week1_notes_but_hides_identifiers(sample_payload):
    result = filter_for_role(sample_payload, GovernanceRole.MANAGER)

    assert "plan" in result
    assert "capacity" in result
    assert "week1_unsaid_notes" in result
    assert "email" not in result
    assert "phone_number" not in result
    assert "aadhaar_number" not in result
    assert "future_promotion_outcome" not in result["raw_metadata"]
    assert "future_score" not in result["raw_metadata"]["nested"]
    assert result["raw_metadata"]["source"] == "HRMS"


def test_ld_partner_redacts_name_and_removes_appraisal_ratings(sample_payload):
    result = filter_for_role(sample_payload, GovernanceRole.LD_PARTNER)

    assert result["full_name"] == "REDACTED_EMP-1001"
    assert "appraisal_ratings" not in result


def test_sme_assessor_cannot_see_appraisal_or_interview_or_leave_fields(sample_payload):
    result = filter_for_role(sample_payload, GovernanceRole.SME_ASSESSOR)

    for key in (
        "appraisal_ratings",
        "interview_positives",
        "interview_gaps",
        "approved_leave_days",
        "rotational_shift_flag",
    ):
        assert key not in result


def test_filter_does_not_mutate_original_payload(sample_payload):
    original = deepcopy(sample_payload)
    filter_for_role(sample_payload, GovernanceRole.EMPLOYEE)
    assert sample_payload == original


def test_role_string_values_are_accepted(sample_payload):
    result = filter_for_role(sample_payload, GovernanceRole.EMPLOYEE.value)
    assert "feedback_360_notes" not in result
