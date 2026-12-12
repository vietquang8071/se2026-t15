"""Offline draft validation using the repository's actual LLM-05 schema and validators.
Run from apps/llm-service. This is deliberately NOT final pilot validation.
"""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Literal

sys.path.insert(0, str(Path.cwd()))
from app.schemas.common import ContractModel, OpaqueId
from app.schemas.request import ExtractionRequest
from evaluation.llm05_schemas import GoldDocument, CaseRecord, RequestVariantRecord, RubricDocument
from evaluation.llm05_validation import _validate_gold
from evaluation.validation import validate_audio_transcript, validate_audio_request_consistency


class DraftAnnotation(ContractModel):
    author_id: OpaqueId
    reviewer_id: None
    approved_at: None


class DraftGold(GoldDocument):
    annotation: DraftAnnotation


def main():
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / 'dataset-manifest.draft.json').read_text(encoding='utf-8'))
    rubric = RubricDocument.model_validate_json(Path('evaluation/rubrics/llm05-rubric-v1.json').read_text(encoding='utf-8'))
    for asset in manifest['files']:
        assert hashlib.sha256((root / asset['path']).read_bytes()).hexdigest() == asset['sha256'], asset['path']
    cases = {r['case_id']: CaseRecord.model_validate(r) for r in manifest['cases']}
    issues = []
    for v in manifest['request_variants']:
        variant = RequestVariantRecord.model_validate(v)
        case = cases[variant.case_id]
        audio = json.loads((root / case.transcript_ref).read_text(encoding='utf-8'))
        request = ExtractionRequest.model_validate_json((root / variant.request_ref).read_text(encoding='utf-8'))
        gold = DraftGold.model_validate_json((root / variant.gold_ref).read_text(encoding='utf-8'))
        local_issues = validate_audio_transcript(audio, case_id=case.case_id)
        if not local_issues:
            local_issues += validate_audio_request_consistency(audio, request, case_id=case.case_id)
        local_issues += _validate_gold(gold, request, variant, case, rubric, SimpleNamespace(coverage_review=SimpleNamespace(checks=[])), case_id=case.case_id)
        issues.extend(local_issues)
        print(f'{case.case_id}: {"PASS (draft only)" if not local_issues else "FAIL"}')
    for issue in issues:
        print(issue, file=sys.stderr)
    print('No claim of PilotManifest acceptance, human gold approval, or holdout freshness.')
    return 1 if issues else 0


if __name__ == '__main__':
    raise SystemExit(main())
