"""Real Chromium UI smoke using only the deterministic synthetic fixture."""
from pathlib import Path
import os, shutil
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs' / 'smoke_screenshots'
BASE = os.environ.get('MAS_SMOKE_URL', 'http://127.0.0.1:8015')

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'))
        page = browser.new_page(viewport={'width': 1280, 'height': 900}, device_scale_factor=1)
        page.on('console', lambda message: failures.append('console: ' + message.text) if message.type == 'error' else None)
        page.on('pageerror', lambda error: failures.append('pageerror: ' + str(error)))
        page.goto(BASE, wait_until='networkidle')
        page.get_by_role('heading', name='Адаптация занятия').wait_for()
        # Controlled network fixtures exercise visible error and empty states.
        page.route('**/healthz', lambda route: route.fulfill(status=200, content_type='application/json', body='{controlled invalid JSON'))
        page.reload(wait_until='networkidle')
        page.locator('#global-error').wait_for(state='visible')
        page.unroute('**/healthz')
        page.get_by_role('button', name='Повторить загрузку').click()
        page.get_by_text('Локальный сервис готов').wait_for()
        page.route('**/api/deliverables', lambda route: route.fulfill(status=200, content_type='application/json', body='[]'))
        page.reload(wait_until='networkidle')
        page.get_by_role('link', name='Материалы и история').click()
        page.locator('#materials-empty').wait_for(state='visible')
        page.unroute('**/api/deliverables')
        page.reload(wait_until='networkidle')
        page.get_by_role('link', name='Адаптация').click()
        page.get_by_role('heading', name='Адаптация занятия').wait_for()
        assert page.get_by_label('Название источника').is_visible()
        assert page.get_by_label('URL или путь к файлу').is_visible()
        page.locator('#profile-select').select_option(label='Машиностроение · синтетический образец')
        page.get_by_text('data/machinery_sample/measurements.csv', exact=False).wait_for()
        page.locator('#profile-select').select_option(label='Информационная безопасность · синтетический пример')
        page.get_by_text('data/lab2/events.csv', exact=False).wait_for()
        page.locator('#source-name').fill('Проверка формы источника')
        page.locator('#source-locator').fill('data/lab2/extra.csv')
        page.locator('#source-description').fill('Временный синтетический источник теста')
        page.locator('#source-scope').fill('Без внешних и личных данных')
        page.get_by_role('button', name='Добавить источник').click()
        page.get_by_text('Проверка формы источника').wait_for()
        page.screenshot(path=str(OUT / 'sources-1280.png'), full_page=True)
        page.get_by_role('button', name='Удалить источник Проверка формы источника').click()
        page.screenshot(path=str(OUT / 'adaptation-1280.png'), full_page=True)
        for width, name in [(768, 'tablet'), (390, 'mobile')]:
            page.set_viewport_size({'width': width, 'height': 844})
            page.wait_for_timeout(150)
            dimensions = page.evaluate('({width: innerWidth, scroll: document.documentElement.scrollWidth})')
            assert dimensions['scroll'] <= dimensions['width'], f'horizontal overflow at {width}: {dimensions}'
            page.screenshot(path=str(OUT / f'adaptation-{width}.png'), full_page=True)
        page.set_viewport_size({'width': 1280, 'height': 900})
        page.get_by_role('link', name='Модули').click()
        page.get_by_role('heading', name='Модуль и компетенции').wait_for()
        page.get_by_role('link', name='Мониторинг').click()
        page.get_by_role('button', name='Открыть отчёт').click()
        page.locator('#monitoring-detail').wait_for(state='visible')
        page.get_by_role('link', name='Настройки').click()
        page.locator('#settings-list').wait_for(state='visible')
        page.get_by_role('link', name='Материалы и история').click()
        page.get_by_text('Офлайн демонстрация', exact=False).first.wait_for()
        page.get_by_role('link', name='Скачать DOCX').first.wait_for()
        page.screenshot(path=str(OUT / 'materials-1280.png'), full_page=True)
        with page.expect_download() as download:
            page.get_by_role('link', name='Скачать DOCX').first.click()
        assert download.value.suggested_filename.endswith('.docx')
        page.get_by_role('link', name='Адаптация').click()
        page.locator('#mode-select').select_option('demo')
        page.get_by_role('button', name='Запустить агентный цикл').click()
        page.get_by_role('heading', name='Проект материала').wait_for(timeout=10000)
        assert page.locator('#approve-run').is_disabled()
        assert 'фикстура' in page.locator('#approval-blockers').inner_text().lower()
        page.get_by_text('Независимая экспертная оценка', exact=False).click()
        page.screenshot(path=str(OUT / 'expert-review-1280.png'), full_page=True)
        for criterion in ['competencies_objectives','methodology','domain_fit','reproducibility','assessment','safety_ethics']:
            page.locator(f'#expert-reason-{criterion}').fill('Наблюдаемые данные и их связь с этим критерием оценивания.')
        page.locator('#expert-conclusion').fill('Материал подходит только для просмотра синтетической фикстуры.')
        page.get_by_role('button', name='Сохранить экспертную оценку').click()
        page.get_by_text('Сохранено: 0.00 из 4.').wait_for()
        assert page.locator('#approve-run').is_disabled(), 'expert rubric must not approve or alter model status'
        page.screenshot(path=str(OUT / 'material-1280.png'), full_page=True)
        page.screenshot(path=str(OUT / 'synthetic-result-1280.png'), full_page=True)
        # A controlled job response makes the cancel control observable without an LLM call.
        cancelled = {'value': False}
        page.route('**/api/runs', lambda route: route.fulfill(status=200, content_type='application/json', body='{"job_id":"ui-cancel-smoke","status":"queued","progress":0}'))
        def fake_job(route):
            if route.request.method == 'POST':
                cancelled['value'] = True
                route.fulfill(status=200, content_type='application/json', body='{"job_id":"ui-cancel-smoke","status":"cancelled"}')
            else:
                status = 'cancelled' if cancelled['value'] else 'queued'
                route.fulfill(status=200, content_type='application/json', body='{"id":"ui-cancel-smoke","status":"' + status + '","stage":"queued","progress":0,"partial_trace":[],"result":null}')
        page.route('**/api/jobs/ui-cancel-smoke**', fake_job)
        page.get_by_role('button', name='Запустить агентный цикл').click()
        page.locator('#cancel-job').wait_for(state='visible')
        page.locator('#cancel-job').click()
        page.get_by_text('Запрос отмены сохранён', exact=False).wait_for()
        page.unroute('**/api/runs')
        page.unroute('**/api/jobs/ui-cancel-smoke**')
        page.get_by_role('link', name='Адаптация').focus()
        page.keyboard.press('Tab')
        assert page.evaluate('document.activeElement !== document.body')
        assert not failures, '\n'.join(failures)
        print('browser=chromium; widths=1280,768,390; horizontal_overflow=none; console_errors=0; page_errors=0; synthetic_workflow=passed; source/material/expert_screenshots=written; approval=blocked; docx_download=passed; navigation=passed; controlled_error_empty_cancel_states=passed')
        browser.close()

if __name__ == '__main__':
    main()
