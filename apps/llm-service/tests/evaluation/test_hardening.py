import copy
import json

import pytest

import evaluation.expectations as expectations
from evaluation.expectations import ExpectationError, load_temporal_expectations
from evaluation.provenance import canonical_sha256
from evaluation.reporting import render_markdown
from evaluation.runner import _load_review_file, evaluate_offline


def overlays():
    return (json.loads(expectations.DEFAULT_EXPECTATIONS_PATH.read_text()), json.loads(expectations.REMEDIATION_EXPECTATIONS_PATH.read_text()))


def test_v1_rejects_context_and_unknown_fields(dataset):
    v1, v2 = overlays()
    load_temporal_expectations(dataset, overlay=v1)
    load_temporal_expectations(dataset, overlay=v2)
    for key in ("contextual_evidence", "unknown"):
        altered = copy.deepcopy(v1)
        altered["expectations"][0][key] = []
        with pytest.raises(ExpectationError): load_temporal_expectations(dataset, overlay=altered)
    with pytest.raises(ValueError, match="version does not match"):
        evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v1", expectation_overlay=v2)
    with pytest.raises(ValueError, match="version does not match"):
        evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v2", expectation_overlay=v1)


@pytest.mark.parametrize("kind", ["modified", "missing", "both_modified"])
def test_v2_rejects_corrupt_or_missing_v1_baseline(dataset, monkeypatch, tmp_path, kind):
    v1, v2 = overlays()
    baseline = tmp_path / "v1.json"
    if kind != "missing":
        v1["expectations"][0]["rule_refs"] = ["R01"]
        baseline.write_text(json.dumps(v1))
    if kind == "both_modified": v2["expectations"][0]["rule_refs"] = ["R01"]
    monkeypatch.setattr(expectations, "DEFAULT_EXPECTATIONS_PATH", baseline)
    with pytest.raises(ExpectationError): load_temporal_expectations(dataset, overlay=v2)


def test_live_configuration_rejects_changed_frozen_baseline(monkeypatch, tmp_path):
    from evaluation.deepseek_runner import RunnerError, _evaluation_config_sha256
    path = tmp_path / "modified.json"
    path.write_text(expectations.DEFAULT_EXPECTATIONS_PATH.read_text() + " ")
    monkeypatch.setattr(expectations, "DEFAULT_EXPECTATIONS_PATH", path)
    with pytest.raises(RunnerError, match="digest mismatch"):
        _evaluation_config_sha256()


def review_document(status="pending", reviewer=None):
    body = {"schema_version": "llm-04.5d-review-v2", "response_sha256": {}, "reviewer_identity": reviewer,
            "rubric_identity": "llm-04-temporal-rubric-v1", "cases": {}}
    body["adjudication"] = {"status": status, "reviewer": reviewer if status == "approved" else None,
                            "reason": "Approved" if status == "approved" else None,
                            "content_sha256": canonical_sha256(body)}
    return body


def test_explicit_review_approval_and_identity(tmp_path):
    path = tmp_path / "review.json"
    for reviewer in (None, "Quang"):
        path.write_text(json.dumps(review_document(reviewer=reviewer)))
        _, meta = _load_review_file(path, with_metadata=True)
        assert meta["adjudication"]["status"] == "pending"
    path.write_text(json.dumps(review_document("approved", "Quang")))
    _, meta = _load_review_file(path, with_metadata=True)
    assert meta["adjudication"]["status"] == "approved"
    path.write_text(json.dumps(review_document("approved", None)))
    with pytest.raises(ValueError): _load_review_file(path)
    altered = review_document("approved", "Quang")
    altered["cases"]["case-001"] = {}
    path.write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="review content"): _load_review_file(path)
    altered = review_document(); altered["adjudication"]["status"] = "unknown"
    path.write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="adjudication"): _load_review_file(path)


def test_legacy_v2_adjudication_never_auto_approved(dataset):
    report = evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v2")
    assert report["review_adjudication_status"] == "not_applicable"


def test_markdown_temporal_profile_and_na(dataset):
    report = evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v2")
    markdown = render_markdown(report)
    assert "LLM-04 Temporal Remediation V2" in markdown
    assert "not a fresh live evaluation or an independent benchmark" in markdown
    assert "range_endpoint_accuracy | N/A | 0 | N/A" in markdown
    assert report["evaluation_provenance"]["evaluation_fingerprint"] in markdown
    assert "# Historical Evaluation" in render_markdown({})
    report = evaluate_offline(dataset, evaluation_profile="llm-04-temporal-v1")
    assert "# LLM-04 Temporal Evaluation V1" in render_markdown(report)


@pytest.mark.parametrize('status,reviewer,expected', [('pending', None, 'pending'), ('pending', 'Quang', 'pending'), ('approved', 'Quang', 'approved')])
def test_adjudication_is_not_inferred_from_identity(dataset, tmp_path, first_case, write_json, response_payload_factory, status, reviewer, expected):
    import hashlib
    path = write_json(tmp_path / 'responses' / f'{first_case.case_id}.json', response_payload_factory(first_case))
    doc = review_document(status, reviewer)
    doc['response_sha256'] = {first_case.case_id: hashlib.sha256(path.read_bytes()).hexdigest()}
    doc['cases'] = {first_case.case_id: {'summary_review': {'reviewer': 'reviewer-a', 'faithfulness': 5,
        'required_fact_coverage': 1, 'conciseness_actionability': 5, 'semantic_source_grounding': 1, 'hallucination_count': 0}}}
    doc['adjudication']['content_sha256'] = canonical_sha256({k: v for k, v in doc.items() if k != 'adjudication'})
    review_path = tmp_path / 'review.json'; review_path.write_text(json.dumps(doc))
    cases, metadata = _load_review_file(review_path, with_metadata=True)
    report = evaluate_offline(dataset, responses_dir=path.parent, case_ids=[first_case.case_id], reviews=cases,
                              review_metadata=metadata, evaluation_profile='llm-04-temporal-v2')
    assert report['review_annotations_status'] == 'incomplete'  # Semantic claims remain unreviewed.
    assert report['review_adjudication_status'] == expected
    assert f'Adjudication: `{expected}`' in render_markdown(report)
    if status == 'pending': assert report['metrics']['summary_review']['status'] == 'provisional_pending_human_approval'
    else:
        assert report['metrics']['summary_review']['status'] == 'reviewed'
        path.write_text(path.read_text() + ' ')
        with pytest.raises(ValueError, match='different saved response'):
            evaluate_offline(dataset, responses_dir=path.parent, case_ids=[first_case.case_id], reviews=cases,
                             review_metadata=metadata, evaluation_profile='llm-04-temporal-v2')


def test_legacy_v1_review_remains_pending_in_remediation(dataset, tmp_path, first_case, write_json, response_payload_factory):
    import hashlib
    path = write_json(tmp_path / 'responses' / f'{first_case.case_id}.json', response_payload_factory(first_case))
    reviews = {first_case.case_id: {'summary_review': {'reviewer': 'Quang', 'faithfulness': 5, 'required_fact_coverage': 1,
                'conciseness_actionability': 5, 'semantic_source_grounding': 1, 'hallucination_count': 0}}}
    meta = {'schema_version':'llm-04.5a-review-v1','response_sha256':{first_case.case_id:hashlib.sha256(path.read_bytes()).hexdigest()},
            'reviewer_identity':'Quang','rubric_identity':'llm-04-temporal-rubric-v1','review_sha256':'a'*64}
    report = evaluate_offline(dataset, responses_dir=path.parent, case_ids=[first_case.case_id], reviews=reviews,
                              review_metadata=meta, evaluation_profile='llm-04-temporal-v2')
    assert report['review_adjudication_status'] == 'pending'


def test_v1_and_v2_case008_evidence_results_differ(dataset):
    from evaluation.matching import match_actions
    from evaluation.temporal_scoring import evaluate_temporal_actions
    v1,v2 = overlays(); case=dataset.case('case-008'); ids=['SEG-0002','SEG-0003','SEG-0004']
    pred={'id':'ACT-001','task':case.gold['action_items'][0]['task'],'source_segment_ids':ids,'raw_due_expression':'2026-12-15',
          'due_date':'2026-12-15','review_reasons':[],'due_date_resolution':{'status':'exact_date','start_date':None,'end_date':None,'needs_review':False,'source_segment_ids':ids}}
    matching=match_actions([pred],case.gold['action_items'])
    values=[]
    for overlay in (v1,v2):
        entry=next(row for row in overlay['expectations'] if row['case_id']=='case-008')
        values.append(evaluate_temporal_actions([entry],[pred],transcript_segments=case.request.transcript.segments,matching=matching)['metrics']['temporal_evidence_correctness']['value'])
    assert values == [0,1]
