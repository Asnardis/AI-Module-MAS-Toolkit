import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from mas import core, web


def canonical_shape():
    competence_ids = [f'КЭ{i}' for i in range(1, 13)] + [f'КЗ{i}' for i in range(1, 6)]
    practice_ids = [f'ЛР{i}' for i in range(1, 10)] + [f'МК{i}' for i in range(1, 4)]
    return {
        'version': 'isolated-import-test',
        'source_kind': 'test_only',
        'title': 'Generated validator test shape',
        'goals': ['Test structure only'],
        'hours': {'total': 108, 'contact': 48, 'self_study': 60, 'credits': 3, 'each_class': 2},
        'competencies': {key: 'Synthetic test description' for key in competence_ids},
        'pairs': [
            {'lecture_id': f'Л{i}', 'practice_id': practice_ids[i - 1], 'practice_title': f'Test {i}',
             'contact_hours': 4, 'competencies': [f'КЭ{i}', f'КЗ{((i - 1) % 5) + 1}']}
            for i in range(1, 13)
        ],
    }


class ImportTests(unittest.TestCase):
    def test_import_validates_teacher_json_and_restore_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / 'ui.sqlite3'
            imported = Path(directory) / 'imported.json'
            with patch.object(web, 'DB', db_path), patch.object(web, 'IMPORTED_BASELINE', imported), patch.object(core, 'IMPORTED_BASELINE', imported):
                web.init()
                with TestClient(web.app) as client:
                    result = client.post('/api/module/import', json=canonical_shape())
                    self.assertEqual(result.status_code, 200)
                    self.assertEqual(client.get('/api/module').json()['active_origin'], 'teacher_imported')
                    self.assertEqual(client.post('/api/module/restore-sample').status_code, 200)
                    self.assertEqual(client.get('/api/module').json()['active_origin'], 'synthetic_demo')

    def test_synthetic_sample_cannot_be_falsely_imported_as_canon(self):
        with TestClient(web.app) as client:
            sample = json.loads((web.ROOT / 'data/sample_baseline.json').read_text(encoding='utf-8'))
            self.assertEqual(client.post('/api/module/import', json=sample).status_code, 422)


if __name__ == '__main__':
    unittest.main()
