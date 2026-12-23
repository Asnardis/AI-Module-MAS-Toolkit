"""Deterministic change analysis and human-review draft generation."""
import hashlib,difflib,datetime,json

def make_snapshot(source_id,url,content,kind='public'):
 raw=content.encode('utf-8');return {'source_id':source_id,'url':url,'kind':kind,'captured_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'content':content}

def analyze_change(old,new,materials):
 diff=''.join(difflib.unified_diff(old['content'].splitlines(True),new['content'].splitlines(True),fromfile=old['sha256'],tofile=new['sha256']))
 changed=old['sha256']!=new['sha256']; terms=('scikit-learn','sklearn','LogisticRegression','precision','recall','F1','machine learning')
 impact=[]
 for m in materials:
  text=json.dumps(m,ensure_ascii=False).lower()
  matched=[t for t in terms if t.lower() in text]
  if matched:impact.append({'material_id':m.get('material_id','unknown'),'title':m.get('title',''), 'matched_terms':matched})
 significant=changed and len(diff.strip())>20 and bool(impact)
 return {'classification':'real_source_comparison' if new.get('kind')=='public' else 'experimental_synthetic','source_id':new['source_id'],'source_url':new['url'],'captured_at':new['captured_at'],'old_sha256':old['sha256'],'new_sha256':new['sha256'],'changed':changed,'significant':significant,'impact':impact,'diff':diff,'update_proposal':{'status':'draft_only' if significant else 'no_action','rationale':'Detected a version/documentation difference intersecting terms used by teaching materials. Validate API compatibility and context before editing; no dependency upgrade is implied.','suggested_actions':['Check that the exercise APIs and code example remain compatible with the new release.','Update version requirements and links only after teacher review.','Rerun the isolated code example and record the environment.'] if significant else []},'approved':False}

def experimental_change(old,new,materials):
 changed=dict(new);changed.update(kind='experimental_synthetic',content=new['content']+'\nEXPERIMENTAL TEST CHANGE: release-note statement revised for deterministic monitoring validation.');raw=changed['content'].encode();changed['sha256']=hashlib.sha256(raw).hexdigest();changed['captured_at']=datetime.datetime.now(datetime.timezone.utc).isoformat();return analyze_change(old,changed,materials)
