"""Local teacher UI and JSON API. Bind to loopback only."""
import json,sqlite3,datetime,os,threading,time
from contextlib import contextmanager
from pathlib import Path
from fastapi import FastAPI,HTTPException
from fastapi.responses import HTMLResponse,FileResponse,Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .core import ROOT,load_json,adapt,revise_saved,active_baseline,IMPORTED_BASELINE,validate_baseline,baseline_origin,baseline_fingerprint,code_fingerprint,code_verification_record,code_verification_matches
from .provider import OllamaProvider,OpenAICompatible,CodexCLIProvider,probe_ollama
from .demo import demo_provider,request_for_profile

DB=Path(os.getenv('MAS_DB_PATH',str(ROOT/'data/mas.sqlite3'))); app=FastAPI(title='AI Module MAS')
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
EXPERT_RUBRIC={'competencies_objectives':20,'methodology':25,'domain_fit':20,'reproducibility':15,'assessment':10,'safety_ethics':10}
@contextmanager
def db():
 c=sqlite3.connect(DB,timeout=10);c.row_factory=sqlite3.Row
 try:
  yield c
  c.commit()
 except Exception:
  c.rollback();raise
 finally:c.close()
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS profiles(id INTEGER PRIMARY KEY,name TEXT,domain TEXT,constraints_json TEXT,created TEXT);CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,profile TEXT,lesson TEXT,status TEXT,result TEXT,created TEXT);CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY,run_id TEXT,version INTEGER,decision TEXT,created TEXT);CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,run_id TEXT,role TEXT,payload TEXT,created TEXT);CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,profile TEXT,lesson TEXT,mode TEXT,status TEXT,stage TEXT,progress INTEGER,cancel_requested INTEGER DEFAULT 0,request_json TEXT,result_json TEXT,error TEXT,created TEXT,updated TEXT);CREATE TABLE IF NOT EXISTS expert_reviews(id INTEGER PRIMARY KEY,run_id TEXT NOT NULL,result_fingerprint TEXT NOT NULL,reviewer_role TEXT NOT NULL,scores_json TEXT NOT NULL,rationales_json TEXT NOT NULL,weighted_score REAL NOT NULL,conclusion TEXT NOT NULL,created TEXT NOT NULL);''')
  seeds=[('Информационная безопасность · синтетический пример','Смешанный полностью синтетический учебный набор; не production telemetry и не benchmark ИБ.', ['Только искусственные таблицы','Не использовать реальные журналы и персональные данные']),
         ('Машиностроение · синтетический образец','Автономные искусственные измерения; не производственные данные оборудования.', ['Только data/machinery_sample/','Не делать выводов о реальном оборудовании'])]
  for name,domain,constraints in seeds:
   if not c.execute('SELECT 1 FROM profiles WHERE name=?',(name,)).fetchone():
    c.execute('INSERT INTO profiles(name,domain,constraints_json,created) VALUES(?,?,?,?)',(name,domain,json.dumps(constraints,ensure_ascii=False),datetime.datetime.now(datetime.timezone.utc).isoformat()))
  # A previous server may have stopped mid-provider call. Recreate a resumable failed-stage trace.
  stale=c.execute("SELECT * FROM jobs WHERE status IN ('queued','running')").fetchall()
  for j in stale:
   events=c.execute('SELECT role,payload,created FROM events WHERE run_id=? ORDER BY id',(j['id'],)).fetchall()
   trace=[{'role':e['role'],'attempt':1,'output':json.loads(e['payload']).get('output',{}),'error':None,'created':e['created']} for e in events]
   failed_role=j['stage'] if j['stage'] not in ('queued','starting','resume') else 'researcher'
   trace.append({'role':failed_role,'attempt':1,'output':{'error':'Interrupted by server restart'},'error':'InterruptedByRestart: previous process stopped during stage'})
   result={'profile':j['profile'],'lesson_id':j['lesson'],'mode':j['mode'],'status':'failed','approved':False,'material':{},'critic':{},'verification':{'verdict':'revise','issues':['Run interrupted; resume the failed stage.']},'structural_issues':['Interrupted by server restart'],'attempts':{},'trace':trace,'limitations':['Recovered from persistent event log after server restart; resume starts at failed stage.']}
   now=datetime.datetime.now(datetime.timezone.utc).isoformat()
   c.execute("UPDATE jobs SET status='failed',stage=?,error=?,result_json=?,updated=? WHERE id=?",(failed_role,'Recovered after server restart',json.dumps(result,ensure_ascii=False),now,j['id']))
init()
class Profile(BaseModel): name:str;domain:str;constraints:list[str]=[]
class Run(BaseModel): profile:str;lesson_id:str='ЛР2';mode:str='ollama';evidence:list[dict]|None=None
class Decision(BaseModel): decision:str;notes:str=''
class ExpertReview(BaseModel): scores:dict[str,int];rationales:dict[str,str];conclusion:str;reviewer_role:str='Преподаватель'
@app.get('/',response_class=HTMLResponse)
def home():return HTML
@app.get('/favicon.ico')
def favicon():return Response(status_code=204)
@app.get('/healthz')
def health():
 base=active_baseline();validate_baseline(base)
 return {'status':'ok','canon':baseline_origin(base),'competencies':len(base['competencies']),'pairs':len(base['pairs']),'host':'127.0.0.1'}
@app.get('/api/module')
def module():
 base=active_baseline();validate_baseline(base);return {**base,'active_origin':baseline_origin(base),'import_path':'data/imported_baseline.json'}
@app.get('/api/sample-request')
def sample_request(profile:str=''):return request_for_profile(profile or 'Информационная безопасность · синтетический пример')
@app.post('/api/module/import')
def import_module(payload:dict):
 if payload.get('source_kind')=='synthetic_demo':raise HTTPException(422,'Синтетический пример нельзя импортировать как канон преподавателя')
 try:validate_baseline(payload)
 except Exception as e:raise HTTPException(422,f'Канон не прошёл проверку: {type(e).__name__}: {e}')
 clean=dict(payload);clean['source_kind']='teacher_imported'
 IMPORTED_BASELINE.write_text(json.dumps(clean,ensure_ascii=False,indent=2),encoding='utf-8')
 return {'status':'imported_and_validated','origin':'teacher_imported','version':clean['version'],'competencies':len(clean['competencies']),'pairs':len(clean['pairs'])}
@app.post('/api/module/restore-sample')
def restore_sample():
 if IMPORTED_BASELINE.exists():IMPORTED_BASELINE.unlink()
 base=active_baseline();return {'status':'synthetic_sample_active','version':base['version']}
@app.get('/api/deliverables')
def deliverables():
 root=ROOT/'deliverables'
 if not root.exists():return []
 items=[]
 published={'synthetic_sample':('fixture','Офлайн демонстрация · не LLM · синтетические данные'),
            'synthetic_live_m2':('real_synthetic_llm','Реальная модель · синтетические данные · требует корректировки')}
 for name,(kind,title) in published.items():
  p=root/name
  if not p.is_dir() or not (p/'material.md').exists():continue
  items.append({'id':name,'title':title,'kind':kind,'material':'/api/deliverables/'+name+'/material.md','docx':'/api/deliverables/'+name+'/material.docx','run':'/api/deliverables/'+name+'/run.json'})
 return items
@app.get('/api/deliverables/{item}/{filename}')
def deliverable(item:str,filename:str):
 if item not in ('synthetic_sample','synthetic_live_m2'):raise HTTPException(404,'Материал не найден')
 if filename not in ('material.md','material.docx','run.json','trace.json'):raise HTTPException(400,'Недопустимый артефакт')
 path=ROOT/'deliverables'/item/filename
 if not path.is_file():raise HTTPException(404,'Материал не найден')
 if filename.endswith('.json'):return json.loads(path.read_text(encoding='utf-8'))
 if filename.endswith('.docx'):return FileResponse(path,media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',filename=path.name)
 return HTMLResponse(path.read_text(encoding='utf-8'),media_type='text/plain; charset=utf-8')
@app.get('/api/providers')
def providers():
 try: tags=probe_ollama(); models=[x['name'] for x in tags.get('models',[])]
 except Exception as e: models=[];err=str(e)
 return {'ollama_models':models,'api_configured':bool(os.getenv('MAS_API_URL') and os.getenv('MAS_MODEL')),'api_key_present':bool(os.getenv('MAS_API_KEY')),'error':locals().get('err')}
@app.get('/api/settings')
def settings():
 base=active_baseline()
 return {'canon_origin':baseline_origin(base),'canon_version':base['version'],'canon_path':'data/imported_baseline.json' if baseline_origin(base)=='teacher_imported' else 'data/sample_baseline.json','local_only':True,'configured_providers':{'codex':'available through local Codex CLI when authorized','ollama':bool(probe_ollama_safe()),'api':bool(os.getenv('MAS_API_URL') and os.getenv('MAS_MODEL'))}}
def probe_ollama_safe():
 try:return bool(probe_ollama().get('models'))
 except Exception:return False
@app.get('/api/monitoring')
def monitoring():
 synthetic=ROOT/'deliverables/monitoring_synthetic_experiment.json'
 return {'status':'available' if synthetic.is_file() else 'empty','records':[{'id':'synthetic-change-test','origin':'experimental_synthetic','label':'Контролируемое синтетическое изменение','path':'/api/monitoring/synthetic'}] if synthetic.is_file() else []}
@app.get('/api/monitoring/synthetic')
def monitoring_synthetic():
 path=ROOT/'deliverables/monitoring_synthetic_experiment.json'
 if not path.is_file():raise HTTPException(404,'Сохранённый синтетический эксперимент не найден')
 return json.loads(path.read_text(encoding='utf-8'))
@app.get('/api/profiles')
def profiles():
 with db() as c:return [dict(r) for r in c.execute('SELECT * FROM profiles ORDER BY id DESC')]
@app.post('/api/profiles')
def create_profile(p:Profile):
 with db() as c:cur=c.execute('INSERT INTO profiles(name,domain,constraints_json,created) VALUES(?,?,?,?)',(p.name,p.domain,json.dumps(p.constraints,ensure_ascii=False),datetime.datetime.now(datetime.timezone.utc).isoformat()));return {'id':cur.lastrowid}
def _job_update(job_id,**fields):
 fields['updated']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 with db() as c:c.execute('UPDATE jobs SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),job_id))
def _cancelled(job_id):
 with db() as c:r=c.execute('SELECT cancel_requested FROM jobs WHERE id=?',(job_id,)).fetchone()
 return bool(r and r['cancel_requested'])
class JobCancelled(InterruptedError):
 def __init__(self,role):self.role=role;super().__init__(f'Cancellation requested before stage {role}')

def _cancel_checkpoint(job_id,profile,lesson_id,mode,request,next_role,message):
 with db() as c:
  rows=c.execute('SELECT role,payload,created FROM events WHERE run_id=? ORDER BY id',(job_id,)).fetchall()
 trace=[{'role':e['role'],'attempt':1,'output':json.loads(e['payload']).get('output',{}),'error':None,'created':e['created']} for e in rows]
 trace.append({'role':next_role,'attempt':0,'output':{'error':message},'error':message})
 material=next((x['output'] for x in reversed(trace) if x['role']=='developer' or x['role'].startswith('reviser')), {})
 base=active_baseline();original=next((x['output'].get('code_example') for x in trace if x['role']=='developer' and isinstance(x.get('output'),dict)),None)
 checkpoint={'run_id':job_id,'baseline_version':base['version'],'baseline_sha256':baseline_fingerprint(base),'baseline_origin':baseline_origin(base),'profile':profile,'lesson_id':lesson_id,
             'mode':{'codex':'codex_cli','api':'openai_compatible'}.get(mode,mode),'status':'cancelled','approved':False,'material':material,
             'critic':next((x['output'] for x in trace if x['role']=='critic'),{}),'verification':{'verdict':'incomplete','issues':['Задание отменено; продолжите с сохранённого этапа.']},
             'code_verification':code_verification_record(original,material.get('code_example')),'structural_issues':['Агентный цикл не завершён: отменено перед этапом '+next_role+'.'],
             'attempts':{},'trace':trace,'limitations':['Сохранённые ответы завершившихся вызовов не потеряны. Продолжение запускает следующий этап заново.']}
 return checkpoint

def _run_job(job_id,profile,lesson_id,mode,request,resume_trace=None,revise_result=None):
 try:
  if _cancelled(job_id):return
  provider={'demo':demo_provider,'ollama':OllamaProvider,'api':OpenAICompatible,'codex':CodexCLIProvider}[mode]() if mode!='demo' else demo_provider
  def tracked(role,instruction,state):
   if _cancelled(job_id):raise JobCancelled(role)
   _job_update(job_id,status='running',stage=role,progress={'researcher':10,'methodist':25,'developer':40,'critic':55,'reviser':70,'verifier':85}.get(role,90))
   out=provider(role,instruction,state)
   with db() as c:c.execute('INSERT INTO events(run_id,role,payload,created) VALUES(?,?,?,?)',(job_id,role,json.dumps({'output':out},ensure_ascii=False),datetime.datetime.now(datetime.timezone.utc).isoformat()))
   return out
  _job_update(job_id,status='running',stage='starting')
  if revise_result is not None:result=revise_saved(revise_result,request,tracked,max_rounds=2)
  else:result=adapt(active_baseline(),request,tracked,resume_trace=resume_trace)
  if mode=='demo':result['mode']='offline_demo_fixture'
  result['run_id']=job_id
  with db() as c:
   c.execute('INSERT OR REPLACE INTO runs VALUES(?,?,?,?,?,?)',(job_id,profile,lesson_id,result['status'],json.dumps(result,ensure_ascii=False),datetime.datetime.now(datetime.timezone.utc).isoformat()))
   c.execute('UPDATE jobs SET status=?,stage=?,progress=100,result_json=?,updated=? WHERE id=?',(result['status'],'complete',json.dumps(result,ensure_ascii=False),datetime.datetime.now(datetime.timezone.utc).isoformat(),job_id))
 except JobCancelled as e:
  checkpoint=_cancel_checkpoint(job_id,profile,lesson_id,mode,request,e.role,str(e))
  _job_update(job_id,status='cancelled',stage='cancelled',error=str(e),result_json=json.dumps(checkpoint,ensure_ascii=False))
 except InterruptedError as e:
  _job_update(job_id,status='cancelled',stage='cancelled',error=str(e))
 except Exception as e:
  _job_update(job_id,status='failed',stage='failed',error=f'{type(e).__name__}: {e}')
@app.post('/api/runs')
def create_run(req:Run):
 import uuid
 base=active_baseline();validate_baseline(base);profile=req.profile
 if not any(p['practice_id']==req.lesson_id or p['lecture_id']==req.lesson_id for p in base['pairs']):raise HTTPException(422,'Выбранного занятия нет в активной модели')
 with db() as c:
  p=c.execute('SELECT * FROM profiles WHERE name=?',(profile,)).fetchone()
 if not p: raise HTTPException(404,'Профиль не найден')
 evidence=req.evidence if req.evidence is not None else (request_for_profile(profile)['evidence'] if baseline_origin(base)=='synthetic_demo' else [])
 if not evidence:raise HTTPException(422,'Добавьте проверяемые источники, подходящие выбранному занятию')
 request={'profile':profile,'lesson_id':req.lesson_id,'domain_context':p['domain'],'constraints':json.loads(p['constraints_json']),'evidence':evidence}
 if req.mode not in ('demo','ollama','api','codex'):raise HTTPException(400,'Неизвестный режим')
 runid=str(uuid.uuid4())
 with db() as c:
  now=datetime.datetime.now(datetime.timezone.utc).isoformat()
  c.execute('INSERT INTO jobs(id,profile,lesson,mode,status,stage,progress,request_json,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(runid,profile,req.lesson_id,req.mode,'queued','queued',0,json.dumps(request,ensure_ascii=False),now,now))
 threading.Thread(target=_run_job,args=(runid,profile,req.lesson_id,req.mode,request),daemon=True).start()
 return {'job_id':runid,'run_id':runid,'status':'queued','progress':0}
@app.get('/api/jobs/{job_id}')
def job(job_id):
 with db() as c:
  r=c.execute('SELECT id,status,stage,progress,cancel_requested,error,result_json,updated FROM jobs WHERE id=?',(job_id,)).fetchone()
  events=c.execute('SELECT role,payload,created FROM events WHERE run_id=? ORDER BY id',(job_id,)).fetchall()
 if not r:raise HTTPException(404,'Задание не найдено')
 result=json.loads(r['result_json']) if r['result_json'] else None
 resumable=bool(result and r['status'] in ('failed','cancelled') and result.get('mode') not in ('demo','offline_demo_fixture') and any(x.get('error') for x in result.get('trace',[])))
 return {**dict(r),'result':result,'resumable':resumable,'partial_trace':[{'role':e['role'],'output':json.loads(e['payload']).get('output',{}),'created':e['created']} for e in events]}
@app.post('/api/jobs/{job_id}/cancel')
def cancel_job(job_id):
 with db() as c:
  r=c.execute('SELECT status FROM jobs WHERE id=?',(job_id,)).fetchone()
  if not r:raise HTTPException(404,'Задание не найдено')
  if r['status'] in ('complete','awaiting_human_review','needs_revision','failed','cancelled'):return {'job_id':job_id,'status':r['status']}
  c.execute('UPDATE jobs SET cancel_requested=1,status=CASE WHEN status="queued" THEN "cancelled" ELSE status END,updated=? WHERE id=?',(datetime.datetime.now(datetime.timezone.utc).isoformat(),job_id))
 return {'job_id':job_id,'status':'cancelling'}
@app.post('/api/jobs/{job_id}/resume')
def resume_job(job_id):
 with db() as c:
  row=c.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
  if not row:raise HTTPException(404,'Задание не найдено')
  if row['status'] not in ('failed','cancelled') or not row['result_json']:raise HTTPException(409,'Можно продолжить только задание с сохранённым checkpoint этапа')
  result=json.loads(row['result_json'])
  if result.get('mode') in ('demo','offline_demo_fixture'):raise HTTPException(409,'Повтор реальных этапов недоступен для фикстуры')
  c.execute('UPDATE jobs SET status=?,stage=?,progress=0,cancel_requested=0,error=NULL,result_json=NULL,updated=? WHERE id=?',('queued','resume',datetime.datetime.now(datetime.timezone.utc).isoformat(),job_id))
 request=json.loads(row['request_json'])
 threading.Thread(target=_run_job,args=(job_id,row['profile'],row['lesson'],row['mode'],request,result.get('trace',[])),daemon=True).start()
 return {'job_id':job_id,'status':'queued','resume':'failed_stage'}
@app.post('/api/runs/{run_id}/revise')
def revise_run(run_id):
 import uuid
 with db() as c:
  r=c.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone()
  source_job=c.execute('SELECT request_json,mode FROM jobs WHERE id=?',(run_id,)).fetchone()
 if not r or not source_job:raise HTTPException(404,'Сохраненный запуск не найден')
 result=json.loads(r['result'])
 if result.get('mode') not in ('codex_cli','ollama','openai_compatible') or result.get('status')!='needs_revision':raise HTTPException(409,'Повторная коррекция доступна только реальному материалу со статусом needs_revision')
 request=json.loads(source_job['request_json']);job_id=str(uuid.uuid4());now=datetime.datetime.now(datetime.timezone.utc).isoformat()
 with db() as c:c.execute('INSERT INTO jobs(id,profile,lesson,mode,status,stage,progress,request_json,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(job_id,r['profile'],r['lesson'],source_job['mode'],'queued','revision',0,json.dumps(request,ensure_ascii=False),now,now))
 threading.Thread(target=_run_job,args=(job_id,r['profile'],r['lesson'],source_job['mode'],request,None,result),daemon=True).start()
 return {'job_id':job_id,'run_id':job_id,'status':'queued','progress':0,'revision_of':run_id}
@app.get('/api/runs')
def runs():
 with db() as c:rows=c.execute('SELECT id,profile,lesson,status,result,created FROM runs ORDER BY created DESC').fetchall()
 visible=[]
 for row in rows:
  result=json.loads(row['result'])
  if result.get('baseline_origin') in ('synthetic_demo','teacher_imported'):
   visible.append({'id':row['id'],'profile':row['profile'],'lesson':row['lesson'],'status':row['status'],'created':row['created'],'mode':result.get('mode'),'baseline_origin':result.get('baseline_origin')})
 return visible
@app.get('/api/jobs')
def jobs():
 with db() as c:return [dict(r) for r in c.execute('SELECT id,profile,lesson,mode,status,stage,progress,error,created,updated FROM jobs ORDER BY created DESC LIMIT 50')]
@app.get('/api/runs/{run_id}')
def run(run_id):
 with db() as c:
  r=c.execute('SELECT result FROM runs WHERE id=?',(run_id,)).fetchone()
  j=c.execute('SELECT id,status,stage,progress,error,result_json,updated FROM jobs WHERE id=?',(run_id,)).fetchone()
 if r:return json.loads(r['result'])
 if j:return {'run_id':run_id,'status':j['status'],'stage':j['stage'],'progress':j['progress'],'error':j['error'],'result':json.loads(j['result_json']) if j['result_json'] else None}
 raise HTTPException(404,'Прогон не найден')
@app.post('/api/runs/{run_id}/decision')
def decision(run_id,d:Decision):
 if d.decision not in ('approved','rejected'):raise HTTPException(400,'Решение должно быть approved/rejected')
 with db() as c:
  r=c.execute('SELECT result FROM runs WHERE id=?',(run_id,)).fetchone()
  if not r:raise HTTPException(404,'Прогон не найден')
  result=json.loads(r['result'])
  if d.decision=='approved':
   if result.get('mode') not in ('codex_cli','ollama','openai_compatible') or result.get('status')!='awaiting_human_review' or result.get('structural_issues') or not code_verification_matches(result):
    raise HTTPException(409,'Нельзя утвердить фикстуру или материал с неустранёнными замечаниями')
   verification=result.get('verification') or {}
   if verification.get('verdict')!='pass' or verification.get('issues'):
    raise HTTPException(409,'Не завершена независимая верификация')
  prior=c.execute('SELECT MAX(version) v FROM versions WHERE run_id=?',(run_id,)).fetchone()['v'] or 0
  c.execute('INSERT INTO versions(run_id,version,decision,created) VALUES(?,?,?,?)',(run_id,prior+1,d.decision,datetime.datetime.now(datetime.timezone.utc).isoformat()))
 return {'run_id':run_id,'version':prior+1,'decision':d.decision,'notes':d.notes}

@app.get('/api/runs/{run_id}/expert-review')
def get_expert_review(run_id):
 with db() as c:
  exists=c.execute('SELECT 1 FROM runs WHERE id=?',(run_id,)).fetchone()
  if not exists:raise HTTPException(404,'Сохранённый материал не найден')
  row=c.execute('SELECT * FROM expert_reviews WHERE run_id=? ORDER BY id DESC LIMIT 1',(run_id,)).fetchone()
 if not row:return {'run_id':run_id,'review':None,'weights':EXPERT_RUBRIC}
 value=dict(row);value['scores']=json.loads(value.pop('scores_json'));value['rationales']=json.loads(value.pop('rationales_json'))
 return {'run_id':run_id,'review':value,'weights':EXPERT_RUBRIC}

@app.post('/api/runs/{run_id}/expert-review')
def save_expert_review(run_id,review:ExpertReview):
 if set(review.scores)!=set(EXPERT_RUBRIC) or set(review.rationales)!=set(EXPERT_RUBRIC):
  raise HTTPException(422,'Заполните все шесть критериев и обоснований экспертной рубрики')
 if any(type(value) is not int or not 0<=value<=4 for value in review.scores.values()):raise HTTPException(422,'Оценка каждого критерия должна быть от 0 до 4')
 if any(len((review.rationales[key] or '').strip())<20 for key in EXPERT_RUBRIC):raise HTTPException(422,'Для каждого критерия требуется содержательное обоснование (не менее 20 символов)')
 if len(review.conclusion.strip())<20:raise HTTPException(422,'Добавьте итоговое экспертное заключение (не менее 20 символов)')
 with db() as c:
  row=c.execute('SELECT result FROM runs WHERE id=?',(run_id,)).fetchone()
  if not row:raise HTTPException(404,'Сохранённый материал не найден')
  result=json.loads(row['result']);fingerprint=code_fingerprint(result)
  weighted=sum(review.scores[key]*weight for key,weight in EXPERT_RUBRIC.items())/100
  created=datetime.datetime.now(datetime.timezone.utc).isoformat()
  cursor=c.execute('INSERT INTO expert_reviews(run_id,result_fingerprint,reviewer_role,scores_json,rationales_json,weighted_score,conclusion,created) VALUES(?,?,?,?,?,?,?,?)',
      (run_id,fingerprint,review.reviewer_role.strip() or 'Преподаватель',json.dumps(review.scores,ensure_ascii=False),json.dumps(review.rationales,ensure_ascii=False),weighted,review.conclusion.strip(),created))
  review_id=cursor.lastrowid
 return {'id':review_id,'run_id':run_id,'result_fingerprint':fingerprint,'reviewer_role':review.reviewer_role.strip() or 'Преподаватель','scores':review.scores,'rationales':review.rationales,'weighted_score':round(weighted,2),'conclusion':review.conclusion.strip(),'created':created,'weights':EXPERT_RUBRIC}

HTML=(ROOT/'static/index.html').read_text(encoding='utf-8')
