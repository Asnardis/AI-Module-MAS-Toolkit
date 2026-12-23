"""Portable CLI. The web service is loopback-only unless an explicit safe proxy is used."""
import argparse
import json
from pathlib import Path

from .core import ROOT, active_baseline, load_json, validate_baseline, snapshot, monitor, revise_saved
from .provider import OpenAICompatible, OllamaProvider, CodexCLIProvider, probe_ollama
from .demo import build_demo, dataset


def main(argv=None):
    parser=argparse.ArgumentParser(description='AI Module MAS · локальный инструмент преподавателя')
    parser.add_argument('command',choices=['health','validate','adapt','revise','demo','dataset','snapshot','monitor','providers','serve'])
    parser.add_argument('--request',default=str(ROOT/'data/sample_request.json'))
    parser.add_argument('--input',default='outputs/run.json')
    parser.add_argument('--output',default='outputs/run.json')
    parser.add_argument('--source')
    parser.add_argument('--old')
    parser.add_argument('--new')
    parser.add_argument('--provider',choices=['ollama','api','codex','demo'],default='codex')
    parser.add_argument('--port',type=int,default=8000)
    args=parser.parse_args(argv)
    base=active_baseline()
    validate_baseline(base)

    if args.command=='health':
        provider_state='configured' if __import__('os').getenv('MAS_API_URL') and __import__('os').getenv('MAS_MODEL') else 'not_configured'
        result={'status':'ok','canon_origin':'teacher_imported' if base.get('source_kind')!='synthetic_demo' else 'synthetic_demo','canon_version':base['version'],'pairs':len(base['pairs']),'api_provider':provider_state,'bind_default':'127.0.0.1'}
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    if args.command=='validate':
        print(f"OK: {len(base['competencies'])} competencies, {len(base['pairs'])} lesson pairs, {base['hours']['contact']} contact hours, {base['hours']['total']} total hours; origin={'synthetic_demo' if base.get('source_kind')=='synthetic_demo' else 'teacher_imported'}")
    elif args.command=='adapt':
        factory={'ollama':OllamaProvider,'api':OpenAICompatible,'codex':CodexCLIProvider,'demo':None}[args.provider]
        provider=__import__('mas.demo',fromlist=['demo_provider']).demo_provider if factory is None else factory()
        request=load_json(args.request)
        result=__import__('mas.core',fromlist=['adapt']).adapt(base,request,provider)
        output=ROOT/args.output;output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(result['status'],output)
    elif args.command=='revise':
        factory={'ollama':OllamaProvider,'api':OpenAICompatible,'codex':CodexCLIProvider}[args.provider]
        result=revise_saved(load_json(ROOT/args.input),load_json(ROOT/args.request),factory())
        output=ROOT/args.output;output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(result['status'],output)
    elif args.command=='demo':print(build_demo(args.output)['status'])
    elif args.command=='dataset':print(dataset())
    elif args.command=='snapshot':print(json.dumps(snapshot(args.source),ensure_ascii=False,indent=2))
    elif args.command=='monitor':
        result=monitor(load_json(args.old),load_json(args.new));output=ROOT/'outputs/monitor.json';output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(result['status'],output)
    elif args.command=='providers':
        try:print(json.dumps({'ollama':probe_ollama()},ensure_ascii=False,indent=2))
        except Exception as error:print(json.dumps({'ollama_error':str(error)},ensure_ascii=False))
        import os
        print('Compatible API configured:',bool(os.getenv('MAS_API_URL') and os.getenv('MAS_MODEL')))
    elif args.command=='serve':
        import uvicorn
        uvicorn.run('mas.web:app',host='127.0.0.1',port=args.port)
    return 0


if __name__=='__main__':raise SystemExit(main())
