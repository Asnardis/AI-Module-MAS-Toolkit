import json, hashlib, datetime, urllib.request, urllib.parse, ipaddress, socket, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_BASELINE = ROOT/'data/sample_baseline.json'
IMPORTED_BASELINE = ROOT/'data/imported_baseline.json'

def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def active_baseline():
    """Use a teacher-imported canon when present; otherwise the original synthetic sample."""
    path=IMPORTED_BASELINE if IMPORTED_BASELINE.is_file() else SAMPLE_BASELINE
    return load_json(path)

def baseline_origin(base):
    return 'teacher_imported' if base.get('source_kind')!='synthetic_demo' and IMPORTED_BASELINE.is_file() else 'synthetic_demo'

def baseline_fingerprint(base):
    raw=json.dumps(base,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()

def code_fingerprint(value):
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()

def code_verification_record(original_code,current_code,deterministic_edits=None):
    """Version-bound record. A passing result requires a separate trusted isolated runner."""
    original_hash=code_fingerprint(original_code)
    current_hash=code_fingerprint(current_code)
    return {
      'status':'untested','original_code':original_code,'current_code':current_code,
      'original_code_sha256':original_hash,'current_code_sha256':current_hash,
      'validated_code_sha256':None,'stdout':'','stderr':'','exit_code':None,'runner':None,
      'deterministic_edits':list(deterministic_edits or []),
      'reason':'No restricted execution evidence is attached to this exact code version.'
    }

def deterministic_code_edit(before,after,author,reason,stdout='',stderr='',exit_code=None):
    if not str(author).strip() or not str(reason).strip():
        raise ValueError('Deterministic code edits require an author and a reason')
    return {'author':str(author).strip(),'reason':str(reason).strip(),
            'before_sha256':code_fingerprint(before),'after_sha256':code_fingerprint(after),
            'stdout':str(stdout),'stderr':str(stderr),'exit_code':exit_code}

def code_verification_matches(result):
    record=result.get('code_verification') or {}
    current=result.get('material',{}).get('code_example')
    digest=code_fingerprint(current)
    return (record.get('status')=='passed' and record.get('current_code_sha256')==digest and
            record.get('validated_code_sha256')==digest and record.get('exit_code')==0 and
            bool(record.get('runner')) and bool(record.get('isolation',{}).get('network_disabled')) and
            bool(record.get('isolation',{}).get('read_only_root')) and bool(record.get('isolation',{}).get('resource_limits')))

def validate_baseline(base):
    if base.get('source_kind')=='synthetic_demo':
        h=base['hours'];pairs=base['pairs'];competencies=base['competencies']
        if not isinstance(competencies,dict) or not competencies:raise ValueError('Synthetic sample must define competencies')
        if not isinstance(pairs,list) or not pairs:raise ValueError('Synthetic sample must define lesson pairs')
        if h['contact']+h['self_study']!=h['total'] or sum(p['contact_hours'] for p in pairs)!=h['contact']:
            raise ValueError('Synthetic sample hours do not balance')
        if any(not set(p['competencies'])<=set(competencies) for p in pairs):raise ValueError('Synthetic sample references unknown competencies')
        if len({p['practice_id'] for p in pairs})!=len(pairs):raise ValueError('Synthetic lesson IDs must be unique')
        return
    h = base['hours']; pairs = base['pairs']
    expected = {f'КЭ{i}' for i in range(1,13)} | {f'КЗ{i}' for i in range(1,6)}
    if set(base['competencies']) != expected: raise ValueError('Canonical competency IDs changed')
    checks=[{p['lecture_id'] for p in pairs} == {f'Л{i}' for i in range(1,13)}, {p['practice_id'] for p in pairs} == ({f'ЛР{i}' for i in range(1,10)} | {f'МК{i}' for i in range(1,4)}), len(pairs)==12, all(p['contact_hours']==2*h['each_class'] for p in pairs),sum(p['contact_hours'] for p in pairs)==h['contact']==48,h['contact']+h['self_study']==h['total']==108,set().union(*(set(p['competencies']) for p in pairs))==expected,all(len(p['competencies'])==len(set(p['competencies'])) for p in pairs)]
    if not all(checks): raise ValueError('Canonical module invariant failed')

def fingerprint(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def stage_contract(role, output):
    """Reject malformed agent messages before handing them to the next role."""
    if not isinstance(output, dict): raise ValueError(f'{role}: expected JSON object')
    fields={
      'researcher':{'evidence_ids':list,'findings':(list,dict,str),'uncertainties':(list,dict,str)},
      'methodist':{'evidence_ids':list,'competence_ids':list,'outcomes':(list,dict,str),'plan':(list,dict,str)},
      'developer':{'title':str,'goal':str,'tasks':list,'methodology':(dict,list,str),'data':(dict,list,str),'code_example':(dict,list,str),'expected_results':(dict,list,str),'questions':list,'rubric':(dict,list),'competencies':list,'evidence_ids':list,'safety':(dict,list,str)},
      'critic':{'evidence_ids':list,'issues':list,'strengths':(list,dict,str)},
      'reviser':{'title':str,'goal':str,'tasks':list,'methodology':(dict,list,str),'data':(dict,list,str),'code_example':(dict,list,str),'expected_results':(dict,list,str),'questions':list,'rubric':(dict,list),'competencies':list,'evidence_ids':list,'safety':(dict,list,str)},
      'verifier':{'evidence_ids':list,'verdict':str,'issues':list,'checks':list},
    }
    for key,kind in fields.get(role,{}).items():
      if key not in output or not isinstance(output[key],kind): raise ValueError(f'{role}: invalid or missing {key}')
    if role=='verifier' and output['verdict'] not in ('pass','revise','conditional_pass'): raise ValueError('verifier: unknown verdict')
    return output

def validate_material(artifact, pair, evidence_ids, critic=None, verifier=None):
    issues=[]
    required=['title','goal','tasks','methodology','data','code_example','expected_results','questions','rubric','safety']
    for key in required:
      if not artifact.get(key): issues.append('artifact missing sections: '+key)
    comps=artifact.get('competencies')
    if isinstance(comps,list) and all(isinstance(x,dict) and isinstance(x.get('id'),str) for x in comps):comps=[x['id'] for x in comps]
    if not isinstance(comps,list) or set(comps)!=set(pair['competencies']) or len(comps)!=len(set(comps)):issues.append('artifact competency mismatch')
    refs=artifact.get('evidence_ids')
    if not isinstance(refs,list) or not refs or not all(isinstance(x,str) and x in evidence_ids for x in refs):issues.append('artifact evidence IDs missing or unknown')
    if critic and critic.get('issues') and not artifact.get('revision_notes'):issues.append('critic issues have no revision notes')
    if verifier and (verifier.get('verdict')!='pass' or verifier.get('issues')):issues.append('independent verifier unresolved')
    return issues

def snapshot(path, store='data/snapshots'):
    p=Path(path); raw=p.read_bytes(); root=ROOT/store; root.mkdir(parents=True,exist_ok=True)
    item={'source':str(p),'sha256':hashlib.sha256(raw).hexdigest(),'captured_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'bytes':len(raw),'content':raw.decode('utf-8',errors='replace')}
    dest=root/(item['sha256']+'.json'); dest.write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8'); return item

def monitor(old, new, threshold=25):
    import difflib
    diff=''.join(difflib.unified_diff(old.get('content','').splitlines(True),new.get('content','').splitlines(True),fromfile=old.get('sha256','old'),tofile=new.get('sha256','new')))
    return {'changed':old.get('sha256')!=new.get('sha256'),'significant':old.get('sha256')!=new.get('sha256') and len(diff.strip())>=threshold,'diff':diff,'old_sha256':old.get('sha256'),'new_sha256':new.get('sha256'),'status':'update_draft_only' if len(diff.strip())>=threshold else 'no_action'}

def fetch_public(url, allowed_hosts, max_bytes=200000, timeout=8):
    u=urllib.parse.urlparse(url); host=(u.hostname or '').lower()
    if u.scheme!='https' or host not in allowed_hosts: raise ValueError('Only allowlisted HTTPS sources are permitted')
    for info in socket.getaddrinfo(host,u.port or 443):
        ip=ipaddress.ip_address(info[4][0])
        if not ip.is_global: raise ValueError('Non-public destination blocked')
    req=urllib.request.Request(url,headers={'User-Agent':'AI-Module-MAS/0.1'})
    with urllib.request.urlopen(req,timeout=timeout) as response:
        if response.status!=200: raise ValueError('HTTP status rejected')
        data=response.read(max_bytes+1)
    if len(data)>max_bytes: raise ValueError('Source exceeds byte limit')
    return data.decode('utf-8',errors='replace')

def adapt(base, request, provider, resume_trace=None):
    """Bounded M2 workflow. Model phases receive data only; validation and approval are code/human tasks."""
    validate_baseline(base)
    pair = next(p for p in base['pairs'] if p['practice_id'] == request['lesson_id'] or p['lecture_id'] == request['lesson_id'])
    evidence = request['evidence']; ids = {e['id'] for e in evidence}
    if not ids or len(ids) != len(evidence):
        raise ValueError('Evidence must have unique nonempty IDs')
    context = {'module_version':base['version'],'module_goals':base['goals'],'canonical_hours':base['hours'],'pair':pair,'competency_definitions':{c:base['competencies'][c] for c in pair['competencies']},'profile':request['profile'],'domain_context':request.get('domain_context',request['profile']),'constraints':request['constraints'],'evidence':evidence}
    trace=[]; attempts={}; max_retries=1
    stages=[
      ('researcher','Исследуй предметный контекст строго по evidence. Верни JSON: evidence_ids, findings, uncertainties.'),
      ('methodist','Разработай методику адаптации данного задания, сохраняя исходные цели и компетенции. JSON: competence_ids (точное исходное множество), evidence_ids, outcomes, plan.'),
      ('developer','Подготовь полноценный draft лабораторной работы: title, goal, tasks, methodology, data, code_example, expected_results, questions, rubric, competencies, evidence_ids, safety. Исходные данные лабораторной доступны из evidence; код не исполняй.'),
      ('critic','Независимо и придирчиво проверь draft на полноту, методику, предметную релевантность, безопасность, соответствие исходному канону. Не исправляй сам. JSON: evidence_ids, issues (список конкретных недостатков), strengths.'),
      ('reviser','Исправь draft с учетом замечаний critic. Сохрани проверяемую доказательность и исходные компетенции. Верни ПОЛНЫЙ исправленный объект УММ со всеми разделами: title, goal, tasks, methodology, data, code_example, expected_results, questions, rubric, competencies, evidence_ids, safety. Добавь revision_notes.'),
      ('verifier','Независимо проверь исправленный материал относительно канонических компетенций, evidence, полноты задания, безопасности и перечня замечаний critic. Не считай самооценку автора доказательством. JSON: evidence_ids, verdict (pass/revise), issues, checks (array).')]
    resume_at=0
    if resume_trace:
      failed=next((i for i,x in enumerate(resume_trace) if x.get('error') or (isinstance(x.get('output'),dict) and 'error' in x['output'])),None)
      if failed is None: raise ValueError('Saved run has no failed stage to resume')
      resume_at=next((i for i,x in enumerate(stages) if x[0]==resume_trace[failed]['role']),len(stages))
      trace=[dict(x) for x in resume_trace[:failed]]
    state={'context':context,'prior':[{'role':x['role'],'output':x['output']} for x in trace]}
    for role,instruction in stages[resume_at:]:
      if role=='reviser': state['draft']=next((x['output'] for x in reversed(trace) if x['role']=='developer'),'')
      if role=='verifier': state['draft']=next((x['output'] for x in reversed(trace) if x['role']=='reviser'),'')
      if role=='reviser': state['critique']=next((x['output'] for x in trace if x['role']=='critic'),{})
      failure=None
      for attempt in range(max_retries+1):
       try:
        output=provider(role,instruction,state)
        output=stage_contract(role,output)
        failure=None;break
       except InterruptedError: raise
       except Exception as e:
        failure=f'{type(e).__name__}: {e}'
        if attempt==max_retries: output={'error':failure}
      attempts[role]=attempt+1
      trace.append({'role':role,'attempt':attempt+1,'output':output,'error':failure})
      state['prior'].append({'role':role,'output':output})
      if failure is not None or 'error' in output:
       return {'baseline_version':base['version'],'baseline_sha256':baseline_fingerprint(base),'baseline_origin':'synthetic_demo' if base.get('source_kind')=='synthetic_demo' else 'teacher_imported','profile':request['profile'],'lesson_id':request['lesson_id'],'mode':getattr(provider,'mode','unknown'),'status':'failed','approved':False,'material':{},'critic':{},'verification':{'verdict':'revise','issues':['Agent stage failed']},'structural_issues':[f'{role}: {failure or output.get("error")}'],'attempts':attempts,'trace':trace,'limitations':['Agent chain stopped on failed stage; no content verification or approval performed.']}
    critic=next((x['output'] for x in trace if x['role']=='critic'),{})
    artifact=next((x['output'] for x in trace if x['role']=='reviser'),{})
    verifier=next((x['output'] for x in trace if x['role']=='verifier'),{})
    # At most two correction cycles driven by independent verifier feedback.
    for correction in range(1,3):
      vissues=verifier.get('issues',[]) if isinstance(verifier,dict) else ['invalid verifier response']
      if verifier.get('verdict')=='pass' and not vissues: break
      rin={'context':context,'current_material':artifact,'critic_feedback':critic,'verifier_feedback':verifier,'revision_round':correction}
      try:
       revised=provider('reviser',f'Исправь материал по замечаниям независимого верификатора, итерация {correction}/2. Верни полный объект всех разделов, competencies — список исходных ID строками, evidence_ids — валидные ID.',rin); rerr=None
       revised=stage_contract('reviser',revised)
      except InterruptedError:raise
      except Exception as e:revised={'error':f'{type(e).__name__}: {e}'};rerr=revised['error']
      attempts[f'reviser_{correction}']=1;trace.append({'role':f'reviser_{correction}','attempt':1,'output':revised,'error':rerr});artifact=revised
      if rerr or 'error' in revised: break
      try:
       verified=provider('verifier','Перепроверь исправленный материал независимо. JSON: evidence_ids, verdict, issues, checks.',{'context':context,'material':artifact,'critic_feedback':critic,'prior_verifier':verifier}); verr=None
       verified=stage_contract('verifier',verified)
      except InterruptedError:raise
      except Exception as e:verified={'verdict':'revise','issues':[f'{type(e).__name__}: {e}'],'evidence_ids':[]};verr=str(e)
      attempts[f'verifier_{correction}']=1;trace.append({'role':f'verifier_{correction}','attempt':1,'output':verified,'error':verr});verifier=verified
    issues=[]
    for st in trace:
      out=st['output']; refs=out.get('evidence_ids') if isinstance(out,dict) else None
      if not isinstance(refs,list) or not refs or not all(isinstance(x,str) and x in ids for x in refs): issues.append(f"{st['role']}: missing or unknown evidence IDs")
      if st['error']: issues.append(f"{st['role']}: execution failure")
    for label,out in [('methodist',next((x['output'] for x in trace if x['role']=='methodist'),{})),('developer',next((x['output'] for x in trace if x['role']=='developer'),{})),('reviser',artifact)]:
      cs=out.get('competence_ids',out.get('competencies'))
      if isinstance(cs,list) and all(isinstance(x,dict) and isinstance(x.get('id'),str) for x in cs):cs=[x['id'] for x in cs]
      if not isinstance(cs,list) or not all(isinstance(x,str) for x in cs) or set(cs)!=set(pair['competencies']) or len(cs)!=len(set(cs)):issues.append(f'{label}: competency mismatch')
    issues.extend(validate_material(artifact,pair,ids,critic,verifier))
    for key in ('methodology','data','code_example','rubric'):
     if isinstance(artifact.get(key),dict) and not artifact[key]: issues.append(f'artifact empty structured section: {key}')
    if verifier.get('verdict')!='pass' or verifier.get('issues'):issues.append('independent verifier unresolved')
    developer=next((x['output'] for x in trace if x['role']=='developer'),{})
    code_record=code_verification_record(developer.get('code_example'),artifact.get('code_example'))
    return {'baseline_version':base['version'],'baseline_sha256':baseline_fingerprint(base),'baseline_origin':'synthetic_demo' if base.get('source_kind')=='synthetic_demo' else 'teacher_imported','profile':request['profile'],'lesson_id':request['lesson_id'],'mode':getattr(provider,'mode','unknown'),'status':'needs_revision' if issues else 'awaiting_human_review','approved':False,'material':artifact,'critic':critic,'verification':verifier,'code_verification':code_record,'structural_issues':issues,'attempts':attempts,'trace':trace,'limitations':['Автоматическая структурная проверка не доказывает фактическую истинность и методическую пригодность.','Утверждение и содержательная оценка остаются за преподавателем.']}

def revise_saved(result,request,provider,max_rounds=2):
    """Resume only correction/verification on a saved run; never mutates the canonical baseline."""
    base=active_baseline();pair=next(p for p in base['pairs'] if p['practice_id']==result['lesson_id'] or p['lecture_id']==result['lesson_id'])
    context={'pair':pair,'competency_definitions':{c:base['competencies'][c] for c in pair['competencies']},'profile':request['profile'],'domain_context':request.get('domain_context',request['profile']),'constraints':request['constraints'],'evidence':request['evidence']}
    for n in range(1,max_rounds+1):
      v=result.get('verification') or {}; issues=v.get('issues',[])
      if v.get('verdict')=='pass' and not issues:break
      revised=provider('reviser',f'Исправь этот материал по замечаниям верификатора (итерация {n}/{max_rounds}). Верни полный объект УММ; компетенции строго исходные ID.',{'context':context,'current_material':result['material'],'critic_feedback':result.get('critic'),'verifier_feedback':v})
      try:revised=stage_contract('reviser',revised)
      except Exception as e:revised={'error':f'{type(e).__name__}: {e}'}
      result['material']=revised;result['trace'].append({'role':f'reviser_{n}','attempt':1,'output':revised,'error':None})
      try:
       verified=stage_contract('verifier',provider('verifier','Независимо проверь обновленный материал. Верни evidence_ids, verdict, issues, checks.',{'context':context,'material':revised,'critic_feedback':result.get('critic'),'previous_issues':issues}))
      except InterruptedError:raise
      except Exception as e:verified={'verdict':'revise','issues':[f'{type(e).__name__}: {e}'],'evidence_ids':[],'checks':[]}
      result['verification']=verified;result['trace'].append({'role':f'verifier_{n}','attempt':1,'output':verified,'error':None})
    ids={x['id'] for x in request['evidence']}
    structural=validate_material(result.get('material',{}),pair,ids,result.get('critic'),result.get('verification'))
    result['structural_issues']=structural
    record=result.get('code_verification') or code_verification_record(None,result.get('material',{}).get('code_example'))
    current_code=result.get('material',{}).get('code_example')
    current_hash=code_fingerprint(current_code)
    if current_hash!=record.get('current_code_sha256'):
      record.update({'current_code':current_code,'current_code_sha256':current_hash,'status':'untested',
                     'validated_code_sha256':None,'stdout':'','stderr':'','exit_code':None,'runner':None,
                     'reason':'The code changed during model revision; validation for the previous hash does not apply.'})
    result['code_verification']=record
    result['status']='awaiting_human_review' if not structural and result['verification'].get('verdict')=='pass' and not result['verification'].get('issues') else 'needs_revision'
    result['approved']=False;return result
