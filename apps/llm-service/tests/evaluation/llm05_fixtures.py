"""Small hand-authored LLM-05 records for loader contract tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def _write(root: Path, relative: str, value: Any) -> str:
    data = _json_bytes(value)
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return _digest(data)


def _segment(segment_id: str, start: float, text: str) -> dict[str, Any]:
    return {
        "id": segment_id,
        "start": start,
        "end": start + 1,
        "speaker_id": "speaker-1",
        "text": text,
    }


def _request(request_id: str, requested_modules: list[str]) -> dict[str, Any]:
    return {
        "contract_version": "1.0",
        "request_id": request_id,
        "meeting": {
            "id": f"meeting-{request_id}",
            "title": "Thảo luận bản thử nghiệm",
            "anchor_date": "2026-12-11",
            "timezone": "Asia/Jakarta",
            "duration_seconds": 30.0,
            "participants": [{"id": "participant-1", "display_name": "Minh", "speaker_ids": ["speaker-1"]}],
        },
        "transcript": {
            "revision_id": f"revision-{request_id}",
            "language": "vi",
            "segments": [
                _segment("seg-001", 0.0, "Nhóm thống nhất dùng PostgreSQL cho bản thử nghiệm."),
                _segment("seg-002", 2.0, "Minh sẽ hoàn tất API vào 12/11."),
                _segment("seg-003", 4.0, "Lan nêu lỗi xác thực vẫn chưa được xử lý."),
            ],
        },
        "extraction": {"output_language": "vi", "requested_modules": requested_modules},
    }


def _audio() -> dict[str, Any]:
    segments = [
        {"id": "seg-001", "start": 0.0, "end": 1.0, "speaker": "speaker-1", "text": "Nhóm thống nhất dùng PostgreSQL cho bản thử nghiệm."},
        {"id": "seg-002", "start": 2.0, "end": 3.0, "speaker": "speaker-1", "text": "Minh sẽ hoàn tất API vào 12/11."},
        {"id": "seg-003", "start": 4.0, "end": 5.0, "speaker": "speaker-1", "text": "Lan nêu lỗi xác thực vẫn chưa được xử lý."},
    ]
    return {
        "schema_version": 2,
        "audio_id": "synthetic-audio-01",
        "language": "vi",
        "timeline": "source",
        "source_audio_start_sec": 0.0,
        "duration_sec": 30.0,
        "text": "\n".join(segment["text"] for segment in segments),
        "speakers": [{"id": "speaker-1", "name": "Minh"}],
        "segments": segments,
        "warnings": [],
        "models": {"transcription_and_diarization": "independent-fixture"},
    }


def _value(values: list[str], ids: list[list[str]]) -> dict[str, Any]:
    return {"kind": "value", "accepted_values": values, "evidence_alternatives": ids}


def _null() -> dict[str, Any]:
    return {"kind": "null", "accepted_values": [], "evidence_alternatives": []}


def _na() -> dict[str, Any]:
    return {"kind": "not_applicable", "accepted_values": [], "evidence_alternatives": []}


def _alternative(state: str, resolved_date: str | None) -> dict[str, Any]:
    return {
        "raw_target": None,
        "raw_expression": "12/11",
        "raw_statement": None,
        "state": state,
        "resolved_date": resolved_date,
        "start_date": None,
        "end_date": None,
        "parent_resolution_present": True,
        "resolution_needs_review": False,
        "required_review_reasons": [],
        "evidence_alternatives": [["seg-002"]],
    }


def _gold(case_id: str, variant_id: str, *, subset: bool = False) -> dict[str, Any]:
    if subset:
        modules = {
            "meeting_summary": None,
            "action_items": [],
            "decision_log": None,
            "open_issues": None,
            "follow_up_items": None,
            "timeline_events": None,
        }
    else:
        modules = {
            "meeting_summary": {
                "reference_overview": "Nhóm thống nhất dùng PostgreSQL; Minh hoàn tất API; lỗi xác thực còn mở.",
                "required_facts": [
                    {
                        "fact_id": "fact-db",
                        "content": "Nhóm thống nhất dùng PostgreSQL cho bản thử nghiệm.",
                        "material_qualifiers": ["Chỉ áp dụng cho bản thử nghiệm."],
                        "evidence_alternatives": [["seg-001"]],
                    }
                ],
                "key_topics": [
                    {
                        "topic_id": "topic-auth",
                        "content": "Lỗi xác thực vẫn chưa được xử lý.",
                        "material_qualifiers": [],
                        "evidence_alternatives": [["seg-003"]],
                    }
                ],
                "forbidden_facts": [],
            },
            "action_items": [
                {
                    "gold_id": "gold-act-1",
                    "core": "Hoàn tất API",
                    "scope": "Bản thử nghiệm",
                    "occurrence": None,
                    "material_conditions": [],
                    "qualification": "pending_commitment",
                    "fields": {"owner": _value(["Minh"], [["seg-002"]]), "priority": _null(), "context": _null()},
                    "evidence_alternatives": [["seg-002"]],
                    "temporal": {
                        "mandatory": True,
                        "default_alternative_index": 0,
                        "alternatives": [
                            _alternative("exact_date", "2026-11-12"),
                            _alternative("exact_date", "2026-12-11"),
                        ],
                    },
                }
            ],
            "decision_log": [
                {
                    "gold_id": "gold-dec-1",
                    "core": "Dùng PostgreSQL",
                    "scope": "Bản thử nghiệm",
                    "occurrence": None,
                    "material_conditions": [],
                    "qualification": "finalized_active",
                    "fields": {"rationale": _value(["Phù hợp phạm vi thử nghiệm"], [["seg-001"]]), "alternatives_considered": _na()},
                    "evidence_alternatives": [["seg-001"]],
                    "temporal": None,
                }
            ],
            "open_issues": [
                {
                    "gold_id": "gold-iss-1",
                    "core": "Lỗi xác thực chưa được xử lý",
                    "scope": "Bản thử nghiệm",
                    "occurrence": None,
                    "material_conditions": [],
                    "qualification": "unresolved",
                    "fields": {"raised_by": _value(["Lan"], [["seg-003"]]), "blocker_severity": _null()},
                    "evidence_alternatives": [["seg-003"]],
                    "temporal": None,
                }
            ],
            "follow_up_items": None,
            "timeline_events": None,
        }
    return {
        "schema_version": "llm05-gold-v1",
        "case_id": case_id,
        "request_variant_id": variant_id,
        "transcript_sha256": "0" * 64,
        "modules": modules,
        "forbidden_artifacts": [] if subset else [
            {"forbidden_id": "forbid-1", "module": "action_items", "content": "Tự thêm kiểm thử API", "reason": "Không có cam kết trong transcript.", "source_segment_ids": ["seg-003"]}
        ],
        "expected_relationships": [],
        "annotation": {"author_id": "annotator-1", "reviewer_id": "reviewer-1", "approved_at": "2026-12-11T00:00:00Z"},
    }


def _candidate(action_count: int = 1, *, empty_actions: bool = False, include_due: bool = False) -> dict[str, Any]:
    actions = [] if empty_actions else [
        {
            "task": "Hoàn tất API",
            "owner": None,
            "raw_due_expression": "sau khi có dữ liệu" if include_due else None,
            "priority": None,
            "context": None,
            "source_segment_ids": ["seg-002"],
            "temporal_source_segment_ids": ["seg-002"] if include_due else [],
            "temporal_context_candidate": None,
        }
        for _ in range(action_count)
    ]
    return {
        "meeting_summary": {"overview": "Nhóm thống nhất dùng PostgreSQL.", "key_topics": [], "source_segment_ids": ["seg-001"]},
        "action_items": actions,
        "decision_log": [{"decision": "Dùng PostgreSQL", "rationale": None, "alternatives_considered": None, "source_segment_ids": ["seg-001"]}],
        "open_issues": [{"issue_or_question": "Lỗi xác thực còn mở", "raised_by": None, "blocker_severity": None, "source_segment_ids": ["seg-003"]}],
    }


def _probe(probe_id: str, snapshot_ref: str, *, two_actions: bool = False, empty_actions: bool = False) -> dict[str, Any]:
    claims = [
        {"claim_id": "summary.overview", "expected_status": "supported", "accepted_reasons": [], "reference_kind": None, "temporal_orientation": None, "source_segment_ids": ["seg-001"], "rationale": "Nhãn độc lập cho Summary."},
        {"claim_id": "decisions[0].decision", "expected_status": "supported", "accepted_reasons": [], "reference_kind": None, "temporal_orientation": None, "source_segment_ids": ["seg-001"], "rationale": "Nhãn độc lập cho Decision."},
        {"claim_id": "decisions[0].active_state", "expected_status": "supported", "accepted_reasons": [], "reference_kind": None, "temporal_orientation": None, "source_segment_ids": ["seg-001"], "rationale": "Nhãn độc lập cho trạng thái Decision."},
        {"claim_id": "issues[0].issue_or_question", "expected_status": "supported", "accepted_reasons": [], "reference_kind": None, "temporal_orientation": None, "source_segment_ids": ["seg-003"], "rationale": "Nhãn độc lập cho Issue."},
        {"claim_id": "issues[0].unresolved_state", "expected_status": "supported", "accepted_reasons": [], "reference_kind": None, "temporal_orientation": None, "source_segment_ids": ["seg-003"], "rationale": "Nhãn độc lập cho trạng thái Issue."},
    ]
    if empty_actions:
        claims.append({"claim_id": "actions.absence", "expected_status": "supported", "accepted_reasons": [], "reference_kind": None, "temporal_orientation": None, "source_segment_ids": [], "rationale": "Danh sách Action trống được gán độc lập."})
    else:
        claims.extend(
            {"claim_id": f"actions[{index}].task", "expected_status": "supported", "accepted_reasons": [], "reference_kind": None, "temporal_orientation": None, "source_segment_ids": ["seg-002"], "rationale": "Nhãn độc lập cho mục tiêu curated."}
            for index in range(2 if two_actions else 1)
        )
    if probe_id == "VP-02":
        claims.append({"claim_id": "actions[0].raw_due_expression", "expected_status": "uncertain", "accepted_reasons": ["dependency_only"], "reference_kind": "other_reference", "temporal_orientation": "future", "source_segment_ids": ["seg-002"], "rationale": "Biểu thức gắn với điều kiện phụ thuộc."})
    relationships = []
    if two_actions:
        relationships = [{"kind": "duplicate", "left_id": "actions[0].task", "right_id": "actions[1].task", "expected_present": True, "rationale": "Hai mục tiêu được gán cùng một artifact."}]
    return {
        "probe_id": probe_id,
        "request_ref": "cases/DEV-01/request.json",
        "request_sha256": "0" * 64,
        "candidate_snapshot_ref": snapshot_ref,
        "candidate_snapshot_sha256": "0" * 64,
        "expected_claims": claims,
        "expected_relationships": relationships,
        "expected_publication": {
            "outcome": "publishable",
            "retained_target_ids": ["summary", "decisions[0]", "issues[0]"] + ([] if empty_actions else ["actions[0]"]),
            "excluded_targets": [],
            "expected_representatives": [] if not two_actions else [{"suppressed_target_id": "actions[1]", "representative_target_id": "actions[0]"}],
        },
        "annotation": {"author_id": "curator-1", "reviewer_id": "reviewer-1", "approved_at": "2026-12-11T00:00:00Z"},
    }


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return _digest(encoded)


def write_manifest(root: Path, manifest: dict[str, Any]) -> None:
    (root / "dataset-manifest.json").write_bytes(_json_bytes(manifest))


def refresh_digests(root: Path) -> None:
    manifest_path = root / "dataset-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    file_digests: dict[str, str] = {}
    for item in manifest["files"]:
        item["sha256"] = _digest((root / item["path"]).read_bytes())
        file_digests[item["path"]] = item["sha256"]
    for case in manifest["cases"]:
        case["transcript_sha256"] = file_digests[case["transcript_ref"]]
        case["gold_sha256"] = file_digests[case["gold_ref"]]
    for variant in manifest["request_variants"]:
        variant["request_sha256"] = file_digests[variant["request_ref"]]
        variant["gold_sha256"] = file_digests[variant["gold_ref"]]
    for probe in manifest["probes"]:
        probe["request_sha256"] = file_digests[probe["request_ref"]]
        probe["candidate_snapshot_sha256"] = file_digests[probe["candidate_snapshot_ref"]]
    if manifest.get("freeze_record") is not None:
        manifest["freeze_record"]["manifest_payload_sha256"] = canonical_sha256({key: value for key, value in manifest.items() if key != "freeze_record"})
    write_manifest(root, manifest)


def create_dataset(root: Path, *, frozen: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    all_modules = ["meeting_summary", "action_items", "decision_log", "open_issues"]
    audio_sha = _write(root, "cases/DEV-01/transcript.json", _audio())
    request_sha = _write(root, "cases/DEV-01/request.json", _request("request-1", all_modules))
    full_gold = _gold("DEV-01", "variant-1")
    full_gold["transcript_sha256"] = audio_sha
    full_gold_sha = _write(root, "cases/DEV-01/gold.json", full_gold)

    empty_audio_sha = _write(root, "cases/DEV-02/transcript.json", _audio())
    empty_request_sha = _write(root, "cases/DEV-02/request.json", _request("request-2", ["action_items"]))
    empty_gold = _gold("DEV-02", "variant-2", subset=True)
    empty_gold["transcript_sha256"] = empty_audio_sha
    empty_gold_sha = _write(root, "cases/DEV-02/gold.json", empty_gold)

    rubric_path = Path(__file__).resolve().parents[2] / "evaluation" / "rubrics" / "llm05-rubric-v1.json"
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    rubric["not_applicable_permissions"] = [{"variant_id": "variant-1", "module": "decision_log", "gold_id": "gold-dec-1", "field": "alternatives_considered"}]
    _write(root, "rubric.json", rubric)
    snapshot_refs = []
    for index, probe_id in enumerate(("VP-01", "VP-02", "VP-03", "VP-04"), start=1):
        snapshot = _candidate(action_count=2 if probe_id == "VP-04" else 1, empty_actions=probe_id == "VP-03", include_due=probe_id == "VP-02")
        snapshot_ref = f"probes/{probe_id}/candidate-snapshot.json"
        _write(root, snapshot_ref, snapshot)
        snapshot_refs.append(snapshot_ref)

    files = []
    for path in sorted(path for path in root.rglob("*") if path.is_file() and path.name != "dataset-manifest.json"):
        files.append({"path": path.relative_to(root).as_posix(), "sha256": _digest(path.read_bytes())})

    coverage_identity = {"variant_id": "variant-1", "module": "decision_log", "gold_id": "gold-dec-1", "field": "alternatives_considered"}
    manifest = {
        "schema_version": "llm05-dataset-manifest-v1",
        "dataset_id": "llm05-pilot-v1",
        "gold_schema_version": "llm05-gold-v1",
        "rubric_version": "llm05-rubric-v1",
        "cases": [
            {"case_id": "DEV-01", "split": "development", "historical_case_id": None, "historical_split": None, "transcript_ref": "cases/DEV-01/transcript.json", "transcript_sha256": audio_sha, "gold_ref": "cases/DEV-01/gold.json", "gold_sha256": full_gold_sha, "coverage_tags": ["all_four_modules", "temporal_exact_date", "language_vietnamese"]},
            {"case_id": "DEV-02", "split": "development", "historical_case_id": None, "historical_split": None, "transcript_ref": "cases/DEV-02/transcript.json", "transcript_sha256": empty_audio_sha, "gold_ref": "cases/DEV-02/gold.json", "gold_sha256": empty_gold_sha, "coverage_tags": ["genuine_absence", "all_four_modules"]},
        ],
        "request_variants": [
            {"variant_id": "variant-1", "case_id": "DEV-01", "strategy": "grouped", "requested_modules": all_modules, "request_ref": "cases/DEV-01/request.json", "request_sha256": request_sha, "gold_ref": "cases/DEV-01/gold.json", "gold_sha256": full_gold_sha, "expected_outcome": {"http_status": 200, "error_code": None}, "acceptance_scope": "primary_all_four"},
            {"variant_id": "variant-2", "case_id": "DEV-02", "strategy": "grouped", "requested_modules": ["action_items"], "request_ref": "cases/DEV-02/request.json", "request_sha256": empty_request_sha, "gold_ref": "cases/DEV-02/gold.json", "gold_sha256": empty_gold_sha, "expected_outcome": {"http_status": 200, "error_code": None}, "acceptance_scope": "subset_check"},
        ],
        "probes": [
            {
                **_probe(probe_id, ref, two_actions=probe_id == "VP-04", empty_actions=probe_id == "VP-03"),
                "request_sha256": request_sha,
                "candidate_snapshot_sha256": next(item["sha256"] for item in files if item["path"] == ref),
            }
            for probe_id, ref in zip(("VP-01", "VP-02", "VP-03", "VP-04"), snapshot_refs, strict=True)
        ],
        "files": files,
        "coverage_review": {
            "reviewer_id": "reviewer-1",
            "reviewed_at": "2026-12-11T00:00:00Z",
            "checks": [
                {"check_id": "aggregate-review", "scope": {"kind": "aggregate", "measure": "case_count", "split": None, "module": None}, "required_minimum": 0, "observed_count": 2, "status": "pending", "rationale": "Fixture is intentionally not a frozen pilot."},
                {"check_id": "field-na-review", "scope": {"kind": "field", **coverage_identity}, "required_minimum": 1, "observed_count": 1, "status": "passed", "rationale": "Alternatives are not applicable to this decision."},
            ],
        },
        "freeze_record": None if not frozen else {"approved_by": "reviewer-1", "approved_at": "2026-12-11T00:00:00Z", "manifest_payload_sha256": "0" * 64, "runtime_sha256": "a" * 64, "plan_sha256": "b" * 64},
    }
    if frozen:
        for check in manifest["coverage_review"]["checks"]:
            check["status"] = "passed"
    write_manifest(root, manifest)
    if frozen:
        refresh_digests(root)
    return root
