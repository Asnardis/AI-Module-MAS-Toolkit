"""Deterministic, explicitly non-LLM fixture and synthetic dataset generators."""
import csv,json,random
from .core import ROOT,load_json,adapt,active_baseline

def request_for_profile(profile):
    return load_json(ROOT/('data/machinery_sample/request.json' if 'машин' in profile.casefold() else 'data/sample_request.json'))

def demo_provider(role,instruction,data):
    pair=data['context']['pair'];refs=[e['id'] for e in data['context']['evidence']]
    profile=data['context'].get('profile','Синтетический пример')
    domain=data['context'].get('domain_context','')
    machinery='машин' in (profile+' '+domain).casefold()
    if role=='researcher':
        return {'evidence_ids':refs,'findings':['Использованы только локальные искусственные данные из паспорта набора.'],
                'uncertainties':['Фикстура не подтверждает факты о реальных организациях, людях или оборудовании.']}
    if role=='methodist':
        return {'competence_ids':pair['competencies'],'evidence_ids':refs,
                'outcomes':['Проверить структуру источников и уникальность ключа.','Объединить таблицы и сравнить модели на holdout.'],
                'plan':['Изучить паспорт набора','Проверить пропуски и ключи','Объединить таблицы','Сравнить baseline и LogisticRegression','Описать ограничения синтетических данных']}
    if role in ('developer','reviser'):
        if machinery:
            data_paths=['data/machinery_sample/measurements.csv','data/machinery_sample/components.csv']
            code='python data/machinery_sample/reference.py'
            tasks=['Проверить схемы и уникальность sample_id в двух CSV.','Объединить измерения и справочник компонентов связью one-to-one.','Сравнить majority baseline и LogisticRegression на фиксированном holdout.','Объяснить, почему искусственная метка не является выводом о неисправности машины.']
            steps=['Прочитать паспорт автономного синтетического набора.','Подсчитать пропуски, дубликаты ключа и несопоставленные строки.','Проверить validate="one_to_one" при соединении таблиц.','Зафиксировать split и сравнить precision, recall и F1.','Отдельно перечислить ограничения пороговой метки и переноса на реальное оборудование.']
            expected=['80 синтетических строк после объединения; unmatched=0.','Таблица метрик двух моделей на одном фиксированном holdout.','Пояснение, что числа не описывают реальную машину.']
            questions=['Какая ошибка возникает при неуникальном sample_id?','Почему метрика на искусственной пороговой метке не подтверждает диагностику реального оборудования?','Чем baseline полезен при сравнении модели?']
            rubric=['Качество проверки и объединения данных — 25%.','Воспроизводимое сравнение моделей — 30%.','Интерпретация метрик и ограничений — 25%.','Безопасность и отказ от производственных выводов — 20%.']
            safety='Только искусственные таблицы. Не подключать оборудование и не использовать результат для контроля, ремонта или вывода о состоянии реальной машины.'
            context='Автономный синтетический пример машиностроения с вымышленными измерениями.'
        else:
            data_paths=['data/lab2/events.csv','data/lab2/asset_context.csv']
            code='python data/lab2/reference.py'
            tasks=['Проверить поля, пропуски, дубликаты и ключ event_id.','Объединить две искусственные таблицы.','Сравнить majority baseline и LogisticRegression на фиксированном holdout.','Описать ограничения смешанного синтетического набора и не переносить результат на реальные системы.']
            steps=['Прочитать паспорт смешанного синтетического набора.','Проверить ключи и качество двух искусственных таблиц.','Сравнить модели на фиксированном holdout.','Объяснить, почему учебная метка не является реальным прогнозом ИБ.']
            expected=['Сводка проверки ключей, пропусков и unmatched строк.','Таблица метрик двух моделей.','Ограничения синтетической фикстуры.']
            questions=['Как дубликат ключа влияет на merge?','Почему accuracy может скрывать пропуски положительного класса?','Почему синтетические значения не подтверждают качество реальной системы?']
            rubric=['Проверка и объединение данных — 25%.','Воспроизводимое сравнение — 30%.','Интерпретация и ограничения — 25%.','Безопасность данных — 20%.']
            safety='Смешанный набор полностью синтетический; это не production telemetry и не benchmark кибербезопасности. Не использовать реальные журналы или персональные данные.'
            context='Смешанный синтетический учебный пример; не производственные security-события.'
        return {'title':f'{profile}: {pair["practice_title"]}','goal':'Проверить данные, выполнить воспроизводимое объединение и сравнить простой baseline с классической моделью на учебном holdout.',
                'tasks':tasks,'methodology':steps,'data':data_paths,'code_example':{'language':'python','code':code},
                'expected_results':expected,'questions':questions,'rubric':rubric,'competencies':pair['competencies'],
                'competence_ids':pair['competencies'],'evidence_ids':refs,'safety':safety,
                'revision_notes':['Фикстура сохраняет идентификаторы компетенций активной учебной модели.'],
                'domain_context':context}
    if role=='critic':return {'evidence_ids':refs,'issues':[],'strengths':['Синтетический статус и предметные ограничения указаны явно.']}
    if role=='verifier':return {'evidence_ids':refs,'verdict':'pass','issues':[],'checks':['Проверена только структура фикстуры; семантическая истинность и методическое качество этим не подтверждаются.']}
    return {'evidence_ids':refs,'verdict':'revise','issues':['Неизвестный этап фикстуры']}

def build_demo(out='outputs/demo_run.json',profile='Информационная безопасность · синтетический пример'):
    base=active_baseline();req=request_for_profile(profile);req['profile']=profile;req['lesson_id']=base['pairs'][0]['practice_id']
    result=adapt(base,req,demo_provider);result['mode']='offline_demo_fixture';result['demo_notice']='Офлайн фикстура. Вызов модели не выполнялся.'
    path=ROOT/out;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result

def dataset(directory='data/lab2'):
    out=ROOT/directory;out.mkdir(parents=True,exist_ok=True);rng=random.Random(2412);events=[];assets=[]
    for i in range(120):
        target=int(i%5==0 or i%13==0);event=f'E{i:04}'
        events.append({'event_id':event,'hour':(i*7)%24,'failed_logins':rng.randint(5,18) if target else rng.randint(0,4),'bytes_out':rng.randint(1200,9000) if target else rng.randint(100,3000),'target':target})
        assets.append({'event_id':event,'asset_group':['workstation','server','lab'][i%3],'criticality':1+i%3,'vibration_rms':round(0.1+rng.random()*0.8+(target*1.1),3)})
    for filename,rows in [('events.csv',events),('asset_context.csv',assets)]:
        with (out/filename).open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    (out/'DATASET.md').write_text('# Смешанный синтетический учебный набор\n\n120 искусственных строк, seed=2412; не production telemetry и не benchmark. Для отдельного машиностроительного примера см. `data/machinery_sample/`.\n',encoding='utf-8')
    return out
