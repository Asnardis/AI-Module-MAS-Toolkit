"""Package a saved run as readable Markdown and DOCX."""
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from .core import ROOT


def _render_value(value):
    if isinstance(value, Mapping):
        output = []
        for key, item in value.items():
            output.append(f'**{key}:**')
            output.extend(_render_value(item))
        return output
    if isinstance(value, list):
        output = []
        for item in value:
            if isinstance(item, (dict, list)):
                output.append('-')
                output.extend('  ' + line for line in _render_value(item))
            else:
                output.append('- ' + str(item))
        return output
    return [str(value)]


def pack(path, label):
    source = Path(path)
    result = json.loads(source.read_text(encoding='utf-8'))
    output = ROOT / 'deliverables' / label
    output.mkdir(parents=True, exist_ok=True)
    material = result.get('material', {})
    lines = [f"# {material.get('title', label)}", '',
             f"Режим: {result.get('mode')} · статус: {result.get('status')} · утверждено: {result.get('approved', False)}", '']
    sections = [('goal','Цель'),('tasks','Задачи'),('methodology','Методические указания'),('data','Исходные данные'),
                ('code_example','Программный пример'),('expected_results','Ожидаемые результаты'),('questions','Контрольные вопросы'),
                ('rubric','Критерии оценивания'),('competencies','Соответствие компетенциям'),('safety','Безопасность'),('revision_notes','Замечания и исправления')]
    for key, title in sections:
        if material.get(key) is None:
            continue
        lines += [f'## {title}', ''] + _render_value(material[key]) + ['']
    lines += ['## Критика и независимая верификация', '',
              f"Замечаний критика: {len(result.get('critic', {}).get('issues', []))}.",
              f"Вердикт верификатора: {result.get('verification', {}).get('verdict', 'нет данных')}.", '']
    for issue in result.get('verification', {}).get('issues', []):
        lines.append('- ' + str(issue))
    lines += ['', '## Детерминированные проверки', '']
    lines += ['- ' + str(issue) for issue in result.get('structural_issues', [])] or ['- Структурные замечания не обнаружены.']
    code = result.get('code_verification', {})
    lines += ['', '## Исполнение программного примера', '',
              f"Статус: **{code.get('status', 'untested')}** — {code.get('reason', 'изолированный запуск не приложен.')}", '',
              f"- SHA-256 исходного кода: `{code.get('original_code_sha256', 'не указан')}`.",
              f"- SHA-256 текущего кода: `{code.get('current_code_sha256', 'не указан')}`.",
              f"- SHA-256 версии, реально проверенной runner: `{code.get('validated_code_sha256') or 'нет'}`.",
              f"- Runner: {code.get('runner') or 'не запускался'}; exit code: {code.get('exit_code') if code.get('exit_code') is not None else 'нет'}.",
              f"- stdout: {code.get('stdout') or '(пусто)'}; stderr: {code.get('stderr') or '(пусто)'}.", '',
              '## Происхождение', '',
              f"- Основа: `{result.get('baseline_origin', 'не указана')}`; версия `{result.get('baseline_version', 'не указана')}`.",
              f"- SHA-256 основы: `{result.get('baseline_sha256', 'не указан')}`.",
              f"- Evidence ID: {', '.join(material.get('evidence_ids', [])) or 'не заданы'}.",
              f"- Файл результата: `deliverables/{label}/material.md`; трасса: `deliverables/{label}/trace.json`.", '',
              'Это сохранённый результат. Преподаватель принимает решение отдельно; синтетическая фикстура не является результатом LLM.']
    (output / 'run.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'material.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (output / 'trace.json').write_text(json.dumps(result.get('trace', []), ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        from docx import Document
        document = Document()
        document.add_heading(str(material.get('title', label)), 0)
        for line in lines[2:]:
            if line.startswith('## '):
                document.add_heading(line[3:], 1)
            elif line.startswith('- '):
                document.add_paragraph(line[2:], style='List Bullet')
            elif line.strip():
                document.add_paragraph(line)
        document.save(output / 'material.docx')
    except ImportError:
        pass
    return output


if __name__ == '__main__':
    print(pack(sys.argv[1], sys.argv[2]))
