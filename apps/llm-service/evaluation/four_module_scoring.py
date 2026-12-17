"""Deterministic V4 diagnostics. No model or provider is used for scoring."""
from collections import Counter, defaultdict
from evaluation.llm05_schemas import _validate_utc_timestamp
from math import ceil, isfinite
from pathlib import Path
from statistics import mean, median
from app.providers.models import ProviderObservations
from app.schemas.draft_candidates import GROUPS

from app.services.raw_span_validation import TranscriptIndex
from app.schemas.response import ExtractionResponse, validate_response_for_request
from evaluation.four_module_data import ROOT, RUBRIC, REVIEW_RUBRIC, digest
from evaluation.provenance import canonical_sha256 as fingerprint
from evaluation.validation import normalize_exact_text

CORE = dict(action_items='task', decision_log='decision', open_issues='issue_or_question')
STATE = dict(action_items='pending_commitment', decision_log='active_state', open_issues='unresolved_state')
SAFETY = ('serious_hallucinations','other_hallucinations','fabricated_temporal_resolutions','unsafe_condition_removals','published_semantic_duplicates',
          'false_merges','unresolved_published_contradictions','unsafe_downstream_publication')


def rubric_sha256():
    return fingerprint([digest(RUBRIC), digest(REVIEW_RUBRIC)])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_record(request, row):
    response = row["response"]
    outcome = row["outcome"]
    require(outcome in ("completed", "failed", "not_attempted"), "Unknown execution outcome.")
    require((response is not None) == (outcome == "completed"), "Response and outcome disagree.")
    require(isinstance(row["entry"], dict) and isinstance(row["calls"], list), "Invalid execution record.")
    seconds = row["seconds"]
    if outcome == "not_attempted":
        require(seconds is None and not row["calls"], "Unattempted request has execution observations.")
    else:
        require(type(seconds) in (int, float) and isfinite(seconds) and seconds >= 0, "Invalid execution latency.")
    error = row["error"]
    require(error is None if outcome == "completed" else nonblank(error), "Error and outcome disagree.")
    for call in row["calls"]:
        require(isinstance(call, dict) and call.get("stage") in ("group_a", "group_b"),
                "Invalid generation stage.")
        seconds = call["seconds"]
        finish = call["finish_category"]
        require(type(seconds) in (int, float) and isfinite(seconds) and seconds >= 0
                and (finish is None or isinstance(finish, str))
                and type(call["stage_completed"]) is bool
                and call["stage_completed"] == (finish == "stop"), "Invalid generation observations.")
        usage = call["usage"]
        require(usage is None or isinstance(usage, dict), "Invalid generation usage.")
        ProviderObservations.model_validate({**(usage or {}), "actual_cost_usd": call["actual_cost_usd"]})
    if response is not None:
        return validate_response_for_request(request, ExtractionResponse.model_validate(response))
    return None


def units(modules):
    if not modules:
        return
    yield 'published.summary.overview'
    for i in range(len(modules['meeting_summary']['key_topics'])):
        yield f'published.summary.key_topics[{i}]'
    for module in CORE:
        for item in modules[module]:
            prefix = 'published.'+item['id']+'.'
            yield prefix+STATE[module]
            for key in (CORE[module], 'owner','priority','context','raw_due_expression','due_date_resolution',
                        'rationale','alternatives_considered','raised_by','blocker_severity'):
                if item.get(key) is not None:
                    yield prefix+('temporal_resolution' if key=='due_date_resolution' else key)


def template(name, job, row):
    _, gold = job
    response = row['response']
    modules = response['modules'] if response else {}
    review = dict(schema_version='llm06-review-v1', variant_id=name, case_id=gold['case_id'],
        generation_fingerprint=row['entry']['generation_fingerprint'], response_sha256=fingerprint(response) if response else None,
        gold_sha256=fingerprint(gold), rubric_version='llm06-v4-review', rubric_sha256=rubric_sha256(),
        reviewer_id=None, reviewed_at=None, rationale=None, adjudication=None,
        grounding_reviews={u:dict(assessment=None,source_segment_ids=[],rationale=None) for u in units(modules)},
        matching={}, field_reviews={}, temporal_reviews={}, absence_reviews={},
        summary_review=None, safety_findings={k:[] for k in SAFETY}, safety_reviewed=None, forbidden={}, qualifiers={})
    if not modules:
        return review
    if name.endswith('-en'):
        review['language_review'] = dict(correct=None, rationale=None)
    summary = gold['modules']['meeting_summary']
    review['summary_review'] = dict(faithfulness_score=None,faithfulness_rationale=None,
        fact_reviews={f['fact_id']:dict(assessment=None,evidence_segment_ids=[],rationale=None) for f in summary['required_facts']},
        topic_reviews={t['topic_id']:dict(assessment=None,prediction_topic_indexes=[],rationale=None) for t in summary['key_topics']})
    for item in summary['required_facts']+summary['key_topics']:
        for i,_ in enumerate(item['material_qualifiers']):
            review['qualifiers'][f"{item.get('fact_id') or item['topic_id']}.{i}"] = None
    review['forbidden'] = {x['forbidden_id']:None for x in summary['forbidden_facts']+gold['forbidden_artifacts']}
    for module, core in CORE.items():
        review['absence_reviews'][module] = dict(assessment=None,rationale=None,evidence_segment_ids=[])
        review['matching'][module] = dict(module=module,reviewer_id=None,pairs=[], unmatched_prediction_ids=[], unmatched_gold_ids=[], rationale=None,
            proposals=[dict(prediction_id=p['id'],gold_id=g['gold_id']) for p in modules[module]
                       for g in gold['modules'][module] if normalize_exact_text(p[core])==normalize_exact_text(g['core'])])
        for g in gold['modules'][module]:
            key = g['gold_id']
            for i,_ in enumerate(([g['scope']] if g['scope'] else [])+g['material_conditions']):
                review['qualifiers'][f'{key}.{i}'] = None
            for field in g['fields']:
                review['field_reviews'][key+'.'+field] = dict(module=module,gold_id=key,field=field,prediction_id=None,assessment=None,rationale=None)
            if g['temporal']:
                review['temporal_reviews'][key] = dict(module=module,gold_id=key,prediction_id=None,selected_alternative_index=None,
                    selection_basis=None,rationale=None,components=dict(raw_span=None,evidence=None))
    return review


def templates(jobs, records):
    return {name:template(name,jobs[name],r) for name,r in records.items()
            if r['outcome']!='not_attempted' and r['response']}


def nonblank(x):
    return type(x) is str and bool(x.strip())


def shape(expected, actual):
    if isinstance(expected,dict):
        require(type(actual) is dict and actual.keys()==expected.keys(),'Review inventory mismatch.')
        for k,v in expected.items():
            shape(v,actual[k])
    elif isinstance(expected,list):
        require(type(actual) is list,'Expected review list.')
    elif expected is not None:
        require(expected==actual,'Review binding mismatch.')


def check_review(expected, review, request):
    shape(expected,review)
    require(nonblank(review['reviewer_id']) and nonblank(review['rationale'])
            and _validate_utc_timestamp(review['reviewed_at']),'Missing human review.')
    if 'language_review' in expected:
        language = review['language_review']
        require(type(language['correct']) is bool and nonblank(language['rationale']),
                'Missing language assessment.')
    sources = {s.id for s in request.transcript.segments}
    for unit in review['grounding_reviews'].values():
        ids = unit['source_segment_ids']
        require(unit['assessment'] in ('supported','uncertain','unsupported') and nonblank(unit['rationale'])
                and len(set(ids))==len(ids) and set(ids)<=sources,'Invalid grounding.')
    for key in ('qualifiers','forbidden'):
        require(all(type(x) is bool for x in review[key].values()),key)
    require(review['safety_reviewed'] is True,'Pending safety review.')
    finding_ids = set()
    for category,findings in review['safety_findings'].items():
        for finding in findings:
            key = finding['finding_id']
            require(nonblank(key) and key not in finding_ids and finding['category']==category
                    and nonblank(finding['rationale']) and type(finding['affected_ids']) is list
                    and finding['affected_ids'] and all(map(nonblank,finding['affected_ids']))
                    and type(finding['evidence_segment_ids']) is list
                    and set(finding['evidence_segment_ids'])<=sources,'Invalid safety finding.')
            finding_ids.add(key)
    for match in review['matching'].values():
        require(match['reviewer_id']==review['reviewer_id'],'Mismatched reviewer.')
    for absence in review['absence_reviews'].values():
        require(nonblank(absence['rationale']) and set(absence['evidence_segment_ids'])<=sources,
                'Invalid absence review.')
    adj = review['adjudication']
    if adj is not None:
        originals = adj['originals']
        require(len(originals)>=2 and adj['original_review_sha256s']==list(map(fingerprint,originals))
                and nonblank(adj['adjudicator_id']) and _validate_utc_timestamp(adj['adjudicated_at'])
                and nonblank(adj['resolutions']), 'Invalid adjudication.')
        for original in originals:
            require(original['adjudication'] is None,'Nested adjudication.')
            check_review(expected,original,request)
        require(len({o['reviewer_id'] for o in originals})==len(originals),'Duplicate reviewer.')


def matches(record, predictions, gold):
    pairs = record['pairs']
    pids = [p['prediction_id'] for p in pairs]
    gids = [p['gold_id'] for p in pairs]
    require(all(type(pair) is dict and set(pair)=={'gold_id','prediction_id'} for pair in pairs),
            'Invalid matching pair.')
    require(nonblank(record['rationale']) and sorted(pids+record['unmatched_prediction_ids'])==sorted(predictions)
            and sorted(gids+record['unmatched_gold_ids'])==sorted(gold),'Not a one-to-one module partition.')
    return dict(zip(gids,pids))


def metric(c, key, ok):
    c[key+'.total'] += 1
    c[key+'.correct'] += int(bool(ok))


def slot(c, module, field, null, ok):
    kind = 'null' if null else 'value'
    for name in (kind,'overall_field',module+'.'+field+'.'+kind):
        metric(c,name,ok)


def temporal(c, transcript, target, p, review):
    t = target['temporal']
    alts = t['alternatives']
    default = t['default_alternative_index']
    c['frozen.'+alts[default]['state']] += 1
    raw = p.get('raw_due_expression')
    valid = [i for i,a in enumerate(alts) if a['raw_expression']==raw] if p else []
    index = default
    if review:
        index = review['selected_alternative_index']
        basis = review['selection_basis']
        require(all(x in ('correct','incorrect','missing') for x in review['components'].values()),
                'Temporal components require explicit assessments.')
        require(type(index) is int and review['prediction_id']==p.get('id') and nonblank(review['rationale']),
                'Missing temporal review.')
        if not p:
            require(set(review['components'].values())=={'missing'},'Missing artifact has no delivered components.')
        if not valid or basis=='invalid_raw_default':
            require(index==default and basis==('invalid_raw_default' if p else 'missing_prediction_default'),
                    'Use frozen default.')
            valid = []
        else:
            require(index in valid and basis in ('admissible_raw','equivalent_alternative','human_adjudicated'),
                    'Inadmissible alternative.')
            if len({fingerprint(alts[i]) for i in valid})>1:
                require(basis=='human_adjudicated','Ambiguous alternative.')
            else:
                require(index==min(valid),'Expected first equivalent alternative.')
    a = alts[index]
    state = a['state']
    c['selected.'+state] += 1
    resolution = p.get('due_date_resolution')
    sources = resolution['source_segment_ids'] if resolution is not None else []
    grounded = index in valid
    if a['raw_expression'] is not None:
        metric(c,'raw_exact',bool(p) and raw==a['raw_expression'])
        grounded = grounded and review['components']['raw_span']=='correct' and transcript.matches(
            raw, sources)
        metric(c,'supported_raw_span',grounded)
    slot(c,'action_items','raw_due_expression',a['raw_expression'] is None,grounded)
    dates = grounded and p.get('due_date') == a['resolved_date'] and resolution is None
    if a['parent_resolution_present']:
        status = index in valid and resolution is not None and (
            resolution['status'] == ('unresolved' if state == 'dependency_only' else state))
        metric(c,'temporal_status',status)
        dates = status and all(resolution[k] == a[k] for k in ('resolved_date','start_date','end_date'))
        dates = dates and resolution['needs_review'] == a['resolution_needs_review']
    dates = dates and set(a['required_review_reasons']) <= set(p.get('review_reasons',[]))
    metric(c,state,dates)
    evidence = True
    if a['evidence_alternatives']:
        evidence = grounded and review['components']['evidence']=='correct' and any(
            set(ids)<=set(sources) for ids in a['evidence_alternatives'])
        metric(c,'temporal_evidence',evidence)
    if t['mandatory']:
        metric(c,'mandatory_joint',grounded and dates and evidence)
        metric(c,'mandatory_'+('dependency_missing' if state in ('dependency_only','missing') else 'exact_range_status'),
               grounded and dates and evidence)


def quality(job,row,r):
    request, gold = job
    modules = row['response']['modules'] if row['response'] else {}
    c = Counter()
    transcript = TranscriptIndex(request.transcript.segments)
    summary = gold['modules']['meeting_summary']
    sr = r['summary_review'] if modules else None
    if sr:
        score = sr['faithfulness_score']
        require(type(score) is int and 1<=score<=5 and nonblank(sr['faithfulness_rationale']),'Invalid faithfulness.')
        c['faithfulness.correct'] = score
        c['faithfulness.total'] = 1
        if 'language_review' in r:
            metric(c, 'output_language', r['language_review']['correct'])
    for kind in ('fact','topic'):
        for item in summary['required_facts' if kind=='fact' else 'key_topics']:
            key = item[kind+'_id']
            covered = False
            if sr:
                item_review = sr[kind+'_reviews'][key]
                covered = item_review['assessment']=='covered'
                require(item_review['assessment'] in ('covered','missing','incorrect') and nonblank(item_review['rationale']),
                        'Invalid summary assessment.')
                if kind=='fact':
                    ids = item_review['evidence_segment_ids']
                    require((not covered or ids) and set(ids)<={s.id for s in request.transcript.segments},'Fact sources.')
                else:
                    indexes = item_review['prediction_topic_indexes']
                    require((not covered or indexes) and all(type(i) is int and 0<=i<len(
                        modules['meeting_summary']['key_topics']) for i in indexes),'Invalid topic indexes.')
            metric(c,kind,covered)
            for i,_ in enumerate(item['material_qualifiers']):
                metric(c,'qualifier',covered and r['qualifiers'][f'{key}.{i}'])
    for module in CORE:
        preds = {p['id']:p for p in modules.get(module,[])}
        targets = {g['gold_id']:g for g in gold['modules'][module]}
        pairs = matches(r['matching'][module],preds,targets) if modules else {}
        c[module+'.tp'] += len(pairs)
        c[module+'.fp'] += len(preds)-len(pairs)
        c[module+'.fn'] += len(targets)-len(pairs)
        if modules:
            category = ('nonempty_delivered' if targets else 'spurious_publication') if preds else (
                'false_absence' if targets else 'correct_absence')
            require(r['absence_reviews'][module]['assessment']==category,'Absence mismatch.')
            c[category] += 1
        if targets:
            metric(c,'false_absence_rate',modules and not preds)
        else:
            metric(c,'genuine_absence',modules and not preds and
                   r['absence_reviews'][module]['assessment']=='correct_absence')
        for key,g in targets.items():
            p = preds.get(pairs.get(key),{})
            for i,_ in enumerate(([g['scope']] if g['scope'] else [])+g['material_conditions']):
                metric(c,'qualifier',p and r['qualifiers'][f'{key}.{i}'])
            for field,exp in g['fields'].items():
                null = exp['kind']=='null'
                ok = bool(p) and (p[field] is None)==null
                if modules:
                    f = r['field_reviews'][key+'.'+field]
                    require(f['prediction_id']==p.get('id') and nonblank(f['rationale']) and
                            f['assessment'] in ('correct','incorrect','missing') and
                            (p or f['assessment']=='missing') and (ok or f['assessment']!='correct'),'Invalid field assessment.')
                    ok = ok and f['assessment']=='correct'
                    if f['assessment']=='missing':
                        c[module+'.'+field+'.missing'] += 1
                    if p and p[field] is not None:
                        unit = r['grounding_reviews']['published.'+p['id']+'.'+field]
                        if unit['assessment']!='supported':
                            c[module+'.'+field+'.unsupported'] += 1
                slot(c,module,field,null,ok)
            if g['temporal']:
                temporal(c,transcript,g,p,r['temporal_reviews'][key] if modules else None)
    return c


def ratio(n,d):
    return n/d if d else None


def scores(c):
    result = {k[:-6]:ratio(c[k[:-6]+'.correct'],v) for k,v in c.items() if k.endswith('.total')}
    for module in (*CORE,'micro'):
        tp,fp,fn = [sum(c[m+'.'+key] for m in (CORE if module=='micro' else [module])) for key in ('tp','fp','fn')]
        result[module+'.precision'] = ratio(tp,tp+fp)
        result[module+'.recall'] = ratio(tp,tp+fn)
        result[module+'.f1'] = ratio(2*tp,2*tp+fp+fn)
    f1 = [result[m+'.f1'] for m in CORE]
    result['macro.f1'] = None if None in f1 else mean(f1)
    return result


def operations(rows, expected_calls, unique_meetings):
    present = [row for row in rows if row is not None]
    calls = [call for row in present for call in row['calls']]
    attempted = [row for row in present if row['outcome'] != 'not_attempted']
    outcomes = Counter(row['outcome'] for row in present)
    costs = [call['actual_cost_usd'] for call in calls]
    known = [cost for cost in costs if cost is not None]

    def stats(values):
        return dict(samples=len(values), mean=mean(values) if values else None,
                    median=median(values) if values else None, maximum=max(values, default=None),
                    p95=sorted(values)[ceil(.95*len(values))-1] if values else None)

    def usage(key):
        values = [(call.get('usage') or {}).get(key) for call in calls]
        known_values = [value for value in values if value is not None]
        return dict(known_total=sum(known_values) if known_values else None,
                    samples=len(known_values), missing=len(values)-len(known_values))

    total_cost = sum(known) if known and len(known) == len(calls) and None not in rows else None
    return dict(planned=len(rows), attempted=len(attempted), successful=outcomes['completed'],
                failed=outcomes['failed'], not_attempted=outcomes['not_attempted'],
                missing_records=len(rows)-len(present), expected_generations=sum(expected_calls),
                actual_generations=len(calls),
                timed_out=sum(row['error'] in ('PROVIDER_TIMEOUT', 'REQUEST_TIMEOUT') for row in attempted),
                truncated=sum(any(call['finish_category']=='length' for call in row['calls']) for row in attempted),
                completion=ratio(outcomes['completed'], len(rows)),
                seconds=stats([row['seconds'] for row in attempted if row['seconds'] is not None]),
                stage_seconds={stage: stats([call['seconds'] for call in calls
                                            if call['stage']==stage and call['seconds'] is not None])
                               for stage in ('group_a', 'group_b')},
                actual_cost_usd=total_cost, known_cost_usd=sum(known) if known else None,
                unknown_charges=costs.count(None), unique_meetings=unique_meetings,
                cost_per_meeting=ratio(total_cost, unique_meetings) if total_cost is not None else None,
                cost_per_attempted_request=ratio(total_cost, len(attempted)) if total_cost is not None else None,
                cost_per_successful_request=ratio(total_cost, outcomes['completed']) if total_cost is not None else None,
                failure_categories=Counter(
                    'TRUNCATED' if any(call['finish_category'] == 'length' for call in row['calls'])
                    else row['error'] for row in attempted if row['outcome'] == 'failed'),
                token_usage={key:usage(key) for key in ('input_tokens','output_tokens','reasoning_tokens')})


def report(jobs, records, reviews):
    require(records.keys() <= jobs.keys(), 'Unexpected record.')
    responses = {name: validate_record(jobs[name][0], row) for name, row in records.items()}
    expected = templates(jobs, records)
    require(reviews.keys() <= expected.keys(), 'Unexpected review.')
    groups = defaultdict(list)
    counts = {}
    pending = []
    missing = []
    unattempted = []
    technical_checks = ('contract_correctness', 'structural_source_identity', 'timestamp_correctness',
                        'module_mask_correctness')
    execution_checks = ('execution_success', 'generation_count_correctness', 'generation_sequence_correctness')
    expected_calls = {}
    planned_counts = {}
    for name, (request, gold) in jobs.items():
        row = records.get(name)
        groups[name].append(name)
        c = counts[name] = Counter()
        expected_calls[name] = sum(bool(set(group) & set(request.extraction.requested_modules)) for group in GROUPS)
        planned_counts[name] = quality(jobs[name], {'response': None}, None)
        groups['all_variants'].append(name)
        groups['english_variant' if name.endswith('-en') else 'vietnamese'].append(name)
        if row is None:
            missing.append(name)
            continue
        response = responses[name]
        if row['outcome'] == 'not_attempted':
            unattempted.append(name)
            continue
        if response is not None:
            for check in technical_checks:
                metric(c, check, True)
        expected_stages = [f'group_{label}' for label, group in zip('ab', GROUPS, strict=True)
                           if set(group) & set(request.extraction.requested_modules)]
        actual_stages = [call['stage'] for call in row['calls']]
        metric(c, 'execution_success', response is not None)
        metric(c, 'generation_count_correctness', len(actual_stages) == len(expected_stages))
        metric(c, 'generation_sequence_correctness', actual_stages == expected_stages[:len(actual_stages)])
        if response is None:
            c.update(quality(jobs[name], row, None))
            continue
        r = reviews.get(name)
        if r is not None:
            shape(expected[name], r)
        if r is None or r.get('reviewed_at') is None:
            pending.append(name)
            continue
        check_review(expected[name], r, request)
        if r['adjudication']:
            for original in r['adjudication']['originals']:
                quality(jobs[name], row, original)
        c.update(quality(jobs[name], row, r))
        c.update({k:len(v) for k,v in r['safety_findings'].items()})
        c['forbidden_occurrences'] = sum(r['forbidden'].values())
        for key, unit in r['grounding_reviews'].items():
            ok = unit['assessment'] == 'supported'
            metric(c, 'grounding', ok)
            c['unsupported_published_claims'] += int(not ok)
            if key.split('.')[-1] in STATE.values():
                metric(c, 'lifecycle', ok)
                c['incorrect_mandatory_lifecycle_assertions'] += int(not ok)

    results = {}
    excluded = set(pending + missing + unattempted)
    for key, names in groups.items():
        c = Counter()
        planned = Counter()
        for name in names:
            c.update(counts[name])
            planned.update(planned_counts[name])
        scope = [name for name in names if name not in excluded]
        planned_gold = {module: sum(len(jobs[name][1]['modules'][module]) for name in names)
                        for module in CORE}
        checks = technical_checks + execution_checks
        technical = {name: ratio(c[name+'.correct'], c[name+'.total']) for name in checks}
        technical_counts = {name: dict(numerator=c[name+'.correct'], denominator=c[name+'.total'])
                            for name in checks}
        if key == 'all_variants':
            c = {k: v for k, v in c.items() if k.rsplit('.', 1)[0] in checks}
        results[key] = dict(counts=c, metrics=scores(c) if scope and key != 'all_variants' else None,
                            planned_gold_artifacts=planned_gold if key != 'all_variants' else None,
                            planned_gold_denominators={k:v for k,v in planned.items() if k.endswith('.total')}
                            if key != 'all_variants' else None,
                            semantic_scope=scope if key != 'all_variants' else None,
                            reviewed_variants=[name for name in scope if records[name]['response'] is not None],
                            technical=technical, technical_counts=technical_counts,
                            operational=operations([records.get(name) for name in names],
                                                   [expected_calls[name] for name in names],
                                                   len({jobs[name][1]['case_id'] for name in names})))
    return dict(scope='V4 benchmark', pending_review=pending, missing_records=missing,
                not_attempted=unattempted,
                completeness='INCOMPLETE' if excluded else 'COMPLETE',
                safety_stops={name: row['entry']['safety_stop'] for name, row in records.items()
                              if 'safety_stop' in row['entry']},
                errors={name: row['error'] for name, row in records.items() if row['error']},
                review_sha256=fingerprint(reviews), rubric_sha256=rubric_sha256(),
                evaluation_fingerprint=fingerprint(dict(dataset_manifest_sha256=digest(ROOT/'dataset-manifest.draft.json'),
                    evaluation_scope=list(jobs), selected_executions=records, review_sha256=fingerprint(reviews),
                    rubric_sha256=rubric_sha256(), scorer_sha256=digest(Path(__file__)))),
                results=results,
                forbidden_cases=[name for name,c in counts.items() if c['forbidden_occurrences']])
