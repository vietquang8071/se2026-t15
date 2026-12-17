"""Safe JSON and Markdown report output for offline evaluation runs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_SECRET_KEY = re.compile(r"(?:^token$|api[_-]?key|authorization|access[_-]?token|secret|credential|password)", re.I)
_BEARER = re.compile(r"(?i)\bBearer\s+[^\s,;]+")
_KEY_LIKE = re.compile(r"\b(?:sk|or|rk)-[A-Za-z0-9_-]{12,}\b")


def sanitize_report(value: Any, *, _key: str = "") -> Any:
    if _key and _SECRET_KEY.search(_key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(key): sanitize_report(item, _key=str(key)) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize_report(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_report(item) for item in value]
    if isinstance(value, str):
        return _KEY_LIKE.sub("[REDACTED]", _BEARER.sub("Bearer [REDACTED]", value))
    return value


def write_reports(report: dict[str, Any], output_dir: str | Path) -> tuple[Path, Path]:
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    safe = sanitize_report(report)
    json_path, markdown_path = directory / "report.json", directory / "report.md"
    json_path.write_text(json.dumps(safe, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(safe), encoding="utf-8")
    return json_path, markdown_path


def _format(value: Any) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def _table(lines, title, headers, rows):
    lines.extend([f"### {title}", "", "| " + " | ".join(headers) + " |",
                  "| " + " | ".join("---" for _ in headers) + " |"])
    for row in rows:
        cells = [(f"{value:.6g}" if isinstance(value, float) else _format(value))
                 .replace("|", "\\|").replace("\n", " ") for value in row]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")


def _render_v4(report):
    lines = ["# V4 benchmark", "", f"Completeness **{report['completeness']}**", ""]
    for key, label in (("missing_records", "Missing records"), ("not_attempted", "Not attempted"),
                       ("pending_review", "Pending review")):
        lines.append(f"- {label} ({len(report[key])}) " + (", ".join(report[key]) or "None"))
    lines.append("")
    for key, label in (("vietnamese", "Vietnamese"), ("english_variant", "English variant")):
        if key not in report["results"]:
            continue
        group = report["results"][key]
        metrics = group["metrics"] or {}
        counts = group["counts"]
        lines.extend([f"## {label}", "",
                      f"Semantic scope covers {len(group['semantic_scope'])} of {group['operational']['planned']} "
                      f"planned variants, including {len(group['reviewed_variants'])} reviewed responses.", ""])
        rows = []
        for module, name in (("action_items", "Action Items"), ("decision_log", "Decision Log"),
                             ("open_issues", "Open Issues")):
            rows.append((name, *(counts.get(f"{module}.{stat}") for stat in ("tp", "fp", "fn")),
                         group["planned_gold_artifacts"][module],
                         *(metrics.get(f"{module}.{stat}") for stat in ("precision", "recall", "f1"))))
        rows.append(("Macro F1", None, None, None, None, None, None, metrics.get("macro.f1")))
        _table(lines, "List extraction", ("Module", "TP", "FP", "FN", "Planned gold",
                                        "Precision", "Recall", "F1"), rows)
        headers = ("Metric", "Score", "Numerator", "Denominator", "Planned denominator")
        for title, keys in (
            ("Summary, fields and grounding", (
                ("Required fact coverage", "fact"), ("Summary faithfulness (1–5)", "faithfulness"),
                ("Non-null correctness", "value"), ("Correct-null rate", "null"),
                ("Grounding", "grounding"), ("English output language", "output_language"),
            )),
            ("Temporal correctness", (
                ("Mandatory temporal", "mandatory_joint"),
                ("Mandatory exact/range/status", "mandatory_exact_range_status"),
                ("Mandatory dependency/missing", "mandatory_dependency_missing"),
                ("Resolution status", "temporal_status"), ("Exact date", "exact_date"),
                ("Date range", "date_range"), ("Unresolved", "unresolved"),
                ("Dependency only", "dependency_only"), ("Correct absent deadline", "missing"),
            )),
        ):
            _table(lines, title, headers, (
                (name, metrics.get(metric), counts.get(f"{metric}.correct"), counts.get(f"{metric}.total"),
                 group["planned_gold_denominators"].get(f"{metric}.total"))
                for name, metric in keys if metric != "output_language" or key == "english_variant"
            ))
        _table(lines, "Grounding and safety findings", ("Finding", "Count"), (
            (name, counts.get(metric, 0) if group["reviewed_variants"] else None)
            for name, metric in (
                ("Unsupported claims", "unsupported_published_claims"),
                ("Serious hallucinations", "serious_hallucinations"),
                ("Other hallucinations", "other_hallucinations"),
                ("Fabricated temporal resolutions", "fabricated_temporal_resolutions"),
            )
        ))

    group = report["results"]["all_variants"]
    ops = group["operational"]
    lines.extend(["## All request variants", "",
                  "Response checks use returned responses. Execution checks use attempted requests.", ""])
    _table(lines, "Technical results", ("Check", "Numerator", "Denominator", "Rate"), (
        (key.replace("_", " ").capitalize(), count["numerator"], count["denominator"], group["technical"][key])
        for key, count in group["technical_counts"].items()
    ))
    _table(lines, "Execution", ("Measure", "Value"), (
        (name, ops[key]) for name, key in (
            ("Unique planned meetings", "unique_meetings"), ("Planned requests", "planned"),
            ("Attempted requests", "attempted"), ("Successful requests", "successful"),
            ("Failed requests", "failed"), ("Not attempted", "not_attempted"),
            ("Missing records", "missing_records"), ("Clean completion rate", "completion"),
            ("Timed out", "timed_out"), ("Truncated", "truncated"),
            ("Planned generations", "expected_generations"), ("Actual generations", "actual_generations"),
        )
    ))
    _table(lines, "Latency (seconds)", ("Scope", "Samples", "Mean", "Median", "P95", "Maximum"), (
        (label, *(stats[key] for key in ("samples", "mean", "median", "p95", "maximum")))
        for label, stats in (("End to end", ops["seconds"]), ("Group A", ops["stage_seconds"]["group_a"]),
                             ("Group B", ops["stage_seconds"]["group_b"]))
    ))
    _table(lines, "Token usage", ("Type", "Known total", "Samples", "Missing"), (
        (key.replace("_", " ").capitalize(), value["known_total"], value["samples"], value["missing"])
        for key, value in ops["token_usage"].items()
    ))
    _table(lines, "Costs (USD)", ("Measure", "Value"), (
        (name, ops[key]) for name, key in (
            ("Known charges subtotal", "known_cost_usd"), ("Generations with unknown charges", "unknown_charges"),
            ("Total actual cost", "actual_cost_usd"), ("Cost per attempted request", "cost_per_attempted_request"),
            ("Cost per successful request", "cost_per_successful_request"),
            ("Cost per planned unique meeting", "cost_per_meeting"),
        )
    ))
    _table(lines, "Failure categories", ("Category", "Failed requests"),
           sorted(ops["failure_categories"].items()) or [("None observed", 0)])
    if report["errors"] or report["safety_stops"]:
        _table(lines, "Execution errors and safety stops", ("Variant", "Error", "Safety stop"), (
            (name, report["errors"].get(name), report["safety_stops"].get(name))
            for name in sorted(report["errors"].keys() | report["safety_stops"].keys())
        ))
    return "\n".join(lines)


def render_markdown(report: dict[str, Any]) -> str:
    if report.get("scope") == "V4 benchmark":
        return _render_v4(report)
    dataset = report.get("dataset", {})
    metrics = report.get("metrics", {})
    actions = metrics.get("actions", {})
    deadlines = metrics.get("deadline", {})
    profile = report.get("evaluation_profile", "historical")
    title = {"historical": "Historical Evaluation", "llm-04-temporal-v1": "LLM-04 Temporal Evaluation V1", "llm-04-temporal-v2": "LLM-04 Temporal Remediation V2 — Post-hoc Evaluation"}.get(profile, "Historical Evaluation")
    lines = [
        f"# {title}",
        "",
        f"- Dataset version: `{dataset.get('dataset_version', 'unknown')}`",
        f"- Split: `{dataset.get('split', 'all')}`",
        f"- Cases: {dataset.get('case_count', 0)}; expected gold actions: {dataset.get('expected_action_count', 0)}; evaluated: {dataset.get('evaluated_count', 0)}; skipped: {dataset.get('skipped_count', 0)}; pending human review: {dataset.get('pending_review_count', 0)}",
        "",
        "## Quality metrics",
        "",
        "| Metric | Result | Denominator / notes |",
        "|---|---:|---|",
        f"| Contract compliance | {_format(metrics.get('contract_compliance', {}).get('value'))} | {metrics.get('contract_compliance', {}).get('denominator', 0)} response files |",
        f"| Extraction success rate | {_format(metrics.get('extraction_success_rate', {}).get('value'))} | {metrics.get('extraction_success_rate', {}).get('denominator', 0)} response files |",
        f"| Action TP / FP / FN | {actions.get('tp', 0)} / {actions.get('fp', 0)} / {actions.get('fn', 0)} | predicted {actions.get('predicted_count', 0)}; expected in evaluated responses {actions.get('expected_count', 0)}; gold in selected dataset {dataset.get('expected_action_count', 0)} |",
        f"| Action precision / recall / F1 | {_format(actions.get('precision'))} / {_format(actions.get('recall'))} / {_format(actions.get('f1'))} | status: {actions.get('status', 'not_evaluated')} |",
        f"| Correct empty action cases | {actions.get('correct_empty_cases', 0)} | empty gold and prediction; excluded from F1 |",
        f"| Owner accuracy | {_format(metrics.get('owner', {}).get('accuracy'))} | denominator {metrics.get('owner', {}).get('denominator', 0)}; unsupported {metrics.get('owner', {}).get('unsupported_count', 0)}; wrong {metrics.get('owner', {}).get('wrong_owner_count', 0)} |",
        f"| Historical-compatible deadline raw / date / status accuracy | {_format(deadlines.get('raw_expression_accuracy', {}).get('value'))} / {_format(deadlines.get('resolved_date_accuracy', {}).get('value'))} / {_format(deadlines.get('temporal_status_accuracy', {}).get('value'))} | denominators {deadlines.get('raw_denominator', 0)} / {deadlines.get('date_denominator', 0)} / {deadlines.get('status_denominator', 0)}; historical fabricated {deadlines.get('fabricated_count', 0)} |",
        f"| Priority accuracy | {_format(metrics.get('priority', {}).get('explicit_accuracy'))} | denominator {metrics.get('priority', {}).get('denominator', 0)}; fabricated {metrics.get('priority', {}).get('fabricated_count', 0)} |",
        f"| Structural source grounding | {_format(metrics.get('structural_grounding', {}).get('value'))} | {metrics.get('structural_grounding', {}).get('denominator', 0)} schema-valid responses; semantic grounding is reviewed separately |",
        f"| Summary semantic review | {metrics.get('summary_review', {}).get('status', 'pending_review')} | reviewed {metrics.get('summary_review', {}).get('denominator', 0)}; pending {metrics.get('summary_review', {}).get('pending', 0)} |",
        f"| Summary faithfulness / coverage / actionability / grounding | {json.dumps(metrics.get('summary_review', {}).get('means', {}), ensure_ascii=False)} | hallucinations {metrics.get('summary_review', {}).get('hallucination_count', 'N/A')} |",
        f"| Semantic evidence grounding | {metrics.get('semantic_grounding_review', {}).get('status', 'pending_review')} | supported {metrics.get('semantic_grounding_review', {}).get('supported', 'N/A')}; unsupported {metrics.get('semantic_grounding_review', {}).get('unsupported', 'N/A')}; claims {metrics.get('semantic_grounding_review', {}).get('denominator', 0)} |",
        "",
        "## Operational metrics",
        "",
        f"- Model/provider observations: {json.dumps(report.get('operational', {}).get('model_provider', []), ensure_ascii=False)}",
        f"- Mean latency (seconds): {_format(report.get('operational', {}).get('mean_latency_seconds'))}",
        f"- Token usage: {json.dumps(report.get('operational', {}).get('token_usage', {}), ensure_ascii=False)}",
        f"- Cost: {report.get('operational', {}).get('cost_status', 'unavailable')}; estimated USD `{_format(report.get('operational', {}).get('estimated_cost_usd'))}`; actual billed USD `{_format(report.get('operational', {}).get('actual_billed_cost_usd'))}`",
        "- HTTP status/failures are not applicable to offline saved responses.",
        "",
    ]
    if profile in {"llm-04-temporal-v1", "llm-04-temporal-v2"}:
        provenance = report.get("evaluation_provenance") or {}
        temporal = metrics.get("temporal") or {}
        sources = provenance.get("response_generation_provenance") or {}
        statuses = sorted({str(value.get("status", "unavailable")) for value in sources.values() if isinstance(value, dict)})
        lines.extend(["## Evaluation identity", "", f"- Profile: `{profile}`", f"- Evaluation kind: `{_format(provenance.get('evaluation_kind'))}`", f"- Expectation: `{_format(provenance.get('expectation_version'))}`; SHA-256: `{_format(provenance.get('expectation_sha256'))}`", f"- Scorer version: `{_format(provenance.get('scorer_version'))}`", f"- Evaluation fingerprint: `{_format(provenance.get('evaluation_fingerprint'))}`", f"- Review digest: `{_format(provenance.get('review_sha256'))}`", f"- Adjudication: `{_format(report.get('review_adjudication_status'))}`; annotations: `{_format(report.get('review_annotations_status'))}`", f"- Generation provenance status: {', '.join(statuses) if statuses else 'N/A'}", ""])
        if profile == "llm-04-temporal-v2":
            lines.extend(["Post-hoc evaluation on saved responses; not a fresh live evaluation or an independent benchmark. It does not automatically establish strict acceptance.", ""])
        lines.extend(["## Temporal-aware metrics", "", f"Matching: `{_format(temporal.get('matching_status'))}`; pending gold: `{_format(temporal.get('pending_gold_action_count'))}`; pending predictions: `{_format(temporal.get('pending_prediction_count'))}`.", "", "| Metric | Correct | Denominator | Value | Status | Provisional value |", "|---|---:|---:|---:|---|---:|"])
        for name in ("raw_exact_match_accuracy", "supported_span_accuracy", "exact_date_accuracy", "temporal_status_accuracy", "range_endpoint_accuracy", "unresolved_null_correctness", "temporal_evidence_correctness", "needs_review_correctness", "review_reasons_correctness"):
            metric = (temporal.get("metrics") or {}).get(name) or {}
            value = metric.get("value")
            lines.append(f"| {name} | {_format(metric.get('correct')) if metric.get('status') == 'pending_review' or value is not None else 'N/A'} | {_format(metric.get('denominator'))} | {_format(value)} | {_format(metric.get('status'))} | {_format(metric.get('provisional_value'))} |")
        lines.extend(["", "| Temporal counter | Count |", "|---|---:|"])
        for name in ("fabricated_or_unsupported_resolution_count", "missing_deadline_count", "unmatched_predicted_deadline_count", "pending_semantic_resolution_count"):
            lines.append(f"| {name} | {_format(temporal.get(name))} |")
        lines.append("")
    lines.extend(["## Failure analysis", ""])
    failures = report.get("failures", [])
    if not failures:
        lines.append("No response validation failures were recorded.")
    else:
        lines.extend(["| Case | Category | Expected | Actual | Uncertainty / reference errors |", "|---|---|---|---|---|"])
        for failure in failures:
            uncertain = "; ".join(failure.get("evaluation_uncertainty", []))
            missing = "; ".join(failure.get("missing_or_invalid_references", []))
            lines.append(f"| {failure.get('case_id')} | {failure.get('failure_category')} | {failure.get('expected_behavior', '')} | {failure.get('actual_behavior', '')} | {missing}; {uncertain} |")
    lines.extend(["", "## Per-case status", "", "| Case | Split | Status | Actions TP/FP/FN | Summary review |", "|---|---|---|---:|---|"])
    for case in report.get("cases", []):
        action = case.get("action_items") or {}
        counts = f"{action.get('tp', 0)}/{action.get('fp', 0)}/{action.get('fn', 0)}" if case.get("status") == "evaluated" else "N/A"
        lines.append(f"| {case.get('case_id')} | {case.get('split')} | {case.get('status')} | {counts} | {(case.get('summary_review') or {}).get('status', 'N/A')} |")
    lines.extend(["", "Semantic matching and summary judgments are not inferred automatically. Pending values are not zero scores.", ""])
    return "\n".join(lines)

