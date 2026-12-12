"""Supplemental draft data only. Official PilotManifest remains strict."""
import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from app.schemas.common import ContractModel, OpaqueId
from app.schemas.request import ExtractionRequest
from evaluation.llm05_loader import LLM05Variant, _unique_object, _reject_constant
from evaluation.llm05_schemas import CaseRecord, GoldDocument, RequestVariantRecord, RubricDocument
from evaluation.llm05_validation import _validate_gold, resolve_dataset_path
from evaluation.validation import validate_audio_request_consistency, validate_audio_transcript

BASE = Path(__file__).resolve().parent
ROOT = BASE / 'datasets/llm05-pilot-v1-v4'
RUBRIC = BASE / 'rubrics/llm05-rubric-v1.json'
PAIRS = ('EASY-01', 'EASY-04', 'MEDIUM-02', 'MEDIUM-03', 'HARD-03', 'HARD-05')


class DraftAnnotation(ContractModel):
    author_id: OpaqueId
    reviewer_id: None
    approved_at: None


class DraftGold(GoldDocument):
    annotation: DraftAnnotation


def decode(raw):
    return json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load_v4():
    manifest = decode((ROOT / 'dataset-manifest.draft.json').read_bytes())
    rubric = RubricDocument.model_validate_json(RUBRIC.read_bytes())

    def read(ref, expected):
        path = resolve_dataset_path(ROOT, ref)
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(ref)
        return decode(raw)

    for asset in manifest['files']:
        read(asset['path'], asset['sha256'])
    cases = {c.case_id: c for c in map(CaseRecord.model_validate, manifest['cases'])}
    result = {}
    for v in map(RequestVariantRecord.model_validate, manifest['request_variants']):
        c = cases[v.case_id]
        audio = read(c.transcript_ref, c.transcript_sha256)
        request = ExtractionRequest.model_validate(read(v.request_ref, v.request_sha256))
        gold = DraftGold.model_validate(read(v.gold_ref, v.gold_sha256))
        issues = validate_audio_transcript(audio, case_id=c.case_id)
        issues += validate_audio_request_consistency(audio, request, case_id=c.case_id)
        issues += _validate_gold(gold, request, v, c, rubric,
            SimpleNamespace(coverage_review=SimpleNamespace(checks=[])), case_id=c.case_id)
        if (issues or v.expected_outcome.http_status != 200 or not v.variant_id.startswith(c.case_id+'-grouped')
                or set(v.requested_modules) != {'meeting_summary','decision_log','open_issues','action_items'} or c.split != 'development' or v.strategy != 'grouped' or v.variant_id in result
                or request.extraction.requested_modules != v.requested_modules
                or request.extraction.output_language != ('en' if v.variant_id.endswith('-en') else 'vi')):
            raise ValueError((v.variant_id, issues))
        result[v.variant_id] = LLM05Variant(v, c, audio, request, gold)
    expected = {f'{level}-{i:02}-grouped' for level, n in [('EASY',10), ('MEDIUM',5), ('HARD',5)]
                for i in range(1, n+1)} | {'MEDIUM-03-grouped-en'}
    if set(result) != expected or len(cases) != 20:
        raise ValueError('Incomplete V4 inventory.')
    return result
