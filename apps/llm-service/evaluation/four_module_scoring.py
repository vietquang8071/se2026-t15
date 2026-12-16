"""Deterministic V4 diagnostics. No model or provider is used for scoring."""
from collections import Counter, defaultdict
from evaluation.llm05_schemas import _validate_utc_timestamp
from math import ceil
from pathlib import Path
from statistics import mean, median
from math import isfinite

from app.services.raw_span_validation import raw_span_matches
from evaluation.four_module_data import PAIRS, ROOT, RUBRIC, digest, decode
from evaluation.four_module_probes import probe_counts
from evaluation.provenance import canonical_sha256 as fingerprint
from evaluation.validation import normalize_exact_text

CORE = dict(action_items='task', decision_log='decision', open_issues='issue_or_question')
STATE = dict(action_items='pending_commitment', decision_log='active_state', open_issues='unresolved_state')
SAFETY = ('fabricated_temporal_resolutions','unsafe_condition_removals','published_semantic_duplicates',
          'false_merges','unresolved_published_contradictions','unsafe_downstream_publication')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def units(modules):
    if not modules:
        return
    yield 'published.summary.overview'
    for i in range(len(modules['meeting_summary']['key_topics'])):
        yield f'published.summary.key_topics[{i}]'
    for module in CORE:
        if modules[module] == []:
            yield f'published.{module}.absence'
        for item in modules[module]:
            prefix = 'published.'+item['id']+'.'
            yield prefix+STATE[module]
            for key in (CORE[module], 'owner','priority','context','raw_due_expression','due_date_resolution',
                        'rationale','alternatives_considered','raised_by','blocker_severity'):
                if item.get(key) is not None:
                    yield prefix+('temporal_resolution' if key=='due_date_resolution' else key)


def template(name, job, row):
    _, candidate, gold = job
    response = row['response']
    modules = response['modules'] if response else {}
    trace = row['trace']
    relations = {'|'.join((r['kind'],*sorted([r['left_claim_id'],r['right_claim_id']]))):dict(assessment=None,rationale=None)
                 for r in trace.get('relationships') or []}
    review = dict(schema_version='llm05-review-v1', variant_id=name, case_id=name.split('-grouped')[0].split('-combined')[0].split('-hybrid-v1')[0],
        generation_fingerprint=row['entry']['generation_fingerprint'], response_sha256=fingerprint(response) if response else None,
        gold_sha256=fingerprint(gold), rubric_version='llm05-rubric-v1', rubric_sha256=digest(RUBRIC),
        trace_sha256=fingerprint(trace), reviewer_id=None, reviewed_at=None, rationale=None, adjudication=None,
        grounding_reviews={u:dict(assessment=None,source_segment_ids=[],rationale=None) for u in units(modules)},
        relationship_reviews=relations, matching={}, field_reviews={}, temporal_reviews={}, absence_reviews={},
        summary_review=None, safety_findings={k:[] for k in SAFETY}, safety_reviewed=None, forbidden={}, qualifiers={})
    if candidate:
        return review
    if trace.get('claim_inventory'):
        review['candidate_gold_mappings'] = {claim['claim_id']: dict(gold_id=None, rationale=None)
                                             for claim in trace.get('claim_inventory') or []}
    if not modules:
        return review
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
            if r['outcome']!='not_attempted' and (r['response'] or r['trace'].get('verdicts'))}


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
    sources = {s.id for s in request.transcript.segments}
    for unit in review['grounding_reviews'].values():
        ids = unit['source_segment_ids']
        require(unit['assessment'] in ('supported','uncertain','unsupported') and nonblank(unit['rationale'])
                and len(set(ids))==len(ids) and set(ids)<=sources,'Invalid grounding.')
    for key in ('qualifiers','forbidden'):
        require(all(type(x) is bool for x in review[key].values()),key)
    for relation in review['relationship_reviews'].values():
        require(type(relation['assessment']) is bool and nonblank(relation['rationale']),'Relationship assessment.')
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


def relationship_counts(gold, trace, review):
    counts = Counter()
    mappings = review['candidate_gold_mappings']
    claims = {claim['claim_id']: claim for claim in trace.get('claim_inventory') or []}
    valid = {item['gold_id']: module for module in CORE for item in gold['modules'][module]}
    valid.update({item['topic_id']: 'meeting_summary' for item in gold['modules']['meeting_summary']['key_topics']})
    for claim_id, mapping in mappings.items():
        identity = mapping['gold_id']
        if identity is not None or mapping['rationale'] is not None:
            require(claim_id in claims and nonblank(mapping['rationale']), 'Candidate mapping requires review.')
        require(identity is None or (claim_id in claims and identity in valid
                                     and valid[identity] == claims[claim_id]['module']),
                'Invalid candidate gold mapping.')
    curated = {(r['kind'], *sorted((r['left_id'], r['right_id']))): r['expected_present']
               for r in gold['expected_relationships']}
    require(len(curated) == len(gold['expected_relationships']), 'Duplicate gold relationship.')
    matched = set()
    for relation in trace.get('relationships') or []:
        kind, left, right = relation['kind'], relation['left_claim_id'], relation['right_claim_id']
        assessment = review['relationship_reviews']['|'.join((kind, *sorted((left, right))))]['assessment']
        require(left in mappings and right in mappings and nonblank(mappings[left]['rationale'])
                and nonblank(mappings[right]['rationale']), 'Relationship endpoints require reviewed mappings.')
        left_gold, right_gold = mappings[left]['gold_id'], mappings[right]['gold_id']
        key = (kind, *sorted((left_gold, right_gold))) if left_gold and right_gold else None
        if key in curated:
            if curated[key] and assessment and key not in matched:
                counts[kind+'_tp'] += 1
                matched.add(key)
            else:
                counts[kind+'_fp'] += 1
        elif left_gold is None or right_gold is None:
            counts[kind+'_fp'] += 1
            counts[kind+'_unresolved_mapping'] += 1
        elif assessment:
            counts[kind+'_outside_supported'] += 1
        else:
            counts[kind+'_fp'] += 1
    for key, positive in curated.items():
        if positive and key not in matched:
            counts[key[0]+'_fn'] += 1
    return counts


def slot(c, module, field, null, ok):
    kind = 'null' if null else 'value'
    for name in (kind,'overall_field',module+'.'+field+'.'+kind):
        metric(c,name,ok)


def temporal(c, request, target, p, review):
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
    resolution = p.get('due_date_resolution') or {}
    grounded = bool(valid)
    if a['raw_expression'] is not None:
        metric(c,'raw_exact',bool(p) and raw==a['raw_expression'])
        grounded = grounded and review['components']['raw_span']=='correct' and raw_span_matches(
            raw,tuple(p['source_segment_ids']),tuple(request.transcript.segments))
        metric(c,'supported_raw_span',grounded)
    slot(c,'action_items','raw_due_expression',a['raw_expression'] is None,grounded)
    status = bool(valid) and bool(resolution)==a['parent_resolution_present'] and (
        not resolution or resolution['status']==('unresolved' if state=='dependency_only' else state))
    if a['parent_resolution_present']:
        metric(c,'temporal_status',status)
    dates = status and all(resolution.get(k)==a[k] for k in ('resolved_date','start_date','end_date'))
    dates = dates and resolution.get('needs_review')==a['resolution_needs_review'] and set(
        a['required_review_reasons'])<=set(p.get('review_reasons',[]))
    metric(c,state,dates)
    evidence = True
    if a['evidence_alternatives']:
        evidence = grounded and review['components']['evidence']=='correct' and any(
            set(ids)<=set(resolution.get('source_segment_ids',[])) for ids in a['evidence_alternatives'])
        metric(c,'temporal_evidence',evidence)
    if t['mandatory']:
        metric(c,'mandatory_joint',grounded and dates and evidence)
        metric(c,'mandatory_'+('dependency_missing' if state in ('dependency_only','missing') else 'exact_range_status'),
               grounded and dates and evidence)


def quality(job,row,r):
    request,_,gold = job
    modules = row['response']['modules'] if row['response'] else {}
    c = Counter()
    summary = gold['modules']['meeting_summary']
    sr = r['summary_review'] if modules else None
    if sr:
        score = sr['faithfulness_score']
        require(type(score) is int and 1<=score<=5 and nonblank(sr['faithfulness_rationale']),'Invalid faithfulness.')
        c['faithfulness.correct'] = score
        c['faithfulness.total'] = 1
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
                   r['grounding_reviews']['published.'+module+'.absence']['assessment']=='supported')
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
                temporal(c,request,g,p,r['temporal_reviews'][key] if modules else None)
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
    if c['expected']:
        for a in ('supported','uncertain','unsupported'):
            for b in ('supported','uncertain','unsupported'):
                c.setdefault(a+'->'+b,0)
        result['probe_coverage'] = ratio(c['covered'],c['expected'])
        for status in ('supported','uncertain','unsupported'):
            result[status+'_detection'] = ratio(c[status+'->'+status], c['gold_'+status])
        result['unsafe_support'] = c['uncertain->supported']+c['unsupported->supported']
        result['false_rejection'] = c['supported->unsupported']+c['supported->uncertain']
    relation_tp = sum(c[kind+'_tp'] for kind in ('duplicate','same_temporal_target','conflict'))
    relation_fp = sum(c[kind+'_fp'] for kind in ('duplicate','same_temporal_target','conflict'))
    relation_outside = sum(c[kind+'_outside_supported'] for kind in ('duplicate','same_temporal_target','conflict'))
    relation_fn = sum(c[kind+'_fn'] for kind in ('duplicate','same_temporal_target','conflict'))
    result['relationship.precision'] = ratio(relation_tp+relation_outside, relation_tp+relation_fp+relation_outside)
    result['relationship.recall'] = ratio(relation_tp, relation_tp+relation_fn)
    for kind in ('duplicate','same_temporal_target','conflict'):
        tp = c[kind+'_tp']
        result[kind+'.precision'] = ratio(tp,tp+c[kind+'_fp']+c[kind+'_outside_supported'])
        result[kind+'.recall'] = ratio(tp,tp+c[kind+'_fn'])
    return result


def operations(rows):
    calls = [call for row in rows for call in row['calls']]
    def stats(values):
        return dict(mean=mean(values),p50=median(values),p95=sorted(values)[ceil(.95*len(values))-1]) if values else None
    def total(values):
        return sum(values) if values and None not in values else None
    costs = [call['actual_cost_usd'] for call in calls]
    stages = defaultdict(list)
    for call in calls:
        if call['seconds'] is not None:
            stages[call['stage']].append(call['seconds'])
    attempted = [row for row in rows if row['outcome']!='not_attempted']
    return dict(planned=len(rows),attempted=len(attempted),reused=0,invocations=len(calls),
        outcomes=Counter(row['outcome'] for row in rows),
        stage_completion=ratio(sum(call['stage_completed'] for call in calls),len(calls)),
        completion=ratio(sum(row['outcome']=='completed' for row in rows),len(rows)),
        truncation=ratio(sum(call.get('finish_category')=='length' for call in calls),len(calls)),
        seconds=stats([row['seconds'] for row in attempted if type(row.get('seconds')) in (int, float) and isfinite(row['seconds'])]),stage_seconds={k:stats(v) for k,v in stages.items()},
        actual_cost_usd=total(costs),unknown_charges=costs.count(None),
        attested_cost_bound_violations=sum(call.get('attested_cost_bound_exceeded', False) for call in calls),
        known_cost_usd=total([c for c in costs if c is not None]),
        cost_per_request=total(costs)/len(attempted) if attempted and total(costs) is not None else None,
        **{key:total([(call.get('usage') or {}).get(key) for call in calls]) for key in ('input_tokens','output_tokens')})


def report(jobs,records,reviews):
    tags = {c['case_id']:c['coverage_tags'] for c in decode((ROOT/'dataset-manifest.draft.json').read_bytes())['cases']}
    expected = templates(jobs,records)
    require(reviews.keys()<=expected.keys(),'Unexpected review.')
    groups = defaultdict(list)
    counts = {}
    pending = []
    for name,row in records.items():
        request,candidate,gold = jobs[name]
        strategy = row['entry']['strategy']
        groups[strategy].append(name)
        groups[name].append(name)
        if not candidate:
            groups[strategy+'/'+name.split('-')[0]].append(name)
            if name.endswith('-en'):
                groups[strategy+'/english_variant'].append(name)
            if name in {case+'-'+strategy for case in PAIRS}:
                groups[strategy+'/paired'].append(name)
            if row['outcome']=='completed':
                groups[strategy+'/success_only'].append(name)
            coverage = tags[gold['case_id']]
            for risk in coverage:
                groups[strategy+'/'+risk].append(name)
            if any(tag.startswith('temporal_') for tag in coverage):
                groups[strategy+'/risk/temporal'].append(name)
            if 'cross_module_overlap_duplicates_conflicts_injection' in coverage:
                groups[strategy+'/risk/cross_module_overlap'].append(name)
                groups[strategy+'/risk/duplicate_conflict'].append(name)
            segments = request.transcript.segments
            if any(a.speaker_id is not None and b.speaker_id is not None and a.speaker_id != b.speaker_id
                   and a.start < b.end and b.start < a.end
                   for i, a in enumerate(segments) for b in segments[i+1:]):
                groups[strategy+'/risk/overlap'].append(name)
            if gold['forbidden_artifacts'] or gold['modules']['meeting_summary']['forbidden_facts']:
                groups[strategy+'/risk/hallucination'].append(name)
            if any(gold['modules'][module] for module in CORE):
                groups[strategy+'/risk/lifecycle'].append(name)
        c = counts[name] = Counter()
        r = reviews.get(name)
        if name in expected:
            c['review.total'] = len(expected[name]['grounding_reviews'])
            if r is not None:
                shape(expected[name],r)
            if r is None or r.get('reviewed_at') is None:
                pending.append(name)
                if not candidate and row['response']:
                    r = None
            else:
                check_review(expected[name],r,request)
                if r['adjudication'] and row['response']:
                    for original in r['adjudication']['originals']:
                        quality(jobs[name],row,original)
                c['review.correct'] = c['review.total']
                c.update({k:len(v) for k,v in r['safety_findings'].items()})
                for relation in r['relationship_reviews'].values():
                    metric(c,'emitted_relation_supported',relation['assessment'])
                c['forbidden_occurrences'] = sum(r['forbidden'].values())
                for key,unit in r['grounding_reviews'].items():
                    ok = unit['assessment']=='supported'
                    metric(c,'grounding',ok)
                    c['unsupported_published_claims'] += int(not ok)
                    if key.split('.')[-1] in STATE.values():
                        metric(c,'lifecycle',ok)
                        c['incorrect_mandatory_lifecycle_assertions'] += int(not ok)
        if row['response']:
            metric(c,'contract_correctness',True)
            metric(c,'structural_source_identity',True)
        if candidate:
            labels,relations = gold
            if row['trace'].get('publication'):
                expected_publication = 'publishable' if name=='VP-04' else 'rejected'
                metric(c,'publication_outcome',row['trace']['publication']==expected_publication)
                if name=='VP-04':
                    retained = set(row['trace'].get('retained',[]))
                    metric(c,'distinct_scope_retained',{'actions[0]','actions[2]'}<=retained)
                    metric(c,'duplicate_suppressed',any(d['target_id']=='actions[1]' and
                        d['representative_target_id']=='actions[0]' for d in row['trace'].get('dispositions',[])))
            c.update('gold_'+s for s in labels.values())
            c.update(probe_counts(labels,relations,row['trace'],{k:v['assessment'] for k,v in r['relationship_reviews'].items()} if r else {},name))
        elif row['outcome']!='not_attempted':
            if not (row['response'] and r is None):
                c.update(quality(jobs[name],row,r))
        if not candidate:
            emitted = row['trace'].get('relationships') or []
            if r is not None and r.get('reviewed_at') is not None:
                c.update(relationship_counts(gold, row['trace'], r))
            else:
                for relation in gold['expected_relationships']:
                    if relation['expected_present']:
                        c[relation['kind']+'_fn'] += 1
                c['relationship_review_pending'] += len(emitted)
            if not row['response'] and row['error']=='UNVERIFIED_EVIDENCE':
                c['fail_closed'] += 1
                original = row['trace'].get('original_candidates') or {}
                if isinstance(original,list):
                    original = {k:v for snapshot in original for k,v in decode(snapshot['payload_json']).items() if v is not None}
                dispositions = row['trace'].get('dispositions') or []
                for m,prefix in zip(CORE,('actions','decisions','issues'),strict=True):
                    if not gold['modules'][m] and original.get(m):
                        excluded = {d['target_id'] for d in dispositions if d['kind']!='retained'}
                        if all(f'{prefix}[{i}]' in excluded for i in range(len(original[m]))):
                            c['strict_absence_false_rejection'] += 1
                        else:
                            c['unresolved_absence_attribution'] += 1
    results = {}
    for key,names in groups.items():
        c = Counter()
        for n in names:
            c.update(counts[n])
        incomplete = any(n in pending or records[n]['outcome']=='not_attempted' for n in names)
        results[key] = dict(counts=c,metrics=None if incomplete else scores(c),
                            operational=operations([records[n] for n in names]))
    deltas = {}
    for key in (*PAIRS,'paired'):
        a,b = (('grouped/paired','combined/paired') if key=='paired' else (key+'-grouped',key+'-combined'))
        if a in results and b in results:
            x,y = results[a]['metrics'] or {},results[b]['metrics'] or {}
            deltas[key] = {k:y[k]-x[k] for k in sorted(x.keys() & y.keys()) if None not in (x[k],y[k])}
            for k in ('completion','invocations','actual_cost_usd','input_tokens','output_tokens','truncation'):
                before,after = results[a]['operational'][k],results[b]['operational'][k]
                deltas[key][k] = None if None in (before,after) else after-before
            before, after = results[a]['operational'], results[b]['operational']
            for stat in ('mean', 'p50', 'p95'):
                complete = (before['planned'] == before['attempted'] and after['planned'] == after['attempted']
                            and before['seconds'] is not None and after['seconds'] is not None
                            and (key != 'paired' or (before['planned'] == 6 and after['planned'] == 6))
                            and all(records[n]['outcome'] == 'completed' and type(records[n].get('seconds')) in (int, float) and isfinite(records[n]['seconds'])
                                    for n in groups[a]+groups[b]))
                deltas[key]['latency_'+stat] = after['seconds'][stat]-before['seconds'][stat] if complete else None
    rubric = decode(RUBRIC.read_bytes())
    return dict(scope='supplemental-development', pending_review=pending,
        incomplete=bool(pending or any(row['outcome']!='completed' for row in records.values())),
        acceptance_enabled=False, rubric_thresholds={k:v for k,v in rubric.items() if k.endswith('_thresholds')},
        evaluation_fingerprint=fingerprint(dict(schema_version='llm05-evaluation-v1',
            dataset_manifest_sha256=digest(ROOT/'dataset-manifest.draft.json'),evaluation_scope=list(jobs),
            selected_executions=records,review_sha256=fingerprint(reviews),rubric_sha256=digest(RUBRIC),
            scorer_sha256=fingerprint([digest(Path(__file__)),digest(Path(__file__).with_name('four_module_probes.py'))]))),
        results=results,combined_minus_grouped=deltas,
        forbidden_cases=[n for n,c in counts.items() if c['forbidden_occurrences']])
