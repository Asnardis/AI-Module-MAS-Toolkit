"""Rebuild the human-readable DOCX and factual run record for this sample."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from docx import Document

ROOT = Path(__file__).parent


def sha256(path):
    # Git/Windows may check out text with CRLF; hash canonical source text.
    content = path.read_text(encoding='utf-8').replace('\r\n', '\n').replace('\r', '\n').encode('utf-8')
    return hashlib.sha256(content).hexdigest()


def build_docx():
    document = Document()
    for raw in (ROOT / 'material.md').read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if line.startswith('# '):
            document.add_heading(line[2:], 0)
        elif line.startswith('## '):
            document.add_heading(line[3:], 1)
        elif line.startswith('### '):
            document.add_heading(line[4:], 2)
        elif line.startswith('- '):
            document.add_paragraph(line[2:], style='List Bullet')
        elif line and not line.startswith('```'):
            document.add_paragraph(line)
    document.save(ROOT / 'material.docx')


def build_verification():
    command = [sys.executable, str(ROOT / 'reference.py')]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10, check=False)
    stdout = completed.stdout.replace('\r\n', '\n').strip()
    checks = {
        'exit_code_zero': completed.returncode == 0,
        'expected_join_count': 'joined_rows=80' in stdout,
        'zero_unmatched': 'unmatched_measurements=0 unmatched_components=0' in stdout,
        'majority_metrics_present': 'majority:' in stdout,
        'logistic_metrics_present': 'logistic:' in stdout,
        'synthetic_scope_warning': 'synthetic teaching data only' in stdout,
    }
    result = {
        'sample_kind': 'self_authored_synthetic_teaching_example',
        'command': 'python reference.py',
        'python': sys.version.split()[0],
        'exit_code': completed.returncode,
        'stdout': stdout,
        'stderr': completed.stderr.replace('\r\n', '\n').strip(),
        'checks': checks,
        'all_checks_passed': all(checks.values()),
        'sha256_lf_normalized': {name: sha256(ROOT / name) for name in ('reference.py', 'measurements.csv', 'components.csv')},
        'model_verdict': None,
        'teacher_expert_review': None,
        'teacher_approval': False,
        'engineering_review': 'A documented code/data/scope inspection by the implementer; not independent human expertise or a methodological approval.',
        'limits': ['Fully synthetic threshold label; no real machine observations.', 'Not validated for industrial inference, diagnostics, safety, maintenance, personnel or operational decisions.'],
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    }
    (ROOT / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if not result['all_checks_passed']:
        raise SystemExit('Reference run did not satisfy its deterministic evidence checks')


if __name__ == '__main__':
    build_verification()
    build_docx()
    print(ROOT)
