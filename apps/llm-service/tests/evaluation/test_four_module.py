import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from evaluation.four_module_runner import Authorization, fingerprint, plan, restore, run
from evaluation.four_module_runtime import MODEL, prepare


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
