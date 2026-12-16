import asyncio
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from evaluation.four_module_runner import (Authorization,
    fingerprint, live_preflight, plan, restore, run, runtime_identity)
from evaluation.four_module_runtime import MODEL, STAGES, prepare


def authorization(freeze, **changes):
    return Authorization(**(dict(authorization_id=uuid4().hex, authorized_by='unit-test',
        authorized_at=datetime.now(timezone.utc), phase=freeze['phase'],
        planned_variant_ids=freeze['planned_variant_ids'], runtime_sha256=fingerprint(freeze['runtime']),
        plan_sha256=fingerprint(freeze), max_cases=30, max_generations=75, spend_limit_usd=100,
        stage_bound_usd=1, account_limit_confirmed=True, hard_cap_enforced_by_runner=False,
        scripted_only=True) | changes))


def result(payload, cost=0.1):
    return dict(model_id=MODEL, content=json.dumps(payload), finish_reason='stop', actual_cost_usd=cost)


def verdict(ids):
    return result(dict(checks=[dict(claim_id=i,status='supported',reason=None,
        reference_kind='unknown' if i.endswith('raw_due_expression') else None,
        temporal_orientation='unknown' if i.endswith('raw_due_expression') else None)
        for i in ids],relationships=[]))


A = dict(decision_log=[],action_items=[],open_issues=[])
B = dict(meeting_summary=dict(overview='summary',source_segment_ids=['SEG-0001'],key_topics=[]))
V = verdict(['summary.overview','actions.absence','decisions.absence','issues.absence'])


@pytest.mark.parametrize('phase,script', [('smoke',[result(A),result(B),V]),('combined',[result(A|B),V])])
def test_execute(tmp_path, phase, script):
    freeze,jobs = plan(phase)
    auth = authorization(freeze,max_cases=1)
    scripts = {name:script for name in jobs}
    folder = asyncio.run(run(tmp_path,freeze,jobs,auth,scripts))
    _, records = restore(folder)
    first = next(iter(records.values()))
    assert first['outcome']=='completed', first['error']
    assert first['trace']['claim_inventory'] and len(first['calls'])==len(script)
    with pytest.raises(FileExistsError):
        asyncio.run(run(tmp_path/'other',freeze,jobs,auth,scripts))
    path = folder/(next(iter(jobs))+'.json')
    path.write_text('{}')
    with pytest.raises(ValueError):
        restore(folder)


def test_combined_invalid_json_has_sanitized_trace(tmp_path):
    freeze, jobs = plan('combined')
    name = next(iter(jobs))
    scripts = {key: [result({}) | {'content': '{"private-key":'}] for key in jobs}
    folder = asyncio.run(run(tmp_path, freeze, jobs, authorization(freeze, max_cases=1), scripts))
    _, records = restore(folder)
    diagnostic = records[name]['trace']['candidate_parse_diagnostic']
    assert diagnostic == {'stage': 'combined_extraction', 'category': 'invalid_json', 'fields': []}
    assert records[name]['calls'][0]['candidate_parse_diagnostic'] == diagnostic
    assert 'private-key' not in json.dumps(records[name]['trace'])


def test_frozen_evaluation_deadlines():
    from evaluation.four_module_runner import Ledger
    from evaluation.four_module_runtime import Script
    from time import monotonic
    freeze, jobs = plan('smoke')
    effective = freeze['runtime']['effective_configuration']
    assert (effective['provider_timeout_seconds'], effective['request_timeout_seconds'],
            effective['client_timeout_seconds']) == (120, 420, 450)
    script = Script(Ledger(authorization(freeze), freeze), next(iter(jobs)), STAGES['grouped'])
    assert 419 < script.deadline - monotonic() <= 420


def test_absolute_request_deadline_cancels_inflight_execution(tmp_path, monkeypatch):
    from time import monotonic
    from evaluation.four_module_runtime import Script
    original = Script.__init__
    def short_deadline(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.deadline = monotonic() + 0.2
    cancelled = []
    async def slow(*_args):
        try:
            await asyncio.sleep(5)
        finally:
            cancelled.append(True)
    monkeypatch.setattr(Script, '__init__', short_deadline)
    monkeypatch.setattr('evaluation.four_module_runner.execute', slow)
    freeze, jobs = plan('smoke')
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, authorization(freeze),
        {name: [] for name in jobs}, replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    first = next(iter(records.values()))
    assert first['outcome'] == 'failed' and first['error'] == 'TimeoutError'
    assert cancelled == [True]


def test_continuation_covers_all_variants_without_retry_or_replay(tmp_path):
    freeze, jobs = plan('paired')
    names = list(jobs)
    def scripts_for(selected):
        return {name: ([result(A | B), V] if name.endswith('-combined') else [result(A), result(B), V])
                for name in selected}
    scripts = scripts_for(jobs)
    scripts[names[0]] = []
    replay = tmp_path/'replay'
    first = asyncio.run(run(tmp_path/'results', freeze, jobs,
        authorization(freeze, max_cases=1), scripts, replay_dir=replay))
    _, first_records = restore(first)
    assert first_records[names[0]]['outcome'] == 'failed'
    assert first_records[names[0]]['calls'][0]['actual_cost_usd'] is None
    assert all(first_records[name]['outcome'] == 'not_attempted' for name in names[1:])

    second_freeze, second_jobs = plan('paired', resume_from=first)
    assert list(second_jobs) == names[1:]
    second = asyncio.run(run(tmp_path/'results', second_freeze, second_jobs,
        authorization(second_freeze, max_cases=1), scripts_for(second_jobs), replay_dir=replay))
    _, second_records = restore(second)
    assert second_records[names[0]] == first_records[names[0]]
    assert second_records[names[1]]['outcome'] == 'completed'
    with pytest.raises(FileExistsError):
        asyncio.run(run(tmp_path/'results', second_freeze, second_jobs,
            authorization(second_freeze), scripts_for(second_jobs), replay_dir=replay))
    from shutil import copytree
    copied = copytree(first, tmp_path/'copied-parent')
    index_path = copied/'index.json'
    index_path.write_text(json.dumps(json.loads(index_path.read_text()), separators=(',', ':')))
    copied_freeze, copied_jobs = plan('paired', resume_from=copied)
    with pytest.raises(FileExistsError):
        asyncio.run(run(tmp_path/'results', copied_freeze, copied_jobs,
            authorization(copied_freeze), scripts_for(copied_jobs), replay_dir=replay))

    third_freeze, third_jobs = plan('paired', resume_from=second)
    assert list(third_jobs) == names[2:]
    third = asyncio.run(run(tmp_path/'results', third_freeze, third_jobs,
        authorization(third_freeze), scripts_for(third_jobs), replay_dir=replay))
    combined_jobs, records = restore(third)
    assert list(combined_jobs) == names and records[names[0]] == first_records[names[0]]
    assert records[names[1]] == second_records[names[1]]
    assert all(records[name]['outcome'] == 'completed' for name in names[1:])
    from evaluation.four_module_scoring import report
    aggregate = report(combined_jobs, records, {})
    grouped = aggregate['results']['grouped']['operational']
    assert grouped['planned'] == grouped['attempted'] == 21
    assert grouped['outcomes']['failed'] == 1 and grouped['unknown_charges'] == 1
    assert grouped['actual_cost_usd'] is None
    with pytest.raises(ValueError, match='No unattempted'):
        plan('paired', resume_from=third)


def test_continuation_rejects_runtime_drift_and_parent_tampering(tmp_path):
    freeze, jobs = plan('probes')
    first = asyncio.run(run(tmp_path/'results', freeze, jobs,
        authorization(freeze, max_cases=1), {name: [] for name in jobs}, replay_dir=tmp_path/'replay'))
    changed = json.loads(json.dumps(freeze['runtime']))
    changed['effective_configuration']['request_timeout_seconds'] += 1
    with pytest.raises(ValueError, match='same phase, runtime'):
        plan('probes', changed, resume_from=first)
    changed = json.loads(json.dumps(freeze['runtime']))
    changed['effective_configuration']['request_timeout_seconds'] = float(
        changed['effective_configuration']['request_timeout_seconds'])
    assert changed == freeze['runtime'] and fingerprint(changed) != fingerprint(freeze['runtime'])
    with pytest.raises(ValueError, match='same phase, runtime'):
        plan('probes', changed, resume_from=first)
    next_freeze, next_jobs = plan('probes', resume_from=first)
    index_path = first/'index.json'
    index = json.loads(index_path.read_text())
    index['plan_sha256'] = '0' * 64
    index_path.write_text(json.dumps(index))
    with pytest.raises(ValueError):
        asyncio.run(run(tmp_path/'results', next_freeze, next_jobs,
            authorization(next_freeze), {name: [] for name in next_jobs}, replay_dir=tmp_path/'replay'))


@pytest.mark.parametrize('limit,cost,calls', [(2,0,0),(3,None,1),(3,1,1)])
def test_stop(tmp_path,limit,cost,calls):
    freeze,jobs = plan('smoke')
    auth = authorization(freeze,max_generations=limit,spend_limit_usd=1)
    folder = asyncio.run(run(tmp_path,freeze,jobs,auth,{next(iter(jobs)):[result(A,cost)]}))
    _, records = restore(folder)
    row = next(iter(records.values()))
    assert len(row['calls'])==calls and row['response'] is None
    assert row['outcome']==('authorization_stopped' if calls else 'not_attempted')


def test_probes(tmp_path):
    freeze,jobs = plan('probes')
    scripts = {name:[verdict(labels)] for name,(_,_,(labels,_)) in jobs.items()}
    folder = asyncio.run(run(tmp_path,freeze,jobs,authorization(freeze),scripts))
    _, records = restore(folder)
    for row in records.values():
        assert len(row['calls'])==1 and row['response'] is None
        assert row['trace']['verdicts']
        assert row['outcome']=='completed',row['error']


def test_pairs_and_strict_root():
    from evaluation.four_module_data import PAIRS
    freeze,jobs = plan('paired')
    assert len(jobs)==27 and freeze['planned_generations']==75
    assert {name for name in jobs if name.endswith('-combined')} == {case+'-combined' for case in PAIRS}
    request = jobs[PAIRS[0]+'-combined'][0]
    for case in PAIRS:
        assert jobs[case+'-combined'][0] == jobs[case+'-grouped'][0]
        assert jobs[case+'-combined'][2] == jobs[case+'-grouped'][2]
    for raw in (json.dumps(A),json.dumps(A|B|{'extra':None}), '{"open_issues":[],'+json.dumps(A|B)[1:]):
        with pytest.raises(ValueError):
            prepare(request,raw)


def test_failure_denominators_and_partition():
    from evaluation.four_module_scoring import matches, quality, scores
    _, jobs = plan('smoke')
    c = quality(next(iter(jobs.values())),{'response':None},None)
    assert c['action_items.fn']==2 and c['fact.total']==4 and c['null.total']>0
    assert c['mandatory_joint.total']==2 and scores(c)['macro.f1']==0
    pair = dict(prediction_id='ACT-001',gold_id='ACT-01')
    review = dict(pairs=[pair],unmatched_prediction_ids=['ACT-002'],unmatched_gold_ids=[],rationale='test')
    assert matches(review,['ACT-001','ACT-002'],['ACT-01'])=={'ACT-01':'ACT-001'}
    for bad in ([pair,pair],[dict(pair,prediction_id='DEC-001')]):
        with pytest.raises(ValueError):
            matches(dict(review,pairs=bad),['ACT-001','ACT-002'],['ACT-01'])


def test_offline_review_and_rescore(tmp_path):
    from evaluation.four_module_scoring import templates,report
    freeze,jobs = plan('combined')
    folder = asyncio.run(run(tmp_path,freeze,jobs,authorization(freeze,max_cases=1),
                             {name:[result(A|B),V] for name in jobs}))
    jobs,records = restore(folder)
    reviews = templates(jobs,records)
    name = next(iter(jobs))
    assert report(jobs,records,reviews)['pending_review']==[name]
    r = reviews[name]
    r.update(safety_reviewed=True,reviewer_id='synthetic-test',reviewed_at='2026-12-01T00:00:00Z',rationale='fixture')
    for unit in r['grounding_reviews'].values():
        unit.update(assessment='unsupported',rationale='test')
    for group in ('qualifiers','forbidden'):
        for key in r[group]:
            r[group][key] = False
    sr = r['summary_review']
    sr.update(faithfulness_score=1,faithfulness_rationale='test')
    for item in [*sr['fact_reviews'].values(),*sr['topic_reviews'].values()]:
        item.update(assessment='missing',rationale='test')
    for module,m in r['matching'].items():
        m.update(reviewer_id=r['reviewer_id'],unmatched_gold_ids=[g['gold_id'] for g in jobs[name][2]['modules'][module]], rationale='test')
        r['absence_reviews'][module].update(assessment='false_absence',rationale='test')
    for f in r['field_reviews'].values():
        f.update(assessment='missing',rationale='test')
    for t in r['temporal_reviews'].values():
        t.update(selected_alternative_index=0,selection_basis='missing_prediction_default',rationale='test',components=dict(raw_span='missing',evidence='missing'))
    scored = report(jobs,records,reviews)
    assert scored==report(*restore(folder),reviews)
    assert scored['results'][name]['counts']['false_absence']==3
    del r['grounding_reviews']['published.summary.overview']
    with pytest.raises(ValueError):
        report(jobs,records,reviews)


def test_authorization_identity(tmp_path):
    freeze,jobs = plan('smoke')
    for change in [dict(runtime_sha256='x'),dict(phase='combined'),dict(account_limit_confirmed=False)]:
        with pytest.raises(ValueError):
            asyncio.run(run(tmp_path,freeze,jobs,authorization(freeze,**change),{}))
    assert not list(tmp_path.iterdir())


def test_restore_historical_scripted_freeze_without_mode_fields(tmp_path):
    from evaluation.four_module_data import digest
    freeze, jobs = plan('smoke')
    auth = authorization(freeze)
    folder = asyncio.run(run(tmp_path, freeze, jobs, auth,
        {next(iter(jobs)): [result(A), result(B), V]}))
    old_freeze = json.loads((folder/'freeze.json').read_text())
    old_freeze.pop('execution_mode')
    old_freeze.pop('capability_attestation_sha256')
    (folder/'freeze.json').write_text(json.dumps(old_freeze))
    saved_auth = json.loads((folder/'authorization.json').read_text())
    saved_auth['plan_sha256'] = fingerprint(old_freeze)
    for field in ('execution_mode', 'capability_attestation_sha256', 'capability_evidence_sha256',
                  'privacy_evidence_ref', 'account_evidence_ref', 'account_limit_remaining_usd',
                  'billing_scope_confirmed', 'live_policy_approval_ref'):
        saved_auth.pop(field, None)
    (folder/'authorization.json').write_text(json.dumps(saved_auth))
    index = json.loads((folder/'index.json').read_text())
    index['plan_sha256'] = fingerprint(old_freeze)
    index['authorization_sha256'] = digest(folder/'authorization.json')
    index.pop('capability_attestation_sha256', None)
    (folder/'index.json').write_text(json.dumps(index))
    _, records = restore(folder)
    assert next(iter(records.values()))['outcome'] == 'completed'


def test_malformed_and_unknown_timeout(tmp_path):
    freeze,jobs = plan('combined')
    for key,script in [('timeout',[]),('invalid',[result(A)])]:
        folder = asyncio.run(run(tmp_path,freeze,jobs,authorization(freeze,max_cases=1),
                                 {name:script for name in jobs}))
        _,records = restore(folder)
        first = next(iter(records.values()))
        call, = first['calls']
        assert not call['stage_completed'] and first['outcome']=='failed'
        assert call['transport_completed']==(key=='invalid')
        if key=='timeout':
            assert call['actual_cost_usd'] is None


def test_probe_misses_and_negative_edges():
    from evaluation.four_module_probes import probes,probe_counts
    _,_,labels,relations = probes()['VP-04']
    c = probe_counts(labels,relations,dict(relationships=[dict(kind='duplicate',
        left_claim_id='actions[0].task',right_claim_id='actions[2].task')]),{})
    assert c['duplicate_fp']==c['duplicate_fn']==1 and c['covered']==0


def test_temporal_joint_requires_one_coherent_alternative():
    from collections import Counter
    from evaluation.four_module_scoring import temporal
    _,jobs = plan('smoke')
    request,_,gold = next(iter(jobs.values()))
    target = gold['modules']['action_items'][0]
    prediction = dict(id='ACT-001',source_segment_ids=['SEG-0005'],raw_due_expression='thứ Sáu này',
        due_date_resolution=dict(status='exact_date',resolved_date='2026-11-20',needs_review=False,
                                 source_segment_ids=['SEG-0005']))
    review = dict(prediction_id='ACT-001',selected_alternative_index=0,selection_basis='admissible_raw',
                  rationale='synthetic',components=dict(raw_span='correct',evidence='correct'))
    c = Counter()
    temporal(c,request,target,prediction,review)
    assert c['mandatory_joint.correct']==1
    prediction['due_date_resolution']['resolved_date']='2026-11-21'
    temporal(c,request,target,prediction,review)
    assert c['mandatory_joint.correct']==1 and c['mandatory_joint.total']==2
    with pytest.raises(ValueError):
        temporal(c,request,target,prediction,dict(review,selected_alternative_index=1))


def test_no_probe_or_combined_gold_in_prompts():
    from app.prompts.grouped_evidence_renderer import _make_request
    from app.prompts.registry import PromptRegistry
    from app.services.grouped_execution_models import EvaluationOrigin
    from evaluation.four_module_runtime import combined_prompt
    _,jobs = plan('probes')
    for request,candidate,_ in jobs.values():
        origin = EvaluationOrigin(prepare(request,json.dumps(candidate)),fingerprint(candidate),())
        prompt = _make_request(origin,PromptRegistry().get_grouped_evidence('evidence-v1.5'),12288)
        for p in (prompt,combined_prompt(request)):
            text = p.model_dump_json()
            assert request.transcript.segments[0].text in text
            assert all(key not in text for key in ('expected_status','gold_id','expected_relationships',
                                                   'coverage_tags','expected_publication','reviewer_id'))


def test_budget_and_output_boundaries():
    from evaluation.four_module_runner import external, BASE
    freeze,_ = plan('smoke')
    for invalid in (float('nan'),float('inf'),-1):
        with pytest.raises(ValueError):
            authorization(freeze,spend_limit_usd=invalid)
    with pytest.raises(ValueError):
        external(BASE/'results')


def test_verified_rejection_is_not_transport_failure(tmp_path):
    from evaluation.four_module_probes import expected_claims
    from evaluation.four_module_scoring import report
    freeze,jobs = plan('probes')
    scripts = {}
    for name,(_,_,(labels,relations)) in jobs.items():
        claims = expected_claims(name,labels)
        checks = [dict(claim_id=k,status=v['expected_status'],reason=(v['accepted_reasons'] or [None])[0],
                       reference_kind=v['reference_kind'],temporal_orientation=v['temporal_orientation'])
                  for k,v in claims.items()]
        edges = [dict(kind=k,left_claim_id=a,right_claim_id=b) for k,a,b,present in relations if present]
        scripts[name] = [result(dict(checks=checks,relationships=edges))]
    folder = asyncio.run(run(tmp_path,freeze,jobs,authorization(freeze),scripts))
    jobs,records = restore(folder)
    for name,row in records.items():
        assert row['trace']['publication']==('publishable' if name=='VP-04' else 'rejected')
    scored = report(jobs,records,{})
    assert scored['results']['probe']['counts']['covered']==38
    assert scored['results']['probe']['counts']['duplicate_tp']==1
    assert scored['pending_review']==list(jobs)


def test_cli_partial_phase(tmp_path,monkeypatch,capsys):
    from evaluation.four_module_runner import main
    def cli(*args):
        monkeypatch.setattr('sys.argv',['runner',*map(str,args)])
        main()
        return capsys.readouterr().out
    freeze = json.loads(cli('preflight','paired'))['freeze']
    auth = authorization(freeze,max_generations=2,max_cases=1)
    auth_path = tmp_path/'auth.json'
    scripts = tmp_path/'scripts.json'
    auth_path.write_text(auth.model_dump_json())
    scripts.write_text(json.dumps({name:[] for name in freeze['planned_variant_ids']}))
    folder = cli('run','paired',tmp_path,auth_path,scripts).strip()
    template = tmp_path/'template.json'
    cli('prepare-review',folder,template)
    for cmd in ('score','report'):
        output = tmp_path/(cmd+'.json')
        cli(cmd,folder,template,output)
        data = json.loads(output.read_text())
        assert data['incomplete'] and not data['acceptance_enabled']
        assert data['results']['grouped']['metrics'] is None
        assert data['results']['grouped']['operational']['outcomes']=={'not_attempted':21}
        assert data['results']['combined']['operational']['outcomes']=={'not_attempted':6}
    assert (tmp_path/'score.json').read_bytes()==(tmp_path/'report.json').read_bytes()


def test_paired_membership_latency_and_overlap():
    from evaluation.four_module_scoring import report
    from evaluation.four_module_data import PAIRS
    _, jobs = plan('paired')
    assert 'MEDIUM-03-grouped-en' in jobs
    records = {name: dict(entry=dict(strategy='combined' if name.endswith('-combined') else 'grouped'),
                          outcome='completed', response=None, trace={}, error=None, calls=[],
                          seconds=2 if name.endswith('-combined') else 1) for name in jobs}
    result = report(jobs, records, {})
    assert result['results']['grouped']['operational']['planned'] == 21
    assert result['results']['grouped/paired']['operational']['planned'] == 6
    assert result['results']['combined/paired']['operational']['planned'] == 6
    assert result['results']['grouped/english_variant']['operational']['planned'] == 1
    assert result['results']['grouped/risk/overlap']['operational']['planned'] == 2
    assert all(
        any(a.speaker_id is not None and b.speaker_id is not None and a.speaker_id != b.speaker_id
            and a.start < b.end and b.start < a.end
            for i, a in enumerate(jobs[name][0].transcript.segments)
            for b in jobs[name][0].transcript.segments[i+1:])
        for name in ('HARD-04-grouped', 'HARD-05-grouped'))
    assert result['combined_minus_grouped']['paired']['latency_mean'] == 1
    assert result['combined_minus_grouped']['paired']['latency_p50'] == 1
    assert result['combined_minus_grouped']['paired']['latency_p95'] == 1
    records[PAIRS[0]+'-grouped']['seconds'] = None
    assert report(jobs, records, {})['combined_minus_grouped']['paired']['latency_mean'] is None


def test_curated_relationships_and_suppressed_candidates():
    from evaluation.four_module_scoring import relationship_counts, scores
    gold = dict(modules=dict(meeting_summary=dict(key_topics=[]), action_items=[dict(gold_id='A'),dict(gold_id='B')],
                             decision_log=[], open_issues=[]), expected_relationships=[
        dict(kind='duplicate',left_id='A',right_id='B',expected_present=True),
        dict(kind='conflict',left_id='A',right_id='B',expected_present=False)])
    trace = dict(claim_inventory=[dict(claim_id='actions[0].task',module='action_items'),
                                  dict(claim_id='actions[1].task',module='action_items')],
                 relationships=[dict(kind='duplicate',left_claim_id='actions[0].task',right_claim_id='actions[1].task'),
                                dict(kind='conflict',left_claim_id='actions[0].task',right_claim_id='actions[1].task')])
    review = dict(candidate_gold_mappings={'actions[0].task':dict(gold_id='A',rationale='reviewed'),
                                           'actions[1].task':dict(gold_id='B',rationale='suppressed')},
                  relationship_reviews={kind+'|actions[0].task|actions[1].task':dict(assessment=True)
                                        for kind in ('duplicate','conflict')})
    counts = relationship_counts(gold,trace,review)
    assert counts['duplicate_tp'] == 1 and counts['conflict_fp'] == 1
    assert scores(counts)['duplicate.recall'] == 1
    assert scores(counts)['relationship.precision'] == 0.5
    assert scores(counts)['relationship.recall'] == 1
    missing = relationship_counts(gold, dict(trace, relationships=[]), review)
    assert missing['duplicate_fn'] == 1 and scores(missing)['duplicate.recall'] == 0
    trace['relationships'].append(dict(kind='same_temporal_target', left_claim_id='actions[0].task',
                                       right_claim_id='actions[1].task'))
    review['relationship_reviews']['same_temporal_target|actions[0].task|actions[1].task'] = dict(assessment=True)
    counts = relationship_counts(gold,trace,review)
    assert counts['same_temporal_target_outside_supported'] == 1
    assert scores(counts)['same_temporal_target.precision'] == 0
    assert scores(counts)['same_temporal_target.recall'] is None
    assert scores(counts)['relationship.precision'] == 2 / 3
    review['relationship_reviews']['same_temporal_target|actions[0].task|actions[1].task']['assessment'] = False
    counts = relationship_counts(gold,trace,review)
    assert counts['same_temporal_target_fp'] == 1
    review['candidate_gold_mappings']['actions[1].task']['gold_id'] = None
    counts = relationship_counts(gold,trace,review)
    assert counts['duplicate_fn'] == 1 and counts['duplicate_tp'] == 0
    assert counts['duplicate_fp'] == 1 and counts['duplicate_unresolved_mapping'] == 1


def test_relationship_emissions_are_scored_after_failed_publication_without_curated_labels():
    from evaluation.four_module_scoring import report, templates
    freeze, jobs = plan('smoke')
    name = next(iter(jobs))
    request, candidate, gold = jobs[name]
    jobs[name] = (request, candidate, dict(gold, expected_relationships=[]))
    trace = dict(claim_inventory=[dict(claim_id='actions[0].task', module='action_items'),
                                  dict(claim_id='decisions[0].decision', module='decision_log')],
                 verdicts=[dict(claim_id='actions[0].task')],
                 relationships=[dict(kind='duplicate', left_claim_id='actions[0].task',
                                     right_claim_id='decisions[0].decision')])
    records = {name: dict(entry=freeze['entries'][name], outcome='failed', response=None,
                          trace=trace, error='PUBLICATION_FAILED', calls=[], seconds=1)}
    review = templates(jobs, records)[name]
    review.update(reviewer_id='synthetic-reviewer', reviewed_at='2026-12-11T00:00:00Z',
                  rationale='Synthetic failure-path regression.', safety_reviewed=True)
    for mapping in review['candidate_gold_mappings'].values():
        mapping.update(gold_id=None, rationale='Identity unresolved from failed trace.')
    for relationship in review['relationship_reviews'].values():
        relationship.update(assessment=False, rationale='Unsupported emitted relationship.')

    result = report(jobs, records, {name: review})
    counts = result['results'][name]['counts']
    assert result['pending_review'] == []
    assert counts['duplicate_fp'] == 1
    assert counts['duplicate_unresolved_mapping'] == 1
    assert counts['relationship_review_pending'] == 0


def live_settings():
    return Settings(_env_file=None, openrouter_api_key=SecretStr('test-openrouter-key'),
        openrouter_model=MODEL, llm_service_request_timeout_seconds=420,
        llm_service_provider_timeout_seconds=120, openrouter_group_a_max_output_tokens=8192,
        openrouter_group_b_max_output_tokens=8192, openrouter_verifier_max_output_tokens=12288,
        openrouter_temperature=0, openrouter_structured_output_mode='json_object',
        openrouter_require_parameters=True)


def capability_attestation(phase='smoke', planned_variant_ids=None):
    from evaluation.four_module_runner import _metadata_evidence
    metadata = {'data': {'id': MODEL, 'endpoints': [{
        'model_id': MODEL, 'context_length': 100000, 'max_completion_tokens': 20000,
        'supported_parameters': ['response_format', 'temperature', 'max_tokens'],
        'supports_implicit_caching': False,
        'pricing': {'prompt': '0.000001', 'completion': '0.000001'}}]}}
    return _metadata_evidence(json.dumps(metadata), phase, runtime_identity('live', live_settings()))


def live_authorization(freeze, attestation, **changes):
    return Authorization(**(dict(authorization_id=uuid4().hex, authorized_by='synthetic-test',
        authorized_at=datetime.now(timezone.utc), phase=freeze['phase'],
        planned_variant_ids=freeze['planned_variant_ids'], runtime_sha256=fingerprint(freeze['runtime']),
        plan_sha256=fingerprint(freeze), max_cases=1, max_generations=3, spend_limit_usd=10.0,
        stage_bound_usd=0.25, account_limit_confirmed=True, hard_cap_enforced_by_runner=False,
        execution_mode='live', scripted_only=None,
        capability_evidence_sha256=fingerprint(attestation),
        privacy_evidence_ref='synthetic-privacy', account_evidence_ref='synthetic-account',
        account_limit_remaining_usd=10.0, billing_scope_confirmed=True,
        live_policy_approval_ref='synthetic-test-only') | changes))


def mark_live_test_revision_clean(monkeypatch):
    monkeypatch.setattr('evaluation.four_module_runner._git_provenance',
                        lambda **_kwargs: ('a' * 40, True))


def live_http_response(payload, *, cost=0.05, model=MODEL):
    return httpx.Response(200, json=dict(model=model, provider='openrouter-test-route',
        choices=[dict(message=dict(role='assistant', content=payload if isinstance(payload, str) else json.dumps(payload)),
                       finish_reason='stop')],
        usage=dict(prompt_tokens=11, completion_tokens=7, reasoning_tokens=2, cost=cost)))


def test_low_reasoning_changes_fingerprints_and_is_used_for_each_stage(tmp_path, monkeypatch):
    from evaluation.four_module_runner import _metadata_evidence
    mark_live_test_revision_clean(monkeypatch)
    default = live_settings()
    settings = live_settings().model_copy(update={'openrouter_reasoning_effort': 'low'})
    plain = runtime_identity('live', default)
    low = runtime_identity('live', settings)
    assert fingerprint(plain) != fingerprint(low)
    raw = json.loads(capability_attestation()['metadata_raw'])
    with pytest.raises(ValueError, match='required parameters'):
        _metadata_evidence(json.dumps(raw), 'smoke', low)
    raw['data']['endpoints'][0]['supported_parameters'].append('reasoning')
    evidence = _metadata_evidence(json.dumps(raw), 'smoke', low)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings,
                        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    old, _ = plan('smoke', execution_mode='live', settings=default,
                  capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    assert freeze['entries']['EASY-01-grouped']['generation_fingerprint'] != old['entries']['EASY-01-grouped']['generation_fingerprint']
    auth = live_authorization(freeze, evidence)
    replies, requests = iter([A, B, V['content']]), []
    def handler(request):
        requests.append(json.loads(request.content))
        return live_http_response(next(replies))
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    row = records['EASY-01-grouped']
    assert row['outcome'] == 'completed'
    assert len(requests) == 3 and all(req['reasoning'] == {'effort': 'low'} for req in requests)
    assert all(call['reasoning_effort'] == 'low' for call in row['calls'])


def test_live_mocktransport_uses_openrouter_adapter_and_persists_telemetry(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation)
    replies = iter([A, B, V['content']])
    requests = []

    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        assert body['provider'] == {'require_parameters': True, 'allow_fallbacks': False}
        assert body['temperature'] == 0 and body['response_format'] == {'type': 'json_object'}
        assert not any(key in request.content.decode() for key in ('expected_relationships', 'gold_id', 'coverage_tags'))
        return live_http_response(next(replies))

    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    jobs, records = restore(folder)
    row = records['EASY-01-grouped']
    assert row['outcome'] == 'completed', (row['error'], row['calls'], row['trace'])
    assert [call['stage'] for call in row['calls']] == list(STAGES['grouped'])
    assert len(requests) == 3
    for call in row['calls']:
        assert call['model_id'] == MODEL and call['upstream_route'] == 'openrouter-test-route'
        assert call['input_tokens'] == 11 and call['output_tokens'] == 7 and call['reasoning_tokens'] == 2
        assert call['actual_cost_usd'] == 0.05 and call['finish_category'] == 'stop'
        assert call['response_sha256'] and call['provider_seconds'] >= 0
    assert row['response']['processing']['provider'] == 'openrouter'
    assert set(jobs['EASY-01-grouped'][0].extraction.requested_modules) == {
        'meeting_summary', 'decision_log', 'open_issues', 'action_items'}
    freeze_path = folder/'freeze.json'
    saved_freeze = freeze_path.read_text()
    unknown = json.loads(saved_freeze)
    unknown['evidence_version'] = 'unknown-version'
    freeze_path.write_text(json.dumps(unknown))
    with pytest.raises(ValueError, match='Unsupported capability evidence version'):
        restore(folder)
    freeze_path.write_text(saved_freeze)
    evidence_path = folder/'capability-evidence.json'
    evidence_path.write_text('{}')
    with pytest.raises(ValueError):
        restore(folder)


def test_live_combined_mocktransport_runs_all_six_fixed_cases(tmp_path, monkeypatch):
    from evaluation.four_module_data import PAIRS
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    _, planned_jobs = plan('combined', execution_mode='live', settings=settings)
    attestation = capability_attestation('combined', list(planned_jobs))
    sha = fingerprint(attestation)
    freeze, jobs = plan('combined', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation, max_cases=6, max_generations=12)
    requests = []

    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        assert body['provider'] == {'require_parameters': True, 'allow_fallbacks': False}
        return live_http_response(A | B if len(requests) % 2 else V['content'])

    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    assert len(jobs) == 6 and {name.removesuffix('-combined') for name in jobs} == set(PAIRS)
    assert len(requests) == 12
    assert all(row['outcome'] == 'completed' and [c['stage'] for c in row['calls']] ==
               list(STAGES['combined']) for row in records.values())
    assert all(call['model_id'] == MODEL and call['actual_cost_usd'] == 0.05
               for row in records.values() for call in row['calls'])


def test_restore_live_legacy_attestation_without_later_token_fields(tmp_path, monkeypatch):
    from evaluation.four_module_data import digest
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation()
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings,
                        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    auth = live_authorization(freeze, evidence)
    replies = iter([A, B, V['content']])
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(
            lambda request: live_http_response(next(replies))), replay_dir=tmp_path/'replay'))
    fact = {'source_ref': 'legacy-test', 'observation': 'synthetic'}
    old = dict(schema_version='llm05-openrouter-capabilities-v1', attested_by='legacy-test',
        attested_at='2026-01-01T00:00:00Z', phase='smoke', planned_variant_ids=freeze['planned_variant_ids'],
        runtime_sha256=fingerprint(freeze['runtime']), model_id=MODEL, context_window_tokens=100000,
        max_output_tokens=16384, max_generation_cost_bound_usd=0.25,
        **{name: fact for name in ('model_availability', 'context_capacity', 'json_object_mode',
            'provider_routing', 'pricing', 'reasoning_behavior', 'privacy_retention', 'timeout_compatibility')})
    (folder/'capability-attestation.json').write_text(json.dumps(old))
    old_freeze = json.loads((folder/'freeze.json').read_text())
    old_freeze.pop('evidence_version')
    old_freeze.pop('capability_evidence_sha256')
    old_freeze['capability_attestation_sha256'] = fingerprint(old)
    (folder/'freeze.json').write_text(json.dumps(old_freeze))
    old_auth = json.loads((folder/'authorization.json').read_text())
    old_auth['capability_attestation_sha256'] = fingerprint(old)
    old_auth['plan_sha256'] = fingerprint(old_freeze)
    for key in ('capability_evidence_sha256', 'privacy_evidence_ref', 'account_evidence_ref',
                'account_limit_remaining_usd', 'billing_scope_confirmed'):
        old_auth.pop(key, None)
    (folder/'authorization.json').write_text(json.dumps(old_auth))
    index = json.loads((folder/'index.json').read_text())
    index.pop('capability_evidence_sha256')
    index.update(plan_sha256=fingerprint(old_freeze), authorization_sha256=digest(folder/'authorization.json'),
                 capability_attestation_sha256=digest(folder/'capability-attestation.json'))
    (folder/'index.json').write_text(json.dumps(index))
    _, records = restore(folder)
    assert records['EASY-01-grouped']['outcome'] == 'completed'


def test_live_probes_use_openrouter_adapter_for_each_verifier_call(tmp_path, monkeypatch):
    from evaluation.four_module_probes import expected_claims
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    _, planned_jobs = plan('probes', execution_mode='live', settings=settings)
    attestation = capability_attestation('probes', list(planned_jobs))
    sha = fingerprint(attestation)
    freeze, jobs = plan('probes', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation, max_cases=4, max_generations=4)
    variants = iter(jobs)

    def handler(request):
        assert b'expected_status' not in request.content and b'gold_id' not in request.content
        body = json.loads(request.content)
        assert body['provider'] == {'require_parameters': True, 'allow_fallbacks': False}
        variant = next(variants)
        labels, relations = jobs[variant][2]
        claims = expected_claims(variant, labels)
        checks = [dict(claim_id=claim_id, status=claim['expected_status'],
                       reason=(claim['accepted_reasons'] or [None])[0],
                       reference_kind=claim['reference_kind'],
                       temporal_orientation=claim['temporal_orientation'])
                  for claim_id, claim in claims.items()]
        edges = [dict(kind=kind, left_claim_id=left, right_claim_id=right)
                 for kind, left, right, present in relations if present]
        return live_http_response(dict(checks=checks, relationships=edges))

    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    assert len(records) == 4 and all(row['outcome'] == 'completed' for row in records.values()), {
        name: (row['outcome'], row['error']) for name, row in records.items()
    }
    assert all([call['stage'] for call in row['calls']] == list(STAGES['probe'])
               and row['calls'][0]['model_id'] == MODEL for row in records.values())


def test_live_preflight_is_non_generating_and_fails_closed_without_metadata():
    settings = live_settings()
    assert 'Provider metadata evidence is missing.' in live_preflight(settings, None, 'smoke')
    evidence = capability_attestation()
    assert live_preflight(settings, evidence, 'smoke', ['EASY-01-grouped'], evidence['runtime_sha256']) == []
    assert live_preflight(settings, evidence, 'paired', None, evidence['runtime_sha256'])
    assert live_preflight(settings, evidence, 'smoke', None, '0' * 64)
    assert 'test-openrouter-key' not in json.dumps(runtime_identity('live', settings))


def test_metadata_rejects_missing_prices_and_small_capacity():
    from evaluation.four_module_runner import _metadata_evidence
    settings = live_settings()
    runtime = runtime_identity('live', settings)
    endpoint = {'model_id': MODEL, 'context_length': 100000, 'max_completion_tokens': 20000,
                'supported_parameters': ['response_format', 'temperature', 'max_tokens'],
                'supports_implicit_caching': False,
                'pricing': {'prompt': '0.000001', 'completion': '0.000001'}}
    for changes in ({'pricing': {}}, {'context_length': 100}, {'max_completion_tokens': 1},
                    {'supported_parameters': []},
                    {'pricing': {'prompt': '0.1', 'completion': '0.2', 'request': '1'}}):
        data = {'data': {'id': MODEL, 'endpoints': [endpoint | changes]}}
        with pytest.raises(ValueError):
            _metadata_evidence(json.dumps(data), 'smoke', runtime)
    endpoint['pricing']['overrides'] = [{'prompt': '0.000002', 'completion': '0.000003'}]
    evidence = _metadata_evidence(json.dumps({'data': {'id': MODEL, 'endpoints': [endpoint]}}), 'smoke', runtime)
    assert float(evidence['advertised']['max_generation_cost_bound_usd']) == pytest.approx(0.236864)
    endpoint['supports_implicit_caching'] = True
    with pytest.raises(ValueError):
        _metadata_evidence(json.dumps({'data': {'id': MODEL, 'endpoints': [endpoint]}}), 'smoke', runtime)
    endpoint['pricing']['input_cache_read'] = '0.000004'
    evidence = _metadata_evidence(json.dumps({'data': {'id': MODEL, 'endpoints': [endpoint]}}), 'smoke', runtime)
    assert float(evidence['advertised']['max_generation_cost_bound_usd']) == pytest.approx(0.436864)


def test_live_authorization_requires_verified_account_and_privacy(monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation()
    freeze, _ = plan('smoke', execution_mode='live', settings=settings,
                     capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    for changes in (dict(account_evidence_ref=None), dict(privacy_evidence_ref=None),
                    dict(billing_scope_confirmed=False), dict(account_limit_remaining_usd=1.0)):
        with pytest.raises(ValueError):
            live_authorization(freeze, evidence, **changes)


def test_live_cli_preflight_reports_pending_without_calling_provider(monkeypatch, capsys):
    from evaluation.four_module_runner import main
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    monkeypatch.setattr('sys.argv', ['runner', 'preflight', 'smoke', '--mode', 'live'])
    main()
    result = json.loads(capsys.readouterr().out)
    assert not result['prerequisites']['ready']
    assert any('credential' in item.lower() for item in result['prerequisites']['blockers'])
    assert any('authorization' in item.lower() for item in result['prerequisites']['blockers'])


def test_live_continuation_after_unknown_timeout_requires_fresh_authorization(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation('probes')
    freeze, jobs = plan('probes', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    auth = live_authorization(freeze, evidence, max_cases=1, max_generations=1)
    def timeout(request):
        raise httpx.ReadTimeout('timeout', request=request)
    first = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(timeout),
        replay_dir=tmp_path/'replay'))
    _, old = restore(first)
    name = next(iter(jobs))
    assert old[name]['error'] == 'PROVIDER_TIMEOUT' and old[name]['calls'][0]['actual_cost_usd'] is None
    next_freeze, next_jobs = plan('probes', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1', resume_from=first)
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        live_authorization(next_freeze, evidence, account_limit_remaining_usd=None)
    with pytest.raises(ValueError, match='Authorization mismatch'):
        asyncio.run(run(tmp_path/'results', next_freeze, next_jobs, auth, settings=settings,
            capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(timeout),
            replay_dir=tmp_path/'replay'))
    calls = []
    def reply(request):
        calls.append(request)
        return live_http_response('not-json')
    fresh = live_authorization(next_freeze, evidence, max_cases=1, max_generations=1)
    second = asyncio.run(run(tmp_path/'results', next_freeze, next_jobs, fresh, settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(reply),
        replay_dir=tmp_path/'replay'))
    _, combined = restore(second)
    assert combined[name] == old[name] and len(calls) == 1
    assert combined[next(iter(next_jobs))]['outcome'] == 'failed'


def test_live_cli_preflight_rejects_insufficient_first_stage_budget(tmp_path, monkeypatch, capsys):
    from evaluation.four_module_runner import main
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    monkeypatch.setattr('evaluation.four_module_runner.Settings', lambda **kwargs: settings)
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, _ = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation, spend_limit_usd=0.1)
    capability_path, auth_path = tmp_path/'capability.json', tmp_path/'auth.json'
    capability_path.write_text(attestation['metadata_raw'])
    auth_path.write_text(auth.model_dump_json())
    monkeypatch.setattr('sys.argv', ['runner', 'preflight', 'smoke', '--mode', 'live',
        '--model-endpoints', str(capability_path), '--authorization', str(auth_path)])
    main()
    result = json.loads(capsys.readouterr().out)
    assert not result['prerequisites']['ready']
    assert any('Authorization limits' in item for item in result['prerequisites']['blockers'])


@pytest.mark.parametrize(('cost', 'limit', 'expected_calls', 'expected_outcome'), [
    (None, 10.0, 1, 'authorization_stopped'),
    (0.05, 0.1, 0, 'not_attempted'),
])
def test_live_unknown_cost_and_budget_stop_before_next_invocation(
    tmp_path, monkeypatch, cost, limit, expected_calls, expected_outcome
):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation, spend_limit_usd=limit)
    requests = []

    def handler(request):
        requests.append(request)
        return live_http_response(A, cost=cost)

    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    row = records['EASY-01-grouped']
    assert len(row['calls']) == expected_calls == len(requests)
    assert row['outcome'] == expected_outcome
    if cost is None and expected_calls:
        assert row['calls'][0]['actual_cost_usd'] is None
        assert row['response'] is None and row['outcome'] == 'authorization_stopped'


def test_live_reserves_the_full_stage_generation_allowance_before_call(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation, max_generations=2)
    requests = []
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation,
        transport_factory=lambda: httpx.MockTransport(lambda request: requests.append(request)),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    row = records['EASY-01-grouped']
    assert row['outcome'] == 'not_attempted' and row['calls'] == [] and requests == []


def test_live_authorization_replay_is_blocked_across_output_roots(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation)
    requests = []

    def handler(request):
        requests.append(request)
        return live_http_response(A if len(requests) == 1 else B if len(requests) == 2 else V['content'])

    run_kwargs = dict(settings=settings, capability_evidence=attestation,
        transport_factory=lambda: httpx.MockTransport(handler), replay_dir=tmp_path/'replay')
    asyncio.run(run(tmp_path/'first', freeze, jobs, auth, **run_kwargs))
    with pytest.raises(FileExistsError):
        asyncio.run(run(tmp_path/'second', freeze, jobs, auth, **run_kwargs))
    assert len(requests) == 3


def test_live_phase_mismatch_blocks_provider_calls(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation, phase='paired')
    requests = []
    with pytest.raises(ValueError, match='match'):
        asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
            capability_evidence=attestation,
            transport_factory=lambda: httpx.MockTransport(lambda request: requests.append(request)),
            replay_dir=tmp_path/'replay'))
    assert requests == []


def test_live_failed_stage_is_persisted_without_retry(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation)
    requests = []

    def handler(request):
        requests.append(request)
        return live_http_response('not-json')

    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    row = records['EASY-01-grouped']
    assert row['outcome'] == 'failed' and row['response'] is None and len(requests) == 1
    call, = row['calls']
    assert call['stage'] == 'group_a' and call['transport_completed']
    assert call['actual_cost_usd'] == 0.05 and not call['stage_completed']


@pytest.mark.parametrize(('phase', 'prefix', 'failed_stage'), [
    ('grouped', [], 'group_a'),
    ('grouped', [A], 'group_b'),
    ('grouped', [A, B], 'verification'),
    ('combined', [], 'combined_extraction'),
    ('combined', [A | B], 'verification'),
    ('probes', [], 'verification'),
])
def test_live_truncation_isolated_to_case(tmp_path, monkeypatch, phase, prefix, failed_stage):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation(phase)
    freeze, jobs = plan(phase, execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    auth = live_authorization(freeze, evidence, max_cases=2, max_generations=6)
    calls = []
    def handler(request):
        calls.append(request)
        index = len(calls) - 1
        if index < len(prefix):
            return live_http_response(prefix[index])
        if index == len(prefix):
            response = json.loads(live_http_response('ignored', cost=0.05).content)
            response['choices'][0]['finish_reason'] = 'length'
            return httpx.Response(200, json=response)
        return live_http_response('not-json')
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    first, second = list(records.values())[:2]
    assert first['outcome'] == 'failed' and first['error'] == 'PROVIDER_FAILURE' and first['response'] is None
    assert first['calls'][-1]['stage'] == failed_stage
    assert first['calls'][-1]['actual_cost_usd'] == 0.05
    assert first['calls'][-1]['finish_category'] == 'length'
    assert second['outcome'] == 'failed' and len(second['calls']) == 1
    assert len(calls) == len(prefix) + 2


@pytest.mark.parametrize(('cost', 'model', 'spend_limit', 'max_generations'), [
    (None, MODEL, 10, 6), (0.30, MODEL, 10, 6), (0.05, 'other/model', 10, 6),
    (0.05, MODEL, 0.27, 6), (0.05, MODEL, 10, 3),
])
def test_truncation_does_not_bypass_live_guards(tmp_path, monkeypatch, cost, model, spend_limit, max_generations):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation('grouped')
    freeze, jobs = plan('grouped', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    auth = live_authorization(freeze, evidence, max_cases=2, max_generations=max_generations,
                              spend_limit_usd=spend_limit)
    calls = []
    def handler(request):
        calls.append(request)
        response = json.loads(live_http_response('ignored', cost=cost, model=model).content)
        response['choices'][0]['finish_reason'] = 'length'
        return httpx.Response(200, json=response)
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    first, second = list(records.values())[:2]
    assert first['response'] is None and first['outcome'] in ('failed', 'authorization_stopped')
    if model == MODEL:
        assert first['outcome'] == 'failed'
    assert len(first['calls']) == 1 and first['calls'][0]['actual_cost_usd'] == cost
    assert second['outcome'] == 'not_attempted' and len(calls) == 1


@pytest.mark.parametrize('phase', ['grouped', 'combined', 'probes'])
def test_scripted_truncation_continues_without_retry(tmp_path, phase):
    freeze, jobs = plan(phase)
    names = list(jobs)
    scripts = {name: [] for name in names}
    scripts[names[0]] = [result({}) | {'finish_reason': 'length'}]
    scripts[names[1]] = [result({}) | {'content': 'not-json'}]
    folder = asyncio.run(run(tmp_path, freeze, jobs,
        authorization(freeze, max_cases=2, max_generations=6), scripts))
    _, records = restore(folder)
    assert records[names[0]]['outcome'] == 'failed' and records[names[0]]['response'] is None
    assert records[names[0]]['calls'][0]['provider_truncated'] is True
    assert records[names[1]]['outcome'] == 'failed' and len(records[names[1]]['calls']) == 1


def test_length_in_provider_error_envelope_does_not_enable_continuation(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation('probes')
    freeze, jobs = plan('probes', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    calls = []
    def handler(request):
        calls.append(request)
        response = json.loads(live_http_response('ignored').content)
        response['choices'][0]['finish_reason'] = 'length'
        response['error'] = {'message': 'failure'}
        return httpx.Response(200, json=response)
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs,
        live_authorization(freeze, evidence, max_cases=2, max_generations=2), settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    first, second = list(records.values())[:2]
    assert first['outcome'] == 'failed' and first['error'] == 'PROVIDER_FAILURE'
    assert first['calls'][0].get('provider_truncated') is not True
    assert second['outcome'] == 'not_attempted' and len(calls) == 1


def test_truncation_without_http_completion_stops_phase(tmp_path, monkeypatch):
    from app.providers.errors import ProviderTruncatedResponseError
    from app.providers.models import ProviderObservations
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation('probes')
    freeze, jobs = plan('probes', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    calls = []
    def handler(request):
        calls.append(request)
        raise ProviderTruncatedResponseError(observations=ProviderObservations(
            returned_model_id=MODEL, actual_cost_usd=0.05, finish_category='length'))
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs,
        live_authorization(freeze, evidence, max_cases=2, max_generations=2), settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    first, second = list(records.values())[:2]
    assert first['outcome'] == 'failed' and first['calls'][0]['http_status'] is None
    assert second['outcome'] == 'not_attempted' and len(calls) == 1


def test_configuration_drift_after_truncation_stops_phase(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation('probes')
    freeze, jobs = plan('probes', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    calls = []
    def handler(request):
        calls.append(request)
        settings.openrouter_verifier_max_output_tokens = 10000
        response = json.loads(live_http_response('ignored').content)
        response['choices'][0]['finish_reason'] = 'length'
        return httpx.Response(200, json=response)
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs,
        live_authorization(freeze, evidence, max_cases=2, max_generations=2), settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    first, second = list(records.values())[:2]
    assert first['outcome'] == 'failed' and first['error'] == 'PROVIDER_FAILURE'
    assert second['outcome'] == 'not_attempted' and len(calls) == 1


def test_unexpected_execution_error_stops_phase(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation('combined')
    freeze, jobs = plan('combined', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    calls = []
    def handler(request):
        calls.append(request)
        return live_http_response(A | B)
    def fail(*_args):
        raise RuntimeError('internal failure')
    monkeypatch.setattr('evaluation.four_module_runtime.prepare', fail)
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs,
        live_authorization(freeze, evidence, max_cases=2, max_generations=4), settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    first, second = list(records.values())[:2]
    assert first['outcome'] == 'failed' and first['error'] == 'RuntimeError'
    assert second['outcome'] == 'not_attempted' and len(calls) == 1


def test_truncated_probe_can_be_followed_by_completed_probe(tmp_path, monkeypatch):
    from evaluation.four_module_probes import expected_claims
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation('probes')
    freeze, jobs = plan('probes', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    names = list(jobs)
    labels, relations = jobs[names[1]][2]
    claims = expected_claims(names[1], labels)
    checks = [dict(claim_id=key, status=value['expected_status'],
                   reason=(value['accepted_reasons'] or [None])[0],
                   reference_kind=value['reference_kind'], temporal_orientation=value['temporal_orientation'])
              for key, value in claims.items()]
    edges = [dict(kind=kind, left_claim_id=left, right_claim_id=right)
             for kind, left, right, present in relations if present]
    calls = []
    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            response = json.loads(live_http_response('ignored').content)
            response['choices'][0]['finish_reason'] = 'length'
            return httpx.Response(200, json=response)
        return live_http_response(dict(checks=checks, relationships=edges))
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs,
        live_authorization(freeze, evidence, max_cases=2, max_generations=2), settings=settings,
        capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    assert records[names[0]]['outcome'] == 'failed' and records[names[0]]['response'] is None
    assert records[names[1]]['outcome'] == 'completed' and len(calls) == 2


@pytest.mark.parametrize('violation_stage', [1, 3])
def test_live_cost_bound_violation_stops_future_calls_and_is_recorded(tmp_path, monkeypatch, violation_stage):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation)
    replies = iter([A, B, V['content']])
    calls = []

    def handler(request):
        calls.append(request)
        return live_http_response(next(replies), cost=0.30 if len(calls) == violation_stage else 0.05)

    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    row = records['EASY-01-grouped']
    assert len(calls) == violation_stage
    assert row['calls'][-1]['attested_cost_bound_exceeded'] is True
    assert row['calls'][-1]['actual_cost_usd'] == 0.30


def test_live_provider_error_persists_http_status_and_raw_response_hash(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation()
    sha = fingerprint(attestation)
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation)
    raw = b'{"error":"rate limited"}'
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(429, content=raw)

    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
        capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    row = records['EASY-01-grouped']
    assert row['outcome'] == 'failed' and len(requests) == len(row['calls']) == 1
    assert row['calls'][0]['http_status'] == 429
    assert row['calls'][0]['response_sha256'] == hashlib.sha256(raw).hexdigest()


def test_live_cancellation_persists_partial_record_and_not_attempted_tail(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    attestation = capability_attestation('probes')
    sha = fingerprint(attestation)
    freeze, jobs = plan('probes', execution_mode='live', settings=settings, capability_sha256=sha, evidence_version='metadata-v1')
    auth = live_authorization(freeze, attestation, max_cases=4, max_generations=4)
    first_id = next(iter(jobs))

    def handler(_request):
        raise asyncio.CancelledError()

    folder = tmp_path/'results'/auth.authorization_id
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run(tmp_path/'results', freeze, jobs, auth, settings=settings,
            capability_evidence=attestation, transport_factory=lambda: httpx.MockTransport(handler),
            replay_dir=tmp_path/'replay'))
    planned, records = restore(folder)
    assert list(records) == list(planned) and records[first_id]['outcome'] == 'cancelled'
    assert records[first_id]['error'] == 'cancelled' and len(records[first_id]['calls']) == 1
    assert all(row['outcome'] == 'not_attempted' for name, row in records.items() if name != first_id)


def test_custom_caps_bind_capability_cost_and_generation_fingerprint():
    from evaluation.four_module_runner import _metadata_evidence
    default = live_settings()
    custom = live_settings().model_copy(update={'openrouter_group_a_max_output_tokens': 16384,
        'openrouter_combined_max_output_tokens': 19000, 'openrouter_verifier_max_output_tokens': 14000})
    baseline, changed = runtime_identity('live', default), runtime_identity('live', custom)
    assert fingerprint(baseline) != fingerprint(changed)
    old, _ = plan('smoke', baseline, execution_mode='live')
    new, _ = plan('smoke', changed, execution_mode='live')
    assert old['entries']['EASY-01-grouped']['generation_fingerprint'] != new['entries']['EASY-01-grouped']['generation_fingerprint']
    raw = capability_attestation()['metadata_raw']
    before = _metadata_evidence(raw, 'smoke', baseline)
    after = _metadata_evidence(raw, 'smoke', changed)
    assert float(after['advertised']['max_generation_cost_bound_usd']) > float(before['advertised']['max_generation_cost_bound_usd'])
    data = json.loads(raw)
    data['data']['endpoints'][0]['max_completion_tokens'] = 15000
    with pytest.raises(ValueError, match='capacity'):
        _metadata_evidence(json.dumps(data), 'smoke', changed)


def test_cap_drift_stops_before_next_live_generation(tmp_path, monkeypatch):
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings()
    evidence = capability_attestation()
    freeze, jobs = plan('smoke', execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    calls = []
    def handler(request):
        calls.append(request)
        settings.openrouter_group_b_max_output_tokens = 10000
        return live_http_response(A)
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, live_authorization(freeze, evidence),
        settings=settings, capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    assert len(calls) == 1
    assert records['EASY-01-grouped']['outcome'] == 'authorization_stopped'


@pytest.mark.parametrize(('phase', 'payloads', 'caps'), [
    ('smoke', [A, B, V['content']], [16000, 9000, 14000]),
    ('combined', [A | B, V['content']], [19000, 14000]),
])
def test_custom_caps_reach_live_requests(tmp_path, monkeypatch, phase, payloads, caps):
    from evaluation.four_module_runner import _metadata_evidence
    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings().model_copy(update={'openrouter_group_a_max_output_tokens': 16000,
        'openrouter_group_b_max_output_tokens': 9000, 'openrouter_combined_max_output_tokens': 19000,
        'openrouter_verifier_max_output_tokens': 14000})
    evidence = _metadata_evidence(capability_attestation()['metadata_raw'], phase, runtime_identity('live', settings))
    freeze, jobs = plan(phase, execution_mode='live', settings=settings,
        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    replies, requests = iter(payloads), []
    def handler(request):
        requests.append(json.loads(request.content))
        return live_http_response(next(replies))
    folder = asyncio.run(run(tmp_path/'results', freeze, jobs, live_authorization(freeze, evidence),
        settings=settings, capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
        replay_dir=tmp_path/'replay'))
    _, records = restore(folder)
    assert next(iter(records.values()))['outcome'] == 'completed'
    assert [request['max_tokens'] for request in requests] == caps


def test_hybrid_offline_plan_and_scripted_execution(tmp_path):
    from app.services.grouped_planning import HYBRID_STRATEGY

    freeze, jobs = plan('hybrid')
    assert len(jobs) == 21 and freeze['planned_generations'] == 84
    assert set(freeze['runtime']['effective_configuration']['caps'].values()) == {32768}
    assert {entry['strategy'] for entry in freeze['entries'].values()} == {HYBRID_STRATEGY}
    assert all(len(entry['stage_identities']) == 4 for entry in freeze['entries'].values())
    historical, _ = plan('grouped')
    assert historical['planned_generations'] == 63
    assert set(historical['entries']).isdisjoint(freeze['entries'])
    historical_inputs = {entry['canonical_request_sha256'] for entry in historical['entries'].values()}
    assert historical_inputs == {entry['canonical_request_sha256'] for entry in freeze['entries'].values()}

    script = [result(A | dict(decision_log=None, open_issues=None)),
              result(A | dict(action_items=None)), result(B), V]
    scripts = {name: script for name in jobs}
    auth = authorization(freeze, max_cases=1, max_generations=4)
    folder = asyncio.run(run(tmp_path, freeze, jobs, auth, scripts))
    _, records = restore(folder)
    first, *remaining = records.values()
    assert first['outcome'] == 'completed', first['error']
    assert tuple(call['stage'] for call in first['calls']) == STAGES[HYBRID_STRATEGY]
    assert first['trace']['claim_inventory']
    assert all(row['outcome'] == 'not_attempted' and not row['calls'] for row in remaining)


def test_hybrid_live_full_plan_authorization_transport_and_restore(tmp_path, monkeypatch, capsys):
    from evaluation.four_module_runner import main, metadata_evidence
    from app.services.grouped_planning import HYBRID_STRATEGY

    mark_live_test_revision_clean(monkeypatch)
    settings = live_settings().model_copy(update=dict(
        openrouter_hybrid_action_max_output_tokens=32000,
        openrouter_hybrid_decision_issue_max_output_tokens=31000,
        openrouter_hybrid_summary_max_output_tokens=30000,
    ))
    runtime = runtime_identity('live', settings, hybrid=True)
    raw = json.loads(capability_attestation()['metadata_raw'])
    snapshot = tmp_path/'endpoints.json'
    snapshot.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match='advertised capacity'):
        metadata_evidence(snapshot, 'hybrid', runtime)
    raw['data']['endpoints'][0]['max_completion_tokens'] = 32768
    snapshot.write_text(json.dumps(raw))
    evidence = metadata_evidence(snapshot, 'hybrid', runtime)
    assert float(evidence['advertised']['max_generation_cost_bound_usd']) == pytest.approx(0.132768)

    freeze, jobs = plan('hybrid', execution_mode='live', settings=settings,
                        capability_sha256=fingerprint(evidence), evidence_version='metadata-v1')
    assert len(jobs) == 21 and freeze['planned_generations'] == 84
    assert {entry['strategy'] for entry in freeze['entries'].values()} == {HYBRID_STRATEGY}
    auth = live_authorization(freeze, evidence, max_cases=21, max_generations=84)
    auth_file = tmp_path/'authorization.json'
    auth_file.write_text(auth.model_dump_json())
    monkeypatch.setattr('evaluation.four_module_runner.Settings', lambda **kwargs: settings)
    monkeypatch.setattr('sys.argv', ['runner', 'preflight', 'hybrid', '--mode', 'live',
                                    '--model-endpoints', str(snapshot), '--authorization', str(auth_file)])
    main()
    preflight = json.loads(capsys.readouterr().out)
    assert preflight['prerequisites']['ready'], preflight['prerequisites']
    assert preflight['freeze'] == freeze
    monkeypatch.undo()
    mark_live_test_revision_clean(monkeypatch)

    stages = STAGES[HYBRID_STRATEGY]
    requests = []
    payloads = iter([
        payload
        for req, _, _ in jobs.values()
        for payload in (
            A | dict(decision_log=None, open_issues=None),
            A | dict(action_items=None),
            dict(meeting_summary=B['meeting_summary'] | {'source_segment_ids': [req.transcript.segments[0].id]}),
            V['content'],
        )
    ])

    def handler(request):
        body = json.loads(request.content)
        assert body['provider'] == {'require_parameters': True, 'allow_fallbacks': False}
        requests.append(body)
        return live_http_response(next(payloads))

    def execute(root, authorization):
        return asyncio.run(run(root, freeze, jobs, authorization, settings=settings,
            capability_evidence=evidence, transport_factory=lambda: httpx.MockTransport(handler),
            replay_dir=tmp_path/'replay'))

    for changes, message in (
        (dict(max_cases=20), 'every planned variant'),
        (dict(max_generations=83), 'every planned variant'),
        (dict(stage_bound_usd=0.13), 'below the conservative metadata cost bound'),
        (dict(planned_variant_ids=list(reversed(jobs))), 'Authorization mismatch'),
        (dict(phase='grouped'), 'metadata evidence does not match'),
    ):
        with pytest.raises(ValueError, match=message):
            execute(tmp_path/'results', live_authorization(freeze, evidence,
                    **(dict(max_cases=21, max_generations=84) | changes)))
    assert requests == []

    folder = execute(tmp_path/'results', auth)
    restored_jobs, records = restore(folder)
    assert restored_jobs == jobs
    assert [body['max_tokens'] for body in requests] == [32000, 31000, 30000, 32768] * 21
    for row in records.values():
        assert row['outcome'] == 'completed', (row['entry']['variant_id'], row['error'])
        assert tuple(call['stage'] for call in row['calls']) == stages
        assert all(call['actual_cost_usd'] == 0.05 for call in row['calls'])
        assert row['response']['processing']['provider'] == 'openrouter'
    with pytest.raises(FileExistsError):
        execute(tmp_path/'different-output-root', auth)
    assert len(requests) == 84
