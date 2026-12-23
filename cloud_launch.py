#!/usr/bin/env python3
"""Offline, loopback-only preflight of an AI Module MAS workspace copy."""
import argparse, json, os, re, secrets, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, venv
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ENV=ROOT/'.venv-cloud'
ALLOWED_REQUIREMENTS=('fastapi>=0.110,<1','uvicorn>=0.30,<1','python-docx>=1.1,<2','httpx2>=2.18,<3')
def clean_env():
    keep={'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','TMPDIR','LANG','LC_ALL','HOME','USERPROFILE','SSL_CERT_FILE','SSL_CERT_DIR'}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',PIP_DISABLE_PIP_VERSION_CHECK='1',PIP_NO_INPUT='1')
    return env
def run(args,**kw):
    return subprocess.run([str(x) for x in args],cwd=ROOT,env=clean_env(),check=True,**kw)
def vpython():return ENV/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
def setup(args):
    if sys.version_info<(3,10):raise RuntimeError('Нужен Python 3.10+')
    for path in ('mas/__main__.py','mas/web.py','mas/demo.py','data/sample_baseline.json','data/sample_request.json','requirements.txt'):
        if not (ROOT/path).is_file():raise RuntimeError('Не найден '+path+'. Нужен полный проверенный архив приложения.')
    req=tuple(x.strip() for x in (ROOT/'requirements.txt').read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#'))
    if req!=ALLOWED_REQUIREMENTS:raise RuntimeError('Требования приложения изменились. Сначала проверьте зависимости и обновите список bootstrap.')
    if args.dev_host_deps and args.command!='check':raise RuntimeError('--dev-host-deps только локальная диагностика check.')
    if not vpython().is_file():venv.EnvBuilder(with_pip=True,system_site_packages=args.dev_host_deps).create(ENV)
    hostdeps='include-system-site-packages = true' in (ENV/'pyvenv.cfg').read_text(encoding='utf-8').lower()
    if hostdeps!=args.dev_host_deps:raise RuntimeError('Для смены режима venv используйте отдельную чистую копию проекта.')
    p=subprocess.run([str(vpython()),'-c','import fastapi,uvicorn,docx'],cwd=ROOT,env=clean_env(),capture_output=True)
    if p.returncode:
        pip=[vpython(),'-m','pip','--isolated','install','--only-binary=:all:','--no-input']
        if args.wheelhouse:
            wh=args.wheelhouse.resolve()
            if not wh.is_dir():raise RuntimeError('Доверенный wheelhouse не найден.')
            pip+=['--no-index','--find-links',str(wh)]
        elif args.install_pypi:pip+=['--index-url','https://pypi.org/simple']
        else:raise RuntimeError('Зависимостей нет. Используйте --wheelhouse PATH либо --install-pypi после разрешения установки с официального PyPI.')
        run(pip+list(ALLOWED_REQUIREMENTS))
    run([vpython(),'-c',"from importlib.metadata import version; import fastapi,uvicorn,docx; print('Dependencies:',*(k+'='+version(k) for k in ('fastapi','uvicorn','python-docx')))"])
    if not hostdeps:run([vpython(),'-m','pip','check'])
    else:print('DIAGNOSTIC ONLY: host dependency set, not clean install.')
    run([vpython(),'-m','mas','validate'])
def local_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def worker(args):
    if not args.nonce or not args.port:raise RuntimeError('Worker must be started by bootstrap')
    import uvicorn
    from fastapi.responses import JSONResponse,HTMLResponse
    from mas.web import app as inner
    HTML=(ROOT/'static/index.html').read_text(encoding='utf-8')
    snippets=[(ROOT/'static/app.js').read_text(encoding='utf-8')]
    node=shutil.which('node'); ui_ok=None
    ui_note='Node unavailable or no static JS; native UI not verified.'
    if node and snippets:
        results=[subprocess.run([node,'--check','--input-type=commonjs'],input=s,text=True,capture_output=True,timeout=10) for s in snippets]
        ui_ok=all(r.returncode==0 for r in results)
        ui_note='Static app.js parsed; no browser interaction test.' if ui_ok else 'Native UI JavaScript failed syntax check. Do not claim a working UI.'
    # Old builds contain unsafe DOM rendering and unverified native controls.
    # Do not expose native UI until a separate reviewed build.
    landing="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>AI Module MAS · предварительный стенд</title><body style="font:18px system-ui;max-width:760px;margin:50px auto;padding:24px"><h1>AI Module MAS</h1><p><strong>Предварительный закрытый стенд.</strong> Приложение запущено, но штатный интерфейс этой сборки еще не принят. Данный режим не вызывает LLM. Используйте <a href="/healthz">диагностику</a> для проверки сервиса. До завершения проверки интерфейса используйте текстовую инструкцию START_HERE.md.</p></body></html>"""
    async def guarded(scope,receive,send):
        if scope['type']!='http':return await inner(scope,receive,send)
        path=scope.get('path',''); method=scope['method']; headers=dict(scope.get('headers',[]))
        if method!='GET' and b'origin' in headers:
            origin=headers[b'origin'].decode(errors='replace');host=headers.get(b'host',b'').decode(errors='replace')
            if origin not in ('http://'+host,'https://'+host):
                return await JSONResponse({'detail':'Cross-origin write blocked'},status_code=403)(scope,receive,send)
        if path=='/healthz' and method=='GET':
            return await JSONResponse({'status':'ok','mode':'offline_demo_fixture','real_model_called':False,'nonce':args.nonce,'native_ui_ready':False,'native_ui_js_syntax_ok':ui_ok,'native_ui_note':ui_note})(scope,receive,send)
        if path=='/' and method=='GET':return await HTMLResponse(landing)(scope,receive,send)
        if path=='/api/providers' and method=='GET':
            return await JSONResponse({'ollama_models':[],'api_configured':False,'api_key_present':False,'mode':'offline_demo_fixture'})(scope,receive,send)
        allow_get=(path in ('/api/module','/api/profiles','/api/runs') or re.fullmatch(r'/api/(?:runs|jobs)/[a-fA-F0-9-]{36}',path))
        if method=='GET' and allow_get:return await inner(scope,receive,send)
        if method=='POST' and path in ('/api/profiles','/api/runs'):
            try:
                chunks=[];size=0
                while True:
                    message=await receive()
                    if message['type']!='http.request':raise ValueError()
                    b=message.get('body',b'');size+=len(b)
                    if size>65536:raise ValueError()
                    chunks.append(b)
                    if not message.get('more_body',False):break
                body=b''.join(chunks); data=json.loads(body)
                if not isinstance(data,dict):raise ValueError()
                if path=='/api/runs' and (data.get('mode')!='demo' or data.get('evidence') is not None):raise ValueError()
                if path=='/api/profiles' and set(data)-{'name','domain','constraints'}:raise ValueError()
            except Exception:
                return await JSONResponse({'detail':'Только демонстрационные запросы с ограниченным набором полей.'},status_code=400)(scope,receive,send)
            sent=False
            async def repeated_receive():
                nonlocal sent
                if sent:return {'type':'http.disconnect'}
                sent=True;return {'type':'http.request','body':body,'more_body':False}
            return await inner(scope,repeated_receive,send)
        return await JSONResponse({'detail':'Недоступно в demo-only режиме'},status_code=403)(scope,receive,send)
    uvicorn.run(guarded,host='127.0.0.1',port=args.port,log_level='warning',access_log=False)
def fetch(url,body=None):
    req=urllib.request.Request(url,method='POST' if body is not None else 'GET',headers={'Content-Type':'application/json'},data=(json.dumps(body).encode() if body is not None else None))
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req,timeout=3) as r:
        raw=r.read(1024*1024)
        return json.loads(raw) if r.headers.get('Content-Type','').startswith('application/json') else raw
def test_block(base,path,body):
    try:fetch(base+path,body)
    except urllib.error.HTTPError as ex:
        if ex.code not in (400,403):raise
        return
    raise RuntimeError('Rejected operation unexpectedly succeeded: '+path)
def start(args):
    nonce=secrets.token_hex(16); port=args.port or local_port();base=f'http://127.0.0.1:{port}'
    proc=subprocess.Popen([str(vpython()),str(Path(__file__).resolve()),'_worker','--port',str(port),'--nonce',nonce],cwd=ROOT,env=clean_env())
    try:
        until=time.monotonic()+30
        while True:
            if proc.poll() is not None:raise RuntimeError('Сервер остановился до health check.')
            try:
                health=fetch(base+'/healthz')
                if health.get('nonce')==nonce:break
            except (OSError,ValueError):pass
            if time.monotonic()>until:raise RuntimeError('Health check timeout')
            time.sleep(.25)
        assert health['mode']=='offline_demo_fixture' and health['real_model_called'] is False
        module=fetch(base+'/api/module');assert module.get('competencies') and module.get('pairs')
        providers=fetch(base+'/api/providers');assert providers['mode']=='offline_demo_fixture' and not providers['api_configured']
        assert b'AI Module MAS' in fetch(base+'/')
        print('HEALTH:',json.dumps(health|{'nonce':'not displayed'},ensure_ascii=False),flush=True)
        if args.command=='check':
            label='Synthetic smoke '+nonce[:8]
            fetch(base+'/api/profiles',{'name':label,'domain':'Синтетический пример','constraints':['No production data']})
            lesson=next((x['practice_id'] for x in module['pairs'] if x.get('practice_id')=='ЛР2'),module['pairs'][0]['practice_id'])
            for mode in ('codex','api','ollama'):test_block(base,'/api/runs',{'profile':label,'lesson_id':lesson,'mode':mode})
            res=fetch(base+'/api/runs',{'profile':label,'lesson_id':lesson,'mode':'demo'})
            job_id=res['job_id']; until=time.monotonic()+15
            while True:
                state=fetch(base+'/api/jobs/'+job_id)
                if state.get('result'):break
                if state.get('status') in ('failed','cancelled') or time.monotonic()>until:raise RuntimeError('Demo job failed')
                time.sleep(.1)
            res=state['result'];assert res['approved'] is False and res['trace']
            test_block(base,'/api/runs/'+job_id+'/decision',{'decision':'approved','notes':'blocked'})
            print('CHECK OK: health, module, demo fixture, real-provider and approval denial. Browser UI NOT accepted.',flush=True)
        else:
            print('Приватный loopback:',base,'; используйте только встроенную закрытую preview среду, если такая возможность подтверждена.',flush=True)
            print('Сервис временный; остановить Ctrl+C. Нет публичной ссылки.',flush=True)
            if proc.wait():raise RuntimeError('Server exited unexpectedly')
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
def main():
    p=argparse.ArgumentParser(description='AI Module MAS: безопасный запуск из архивной копии в рабочем пространстве.')
    p.add_argument('command',choices=['check','serve','_worker'],nargs='?',default='check')
    dep=p.add_mutually_exclusive_group();dep.add_argument('--wheelhouse',type=Path);dep.add_argument('--install-pypi',action='store_true');dep.add_argument('--dev-host-deps',action='store_true',help='Только диагностика в новой scratch-копии, использует host packages')
    p.add_argument('--port',type=int);p.add_argument('--nonce',help=argparse.SUPPRESS)
    args=p.parse_args()
    if args.port is not None and not 1024<=args.port<=65535:p.error('port must be 1024..65535')
    if args.command=='_worker':return worker(args)
    setup(args);start(args)
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('Остановлено.')
    except Exception as e:print('STOP:',e,file=sys.stderr);sys.exit(1)
