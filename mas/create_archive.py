"""Build a clean source archive without teacher-supplied or runtime files."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from .core import ROOT

INCLUDE = ['README.md', 'LICENSE', 'requirements.txt', '.gitignore', '.github/workflows/ci.yml', 'mas', 'tests', 'docs', 'sources/README.md', 'static', 'llm-kit', 'data/sample_baseline.json', 'data/sample_request.json', 'data/lab2', 'data/machinery_sample', 'deliverables/synthetic_sample/material.md', 'deliverables/synthetic_sample/material.docx', 'deliverables/synthetic_sample/run.json', 'deliverables/engineering_verified_machinery', 'deliverables/monitoring_synthetic_experiment.json', 'portable', 'CLOUD_START.md', 'README_CLOUD.md', 'GIGA_COWORK_IMPORT.md', 'START_HERE.md', 'GigaCowork_SKILL.md', 'AI_Module_MAS_GigaCowork_Skill.zip', 'cloud_launch.py']
EXCLUDE_PARTS = {'.git', '__pycache__', '.venv', '.venv-cloud', 'outputs'}
EXCLUDE_NAMES = {'.env', 'mas.sqlite3', 'imported_baseline.json'}
EXCLUDE_SUFFIXES = {'.pyc', '.pyo', '.pdf'}
EXCLUDE_PATHS = {'mas/compare.py', 'mas/monitor_demo.py', 'mas/verify_generated_code.py',
                 'deliverables/synthetic_live_m2/run.json', 'deliverables/synthetic_live_m2/trace.json'}


def build():
    target = ROOT / 'outputs' / 'AI_Module_MAS_review.zip'
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, 'w', ZIP_DEFLATED, compresslevel=7) as archive:
        for relative in INCLUDE:
            path = ROOT / relative
            if not path.exists():
                continue
            entries = [path] if path.is_file() else path.rglob('*')
            for entry in entries:
                if not entry.is_file():
                    continue
                rel = entry.relative_to(ROOT)
                if rel.as_posix() in EXCLUDE_PATHS:
                    continue
                if any(part in EXCLUDE_PARTS for part in rel.parts):
                    continue
                if entry.name in EXCLUDE_NAMES or entry.suffix.lower() in EXCLUDE_SUFFIXES:
                    continue
                archive.write(entry, Path('AI_Module_MAS') / rel)
    return target


if __name__ == '__main__':
    print(build())
