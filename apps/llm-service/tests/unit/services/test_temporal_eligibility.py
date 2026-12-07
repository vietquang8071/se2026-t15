from datetime import date

import pytest

from app.services.temporal_eligibility import is_temporally_eligible
from app.services.temporal_grammar import recognize_temporal_expression
from app.services.temporal_resolver import VerifiedTemporalContext
from app.services.validation_models import VerificationStatus, VerificationVerdict


def verdict(status=VerificationStatus.SUPPORTED, reference="meeting_anchor", orientation="future", schema="v1.4"):
    return VerificationVerdict(request_id="req", transcript_revision_id="rev", claim_id="actions[0].raw_due_expression",
        status=status, schema_version=schema, reference_kind=reference, temporal_orientation=orientation)


def eligible(expression, result=None, anchor=date(2026, 10, 9), context=None):
    return is_temporally_eligible(recognize_temporal_expression(expression), result or verdict(), anchor_date=anchor, verified_context=context)


def test_absolute_expressions_do_not_require_meeting_anchor():
    assert eligible("vào 2026-12-15", verdict(reference="unknown", orientation="unknown"))
    assert eligible("từ 2026-12-01 đến 2026-12-15", verdict(reference="other_reference", orientation="past"))


@pytest.mark.parametrize(("orientation", "expected"), [("future", True), ("present", True), ("past", False), ("unknown", False)])
def test_weekday_same_day_orientation(orientation, expected):
    assert eligible("thứ Sáu này", verdict(orientation=orientation)) is expected


def test_present_weekday_requires_inclusive_same_day():
    assert not eligible("thứ Sáu tới", verdict(orientation="present"))
    assert not eligible("thứ Hai này", verdict(orientation="present"))


@pytest.mark.parametrize("expression", ["thứ Sáu tới", "tuần sau", "cuối tháng", "hôm qua", "trong vòng 3 ngày"])
@pytest.mark.parametrize("reference", ["unknown", "other_reference"])
def test_relative_expressions_require_meeting_reference(expression, reference):
    assert not eligible(expression, verdict(reference=reference))


def test_past_offsets_are_supported():
    assert eligible("hôm qua", verdict(orientation="past"))
    assert eligible("3 days ago", verdict(orientation="past"))


def test_context_required_and_bound_to_verdict():
    context = VerifiedTemporalContext("actions[0].temporal_context", "actions[0].raw_due_expression", "actions[0]", "req", "rev", None, 12, 2026, ("s",))
    assert not eligible("ngày 15")
    assert eligible("ngày 15", context=context)
    assert eligible("từ ngày 10 đến ngày 15", context=context)
    with pytest.raises(ValueError):
        eligible("ngày 15", context=VerifiedTemporalContext("actions[1].temporal_context", "actions[1].raw_due_expression", "actions[1]", "req", "rev", None, 12, 2026, ("s",)))


@pytest.mark.parametrize("status", [VerificationStatus.UNCERTAIN, VerificationStatus.UNSUPPORTED])
def test_unsupported_or_uncertain_never_eligible(status):
    assert not eligible("2026-12-15", verdict(status=status))


def test_legacy_and_missing_verdict_fail_closed():
    legacy = VerificationVerdict("req", "rev", "actions[0].raw_due_expression", VerificationStatus.SUPPORTED)
    with pytest.raises(ValueError):
        eligible("ngày mai", legacy)
    with pytest.raises(ValueError):
        is_temporally_eligible(recognize_temporal_expression("ngày mai"), None, anchor_date=date(2026, 10, 9))


def test_unknown_grammar_does_not_resolve():
    assert not eligible("không phải 2026-12-15")


@pytest.mark.parametrize(("expression", "orientation"), [
    ("tuần này", "present"), ("next week", "future"), ("cuối tháng", "present"),
    ("end of next month", "future"), ("today", "present"), ("in 3 days", "future"),
    ("within 0 days", "present"),
])
def test_relative_families_accept_verified_meeting_reference(expression, orientation):
    assert eligible(expression, verdict(reference="meeting_anchor", orientation=orientation))


def test_missing_expression_returns_false():
    assert not is_temporally_eligible(None, None, anchor_date=date(2026, 10, 9))


def test_invalid_or_forged_metadata_is_rejected():
    from dataclasses import replace
    bad = verdict()
    object.__setattr__(bad, "reference_kind", "forged")
    with pytest.raises(ValueError):
        eligible("ngày mai", bad)
    match = replace(recognize_temporal_expression("today"), family="absolute_date")
    with pytest.raises(ValueError):
        is_temporally_eligible(match, verdict(), anchor_date=date(2026, 10, 9))


def test_invalid_calendar_date_remains_resolver_responsibility():
    from app.services.temporal_resolver import TemporalInput, TemporalResolver
    expression = "2026-02-31"
    assert eligible(expression, verdict(reference="unknown", orientation="unknown"))
    assert TemporalResolver().resolve(TemporalInput(expression, date(2026, 10, 9), "UTC", ("seg",))).status == "unresolved"


@pytest.mark.parametrize(("expression", "orientation"), [
    ("hôm qua", "future"), ("ngày mai", "past"), ("3 days ago", "future"),
    ("in 3 days", "past"), ("hôm nay", "unknown"),
])
def test_relative_day_rejects_contradictory_or_unknown_orientation(expression, orientation):
    assert not eligible(expression, verdict(orientation=orientation))


@pytest.mark.parametrize("field", ["request_id", "transcript_revision_id"])
def test_missing_verdict_identity_fails_closed(field):
    value = verdict()
    object.__setattr__(value, field, "")
    with pytest.raises(ValueError):
        eligible("2026-12-15", value)


@pytest.mark.parametrize(("expression", "allowed"), [
    ("hôm nay", {"present", "future"}), ("in 0 days", {"present", "future"}),
    ("0 ngày trước", {"present", "future"}),
    ("trong vòng 3 ngày", {"present", "future"}), ("within 0 days", {"present", "future"}),
    ("tuần này", {"present", "future"}), ("this week", {"present", "future"}),
    ("cuối tháng", {"present", "future"}), ("end of this month", {"present", "future"}),
    ("tuần sau", {"future"}), ("next week", {"future"}),
    ("cuối tháng sau", {"future"}), ("end of next month", {"future"}),
    ("hôm qua", {"past"}), ("3 days ago", {"past"}),
    ("ngày mai", {"future"}), ("in 3 days", {"future"}),
])
@pytest.mark.parametrize("orientation", ["past", "present", "future", "unknown"])
def test_approved_orientation_matrix(expression, allowed, orientation):
    assert eligible(expression, verdict(orientation=orientation)) is (orientation in allowed)


@pytest.mark.parametrize("orientation", ["past", "present", "future", "unknown"])
@pytest.mark.parametrize("expression", ["2026-12-15", "từ 2026-12-10 đến 2026-12-15"])
def test_absolute_orientation_is_independent_of_reference(expression, orientation):
    assert eligible(expression, verdict(reference="unknown", orientation=orientation))


@pytest.mark.parametrize("orientation", ["past", "present", "future", "unknown"])
@pytest.mark.parametrize("expression", ["ngày 15", "từ ngày 10 đến ngày 15"])
def test_d15_verified_context_accepts_all_orientations(expression, orientation):
    context = VerifiedTemporalContext("actions[0].temporal_context", "actions[0].raw_due_expression", "actions[0]", "req", "rev", None, 12, 2026, ("s",))
    assert eligible(expression, verdict(reference="unknown", orientation=orientation), context=context)


@pytest.mark.parametrize("reference", ["other_reference", "unknown"])
@pytest.mark.parametrize("expression", ["hôm nay", "in 0 days", "within 3 days", "tuần này", "next week", "cuối tháng", "end of next month"])
def test_d12_d14_relative_families_reject_nonmeeting_reference(expression, reference):
    assert not eligible(expression, verdict(reference=reference, orientation="future"))
