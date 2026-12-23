(() => {
  'use strict';

  const state = { module: null, currentJob: null, currentResult: null, pollTimer: null, selectedFile: null, evidence: [] };
  const el = (id) => document.getElementById(id);
  const by = (selector, root = document) => [...root.querySelectorAll(selector)];
  const labels = {
    researcher: 'Исследование источников', methodist: 'Методический план', developer: 'Проект материала',
    critic: 'Критическое рецензирование', reviser: 'Корректировка', verifier: 'Независимая проверка',
  };
  const expertCriteria = [
    ['competencies_objectives','Соответствие компетенциям и целям',20],['methodology','Методика',25],
    ['domain_fit','Предметная согласованность',20],['reproducibility','Воспроизводимость',15],
    ['assessment','Оценивание',10],['safety_ethics','Безопасность и этика',10],
  ];

  async function api(path, options = {}) {
    const response = await fetch(path, { headers: { 'Content-Type': 'application/json', ...(options.headers || {}) }, ...options });
    const type = response.headers.get('content-type') || '';
    const payload = type.includes('application/json') ? await response.json() : await response.text();
    if (!response.ok) {
      const error = new Error(typeof payload === 'object' ? (payload.detail || response.statusText) : response.statusText);
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  function setText(node, value) { node.textContent = value == null ? '' : String(value); }
  function showFieldError(node, message) { setText(node, message); node.hidden = !message; }
  function make(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) setText(node, text);
    if (className) node.className = className;
    return node;
  }
  function modeLabel(mode) {
    if (mode === 'offline_demo_fixture' || mode === 'demo') return 'Офлайн фикстура · синтетический пример';
    if (mode === 'codex_cli') return 'Реальная модель · Codex CLI';
    if (mode === 'ollama') return 'Реальная модель · Ollama';
    if (mode === 'openai_compatible') return 'Реальная модель · совместимый API';
    return 'Режим: ' + (mode || 'неизвестен');
  }

  function showGlobalError(message) {
    el('global-error').hidden = !message;
    setText(el('global-error-text'), message || '');
    const dot = document.querySelector('.state-dot');
    dot.classList.toggle('is-error', Boolean(message));
    dot.classList.toggle('is-ready', !message);
    setText(el('service-status'), message ? 'Сервис недоступен' : 'Локальный сервис готов');
  }

  function showView(name) {
    const known = ['adaptation', 'modules', 'materials', 'monitoring', 'settings'];
    const view = known.includes(name) ? name : 'adaptation';
    by('[data-view]').forEach((section) => { section.hidden = section.dataset.view !== view; });
    by('[data-nav]').forEach((link) => {
      if (link.dataset.nav === view) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
    if (location.hash !== '#' + view) history.replaceState(null, '', '#' + view);
  }

  function renderModule(base) {
    state.module = base;
    const synthetic = base.active_origin === 'synthetic_demo';
    const badge = el('canon-badge');
    setText(badge, synthetic ? 'Синтетический образец' : 'Канон преподавателя');
    badge.className = 'badge ' + (synthetic ? 'is-synthetic' : 'is-real');
    const lesson = el('lesson-select');
    lesson.replaceChildren();
    for (const pair of base.pairs || []) {
      const option = make('option', pair.practice_title || pair.practice_id);
      option.value = pair.practice_id;
      lesson.append(option);
    }
    setText(el('lesson-note'), synthetic ? 'На свежей установке загружен только самостоятельный синтетический пример.' : 'Набор и соответствия импортированы локально и прошли проверку структуры.');
    el('evidence-input').value = '';
    el('module-summary').replaceChildren();
    const summary = [
      ['Источник', synthetic ? 'Самостоятельный синтетический образец' : 'Локальная модель преподавателя'],
      ['Версия', base.version], ['Компетенции', Object.keys(base.competencies || {}).length],
      ['Связанные занятия', (base.pairs || []).length], ['Аудиторная нагрузка', `${base.hours.contact} ч`], ['Всего часов', `${base.hours.total} ч`],
    ];
    for (const [term, value] of summary) {
      const item = make('div', undefined, 'summary-item');
      item.append(make('dt', term), make('dd', value));
      el('module-summary').append(item);
    }
    const checks = [
      `ID компетенций: ${Object.keys(base.competencies || {}).length}`,
      `Занятия: ${base.pairs.length}`,
      `Баланс часов: ${base.hours.contact} + ${base.hours.self_study} = ${base.hours.total}`,
      `Источник: ${synthetic ? 'synthetic_demo' : 'teacher_imported'}`,
    ];
    const list = el('module-checks'); list.replaceChildren();
    checks.forEach((text) => list.append(make('li', text)));
    el('restore-sample').hidden = synthetic;
    el('import-canon').disabled = !state.selectedFile;
  }

  async function loadProfiles() {
    const profiles = await api('/api/profiles');
    const select = el('profile-select'); select.replaceChildren();
    for (const profile of profiles) {
      const option = make('option', profile.name); option.value = profile.name; select.append(option);
    }
    if (!profiles.length) {
      const option = make('option', 'Сначала добавьте профиль'); option.value = ''; select.append(option);
      el('start-run').disabled = true;
    } else el('start-run').disabled = false;
  }

  function renderEvidence() {
    const host=el('selected-sources');host.replaceChildren();
    state.evidence.forEach((source,index)=>{
      const row=make('article',undefined,'source-item');
      const content=make('div');content.append(make('h3',source.name||source.path||source.id));
      content.append(make('p',`${source.path||source.url||'локальный источник'} · ${source.description||''}`));
      if(source.scope)content.append(make('p',`Рамки: ${source.scope}`));
      const remove=make('button','Удалить','button button-secondary source-remove');remove.type='button';remove.setAttribute('aria-label',`Удалить источник ${source.name||source.id}`);
      remove.addEventListener('click',()=>{state.evidence.splice(index,1);renderEvidence();});
      row.append(content,remove);host.append(row);
    });
  }

  async function loadSampleEvidence(profile) {
    if(state.module?.active_origin!=='synthetic_demo'){state.evidence=[];renderEvidence();return;}
    try {const request=await api('/api/sample-request?profile='+encodeURIComponent(profile||''));
      state.evidence=(request.evidence||[]).map((source,index)=>({...source,name:source.name||`Учебный источник ${index+1}`,scope:request.constraints?.join(' ')||'Только синтетические данные'}));
      renderEvidence();
    } catch(error) {state.evidence=[];renderEvidence();showGlobalError('Не удалось загрузить список примеров источников: '+error.message);}
  }

  async function loadDeliverables() {
    const items = await api('/api/deliverables');
    const host = el('saved-materials'); host.replaceChildren();
    for (const item of items) {
      const row = make('article', undefined, 'list-item');
      const title = make('h2', item.title || item.id);
      const fixture = item.kind === 'fixture';
      const tag = make('span', fixture ? 'Офлайн фикстура · не LLM' : 'Реальная модель · синтетические данные', 'badge ' + (fixture ? 'is-synthetic' : 'is-real'));
      const actions = make('div', undefined, 'list-actions');
      for (const [label, href] of [['Открыть Markdown', item.material], ['Скачать DOCX', item.docx]]) {
        const link = make('a', label); link.href = href; if (label.includes('Скачать')) link.download = '';
        actions.append(link);
      }
      row.append(title, tag, actions); host.append(row);
    }
    el('materials-empty').hidden = items.length > 0;
  }

  async function loadHistory() {
    const [runs, jobs] = await Promise.all([api('/api/runs'), api('/api/jobs')]);
    const rows = [...jobs.filter((job) => ['queued', 'running', 'failed', 'cancelled'].includes(job.status)).map((job) => ({ ...job, kind: 'job' })), ...runs.map((run) => ({ ...run, kind: 'run' }))];
    const host = el('run-history'); host.replaceChildren();
    for (const item of rows) {
      const row = make('article', undefined, 'list-item');
      row.append(make('h3', `${item.profile} · ${item.lesson}`));
      row.append(make('p', `${item.created || item.updated || ''} · ${item.status}${item.stage ? ` · этап: ${stageName(item.stage)}` : ''}`));
      row.append(make('span', item.kind === 'job' ? modeLabel(item.mode) : 'Сохранённый результат', 'badge ' + (item.mode === 'offline_demo_fixture' || item.mode === 'demo' ? 'is-synthetic' : 'is-real')));
      const action = make('button', item.status === 'failed' ? 'Открыть и восстановить' : 'Открыть', 'text-button');
      action.type = 'button'; action.addEventListener('click', () => item.kind === 'job' ? showJob(item.id) : showSavedRun(item.id));
      row.append(action); host.append(row);
    }
  }

  function stageName(stage) { return labels[stage] || ({ starting: 'Запуск', queued: 'В очереди', complete: 'Готово', failed: 'Сбой' })[stage] || stage; }
  function renderStages(job) {
    const list = el('stage-list'); list.replaceChildren();
    const trace = job.result?.trace || job.partial_trace || [];
    const completed = new Set(trace.map((entry) => entry.role));
    const stages = ['researcher', 'methodist', 'developer', 'critic', 'reviser', 'verifier'];
    for (const stage of stages) {
      const item = make('li', labels[stage]);
      if (completed.has(stage)) item.classList.add('is-done');
      else if (job.stage === stage) item.classList.add('is-active');
      list.append(item);
    }
    setText(el('job-status'), `${jobStatus(job.status)} · ${stageName(job.stage)} · ${job.progress || 0}%`);
    el('job-progress').value = Number(job.progress || 0);
    const isActive = ['queued', 'running'].includes(job.status);
    el('cancel-job').disabled = !isActive;
    el('resume-job').hidden = !job.resumable;
    setText(el('job-error'), job.error || ''); el('job-error').hidden = !job.error;
    const real = !['demo', 'offline_demo_fixture'].includes(job.mode);
    setText(el('job-kind'), modeLabel(job.mode)); el('job-kind').className = 'badge ' + (real ? 'is-real' : 'is-synthetic');
    el('job-panel').hidden = false;
  }
  function jobStatus(status) {
    return ({ queued: 'В очереди', running: 'Выполняется', failed: 'Этап завершился ошибкой', cancelled: 'Отменено', complete: 'Завершено', awaiting_human_review: 'Ожидает преподавателя', needs_revision: 'Нужна корректировка' })[status] || status;
  }

  function appendValue(host, value, key) {
    if (key === 'code' || key === 'code_example') {
      const pre = make('pre'); const code = make('code', typeof value === 'string' ? value : JSON.stringify(value, null, 2)); pre.append(code); host.append(pre); return;
    }
    if (Array.isArray(value)) {
      const list = make('ul');
      value.forEach((item) => { const li = make('li'); if (item && typeof item === 'object') appendValue(li, item); else setText(li, item); list.append(li); });
      host.append(list); return;
    }
    if (value && typeof value === 'object') {
      const dl = make('dl');
      for (const [k, item] of Object.entries(value)) {
        dl.append(make('dt', k));
        const dd = make('dd'); appendValue(dd, item, k); dl.append(dd);
      }
      host.append(dl); return;
    }
    host.append(make('p', value));
  }

  function renderResult(result, resumable = false) {
    state.currentResult = result; state.currentJob = result.run_id || state.currentJob;
    el('result-panel').hidden = false; el('job-panel').hidden = !resumable;
    setText(el('result-state'), jobStatus(result.status));
    el('result-state').className = 'badge ' + (result.status === 'awaiting_human_review' ? 'is-good' : 'is-bad');
    setText(el('result-origin'), `${modeLabel(result.mode)} · основа: ${result.baseline_origin === 'synthetic_demo' ? 'синтетический образец' : 'локальный канон преподавателя'} · занятие: ${result.lesson_id}`);
    const host = el('material-content'); host.replaceChildren();
    const material = result.material || {};
    const sections = [
      ['title', 'Название'], ['goal', 'Цель'], ['tasks', 'Задачи'], ['methodology', 'Методические указания'],
      ['data', 'Исходные данные'], ['code_example', 'Программный пример'], ['expected_results', 'Ожидаемые результаты'],
      ['questions', 'Контрольные вопросы'], ['rubric', 'Критерии оценивания'], ['competencies', 'Связь с компетенциями'],
      ['evidence_ids', 'Источники'], ['safety', 'Ограничения и безопасность'], ['revision_notes', 'Правки'],
    ];
    for (const [key, title] of sections) {
      if (material[key] === undefined || material[key] === null) continue;
      const section = make('section'); section.append(make('h3', title)); appendValue(section, material[key], key); host.append(section);
    }
    const verification = make('section'); verification.append(make('h3', 'Результаты проверки'));
    const entries = [
      ['Структурные замечания', result.structural_issues?.length ? result.structural_issues : ['Не обнаружены']],
      ['Вердикт независимой роли', [result.verification?.verdict || 'нет данных', ...(result.verification?.issues || [])]],
      ['Проверка кода', [`${result.code_verification?.status || 'untested'} — ${result.code_verification?.reason || 'результат запуска не приложен'}`, `SHA-256 текущего кода: ${result.code_verification?.current_code_sha256 || 'не указан'}`, `SHA-256 проверенной версии: ${result.code_verification?.validated_code_sha256 || 'нет'}`, `Код выхода: ${result.code_verification?.exit_code ?? 'нет данных'}`]],
      ['Ограничения системы', result.limitations || []],
    ];
    for (const [title, items] of entries) { verification.append(make('h3', title)); appendValue(verification, items); }
    host.append(verification);
    el('technical-json').textContent = JSON.stringify(result, null, 2);
    const blockers = [];
    if (!['codex_cli', 'ollama', 'openai_compatible'].includes(result.mode)) blockers.push('Это офлайн-фикстура, а не реальный ответ модели.');
    if (result.status !== 'awaiting_human_review') blockers.push('Статус материала не допускает утверждение.');
    if (result.structural_issues?.length) blockers.push(...result.structural_issues);
    if (result.verification?.verdict !== 'pass' || result.verification?.issues?.length) blockers.push('Независимая проверка не завершилась без замечаний.');
    if (result.code_verification?.status !== 'passed') blockers.push('Программный пример не прошёл отдельную sandbox-проверку.');
    if (result.status === 'cancelled') blockers.push('Агентный цикл не завершён; сохранённые этапы можно продолжить.');
    const list = el('approval-blockers'); list.replaceChildren();
    if (!blockers.length) list.append(make('li', 'Все автоматические условия пройдены. Решение принимает преподаватель.'));
    else blockers.forEach((reason) => list.append(make('li', reason)));
    el('approve-run').disabled = blockers.length > 0;
    el('reject-run').disabled = false;
    el('revise-run').hidden = !(result.status === 'needs_revision' && ['codex_cli', 'ollama', 'openai_compatible'].includes(result.mode));
    loadExpertReview(state.currentJob);
  }

  function buildExpertReviewForm() {
    const host=el('expert-review-fields');host.replaceChildren();
    for(const [key,title,weight] of expertCriteria){
      const row=make('div',undefined,'expert-criterion');
      const scoreLabel=make('label',`${title} · вес ${weight}%`);scoreLabel.htmlFor=`expert-score-${key}`;
      const score=make('select');score.id=`expert-score-${key}`;score.setAttribute('aria-label',`Оценка: ${title}`);
      for(let value=0;value<=4;value++){const option=make('option',`${value} из 4`);option.value=String(value);score.append(option);}
      const reasonLabel=make('label','Обоснование');reasonLabel.htmlFor=`expert-reason-${key}`;
      const reason=make('textarea');reason.id=`expert-reason-${key}`;reason.rows=2;reason.placeholder='Укажите наблюдение и его связь с критерием.';
      row.append(scoreLabel,score,reasonLabel,reason);host.append(row);
    }
  }

  async function loadExpertReview(runId) {
    if(!runId)return;
    try{
      const data=await api('/api/runs/'+encodeURIComponent(runId)+'/expert-review');
      const saved=el('saved-expert-review');
      if(!data.review){saved.hidden=true;setText(el('expert-review-status'),'Оценку модели и оценку преподавателя система хранит отдельно.');return;}
      const review=data.review;saved.hidden=false;saved.replaceChildren(make('strong',`Последняя оценка преподавателя: ${review.weighted_score.toFixed(2)} из 4.`),make('p',review.conclusion),make('p',`Отпечаток оценённого результата: ${review.result_fingerprint}`));
      for(const [key] of expertCriteria){const score=el(`expert-score-${key}`),reason=el(`expert-reason-${key}`);if(score)score.value=String(review.scores[key]);if(reason)reason.value=review.rationales[key]||'';}
      el('expert-conclusion').value=review.conclusion;setText(el('expert-review-status'),'Экспертная запись сохранена отдельно от ответа модели.');
    }catch(error){setText(el('expert-review-status'),'Экспертная оценка сохранится после появления сохранённой версии материала.');}
  }

  async function saveExpertReview() {
    if(!state.currentJob)return;
    const scores={},rationales={};
    for(const [key] of expertCriteria){scores[key]=Number(el(`expert-score-${key}`).value);rationales[key]=el(`expert-reason-${key}`).value;}
    const button=el('save-expert-review');button.disabled=true;
    try{const saved=await api('/api/runs/'+encodeURIComponent(state.currentJob)+'/expert-review',{method:'POST',body:JSON.stringify({scores,rationales,conclusion:el('expert-conclusion').value,reviewer_role:'Преподаватель'})});
      const host=el('saved-expert-review');host.hidden=false;host.replaceChildren(make('strong',`Сохранено: ${saved.weighted_score.toFixed(2)} из 4.`),make('p',saved.conclusion),make('p',`Отпечаток результата: ${saved.result_fingerprint}`));setText(el('expert-review-status'),'Оценка записана отдельно от оценки модели.');
    }catch(error){setText(el('expert-review-status'),'Не удалось сохранить экспертную оценку: '+error.message);}
    finally{button.disabled=false;}
  }

  async function showSavedRun(id) {
    try { const result = await api('/api/runs/' + encodeURIComponent(id)); renderResult(result); showView('adaptation'); }
    catch (error) { showGlobalError('Не удалось открыть сохранённый результат: ' + error.message); }
  }
  async function showJob(id) {
    try {
      const job = await api('/api/jobs/' + encodeURIComponent(id));
      state.currentJob = id; renderStages(job); showView('adaptation');
      if (job.result) renderResult(job.result, job.resumable);
      else if (['queued', 'running'].includes(job.status)) pollJob(id);
    } catch (error) { showGlobalError('Не удалось загрузить задание: ' + error.message); }
  }
  async function pollJob(id) {
    if (state.pollTimer) clearTimeout(state.pollTimer);
    const poll = async () => {
      try {
        const job = await api('/api/jobs/' + encodeURIComponent(id)); renderStages(job);
        await loadHistory();
        if (job.result) { renderResult(job.result); return; }
        if (['failed', 'cancelled'].includes(job.status)) return;
        state.pollTimer = setTimeout(poll, 650);
      } catch (error) {
        setText(el('job-error'), 'Не удалось получить состояние. Проверьте соединение и нажмите «Повторить с упавшего этапа», если задание сохранено. ' + error.message);
        el('job-error').hidden = false;
      }
    };
    await poll();
  }

  function renderRunsEmpty(text) {
    const host = el('run-history'); host.replaceChildren(make('p', text, 'empty-state'));
  }

  async function refreshHistory() {
    try { await loadHistory(); }
    catch (error) { renderRunsEmpty('Не удалось загрузить историю: ' + error.message); }
  }

  async function loadMonitoring() {
    const result = await api('/api/monitoring');
    const list = el('monitoring-list'); list.replaceChildren();
    for (const item of result.records || []) {
      const row = make('article', undefined, 'list-item');
      row.append(make('h2', item.label), make('span', item.origin === 'experimental_synthetic' ? 'Синтетический эксперимент' : 'Источник', 'badge is-synthetic'));
      row.append(make('p', 'Это контролируемый тест, он не является изменением официального учебного канона.'));
      const open = make('button', 'Открыть отчёт', 'text-button'); open.type = 'button'; open.addEventListener('click', async () => {
        try { const report = await api(item.path); const detail = el('monitoring-detail'); detail.replaceChildren();
          detail.append(make('h2', 'Детали синтетического теста'));
          for (const [key, value] of Object.entries(report)) { const section = make('section'); section.append(make('h3', key)); appendValue(section, value, key); detail.append(section); }
          detail.hidden = false;
        } catch (error) { setText(el('monitoring-empty'), 'Не удалось открыть отчёт: ' + error.message); el('monitoring-empty').hidden = false; }
      });
      row.append(open); list.append(row);
    }
    el('monitoring-empty').hidden = (result.records || []).length > 0;
  }

  async function loadSettings() {
    const [setting, provider] = await Promise.all([api('/api/settings'), api('/api/providers')]);
    const pairs = [
      ['Активная основа', setting.canon_origin === 'synthetic_demo' ? 'Синтетический образец' : 'Канон преподавателя'],
      ['Локальный путь', setting.canon_path], ['Версия модели', setting.canon_version], ['Сетевой режим', 'Только localhost'],
      ['Codex CLI', setting.configured_providers.codex], ['Ollama', setting.configured_providers.ollama ? 'Модели обнаружены' : 'Не обнаружена / недоступна'],
      ['Совместимый API', setting.configured_providers.api ? 'Настроен' : 'Не настроен'],
    ];
    const list = el('settings-list'); list.replaceChildren();
    for (const [term, value] of pairs) list.append(make('dt', term), make('dd', value));
    setText(el('provider-settings'), `Codex использует существующую локальную авторизацию. Ollama моделей обнаружено: ${provider.ollama_models?.length || 0}. Совместимый API: ${provider.api_configured ? 'настроен' : 'не настроен'}. Секреты не показываются.`);
  }

  async function refreshAll() {
    showGlobalError(''); setText(el('service-status'), 'Загрузка локального состояния…');
    try {
      const [health, module] = await Promise.all([api('/healthz'), api('/api/module')]);
      renderModule(module); await loadProfiles(); await loadSampleEvidence(el('profile-select').value); await Promise.all([loadDeliverables(), loadHistory()]);
      showGlobalError(''); setText(el('service-status'), health.status === 'ok' ? 'Локальный сервис готов' : 'Проверка сервиса не пройдена');
      document.querySelector('.state-dot').classList.add('is-ready');
      const hashView = location.hash.replace('#', '') || 'adaptation'; showView(hashView);
    } catch (error) { showGlobalError('Не удалось загрузить данные интерфейса. Проверьте сервер и нажмите «Повторить загрузку». ' + error.message); }
  }

  el('adaptation-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    showFieldError(el('evidence-error'), '');
    let evidence;
    const raw = el('evidence-input').value.trim();
    if (raw) {
      try { evidence = JSON.parse(raw); if (!Array.isArray(evidence)) throw new Error('Ожидается JSON-массив источников.'); }
      catch (error) { showFieldError(el('evidence-error'), 'Некорректный JSON источников: ' + error.message); el('evidence-input').focus(); return; }
    } else if (state.evidence.length) {
      evidence = state.evidence;
    } else if (state.module?.active_origin !== 'synthetic_demo') {
      showFieldError(el('evidence-error'), 'Добавьте хотя бы один источник в обычной форме выше.'); el('source-name').focus(); return;
    }
    const button = el('start-run'); button.disabled = true; setText(button, 'Сохраняем задание…');
    el('result-panel').hidden = true; el('job-panel').hidden = false;
    setText(el('job-status'), 'Задание сохраняется…');
    try {
      const response = await api('/api/runs', { method: 'POST', body: JSON.stringify({ profile: el('profile-select').value, lesson_id: el('lesson-select').value, mode: el('mode-select').value, evidence }) });
      state.currentJob = response.job_id; setText(button, 'Запустить агентный цикл');
      await pollJob(response.job_id);
    } catch (error) {
      showFieldError(el('evidence-error'), error.message); setText(button, 'Запустить агентный цикл');
    } finally { button.disabled = false; }
  });

  el('mode-select').addEventListener('change', () => {
    const demo = el('mode-select').value === 'demo';
    setText(el('mode-note'), demo ? 'Фикстура демонстрирует процесс без обращения к модели. Её нельзя утвердить как реальный ответ.' : 'Будет сделан реальный вызов выбранного провайдера; в трассу попадут доступные метаданные, но не секреты.');
  });
  el('profile-select').addEventListener('change',()=>{el('evidence-input').value='';showFieldError(el('evidence-error'),'');loadSampleEvidence(el('profile-select').value);});
  el('add-source').addEventListener('click',()=>{
    const name=el('source-name').value.trim(),locator=el('source-locator').value.trim(),description=el('source-description').value.trim(),scope=el('source-scope').value.trim();
    if(!name||!locator||!description||!scope){showFieldError(el('evidence-error'),'Заполните название, URL или путь, описание и рамки использования.');return;}
    const id=`LOCAL-${Date.now()}-${state.evidence.length+1}`;const isUrl=/^https:\/\//i.test(locator);
    state.evidence.push({id,name,kind:isUrl?'public_url':'local_file',...(isUrl?{url:locator}:{path:locator}),description,scope});
    for(const field of ['source-name','source-locator','source-description','source-scope'])el(field).value='';
    showFieldError(el('evidence-error'),'');renderEvidence();
  });
  el('add-profile').addEventListener('click', () => { el('profile-editor').hidden = false; el('new-profile-name').focus(); });
  el('close-profile').addEventListener('click', () => { el('profile-editor').hidden = true; showFieldError(el('profile-error'), ''); });
  el('save-profile').addEventListener('click', async () => {
    const name = el('new-profile-name').value.trim(), domain = el('new-profile-domain').value.trim();
    if (!name || !domain) { showFieldError(el('profile-error'), 'Заполните название профиля и предметную область.'); return; }
    const button = el('save-profile'); button.disabled = true;
    try { await api('/api/profiles', { method: 'POST', body: JSON.stringify({ name, domain, constraints: [] }) }); await loadProfiles(); el('profile-select').value = name; el('profile-editor').hidden = true; el('new-profile-name').value = ''; el('new-profile-domain').value = ''; showFieldError(el('profile-error'), ''); }
    catch (error) { showFieldError(el('profile-error'), error.message); }
    finally { button.disabled = false; }
  });
  el('cancel-job').addEventListener('click', async () => {
    if (!state.currentJob) return;
    el('cancel-job').disabled = true;
    try { await api('/api/jobs/' + encodeURIComponent(state.currentJob) + '/cancel', { method: 'POST' }); setText(el('job-status'), 'Запрос отмены сохранён; текущий вызов модели завершится по timeout.'); await loadHistory(); }
    catch (error) { setText(el('job-error'), 'Не удалось отменить задание: ' + error.message); el('job-error').hidden = false; }
  });
  el('resume-job').addEventListener('click', async () => {
    if (!state.currentJob) return;
    el('resume-job').disabled = true;
    try { await api('/api/jobs/' + encodeURIComponent(state.currentJob) + '/resume', { method: 'POST' }); await showJob(state.currentJob); }
    catch (error) { setText(el('job-error'), 'Повтор с этапа не запущен: ' + error.message); el('job-error').hidden = false; }
    finally { el('resume-job').disabled = false; }
  });
  el('revise-run').addEventListener('click', async () => {
    if (!state.currentJob) return;
    try { const response = await api('/api/runs/' + encodeURIComponent(state.currentJob) + '/revise', { method: 'POST' }); state.currentJob = response.job_id; await pollJob(response.job_id); }
    catch (error) { showFieldError(el('decision-error'), 'Корректировка не запущена: ' + error.message); }
  });
  async function saveDecision(decision) {
    showFieldError(el('decision-error'), '');
    if (!el('decision-notes').value.trim()) { showFieldError(el('decision-error'), 'Укажите основание решения преподавателя.'); el('decision-notes').focus(); return; }
    el('approve-run').disabled = true; el('reject-run').disabled = true;
    try { await api('/api/runs/' + encodeURIComponent(state.currentJob) + '/decision', { method: 'POST', body: JSON.stringify({ decision, notes: el('decision-notes').value.trim() }) }); await showSavedRun(state.currentJob); await loadHistory(); }
    catch (error) { showFieldError(el('decision-error'), error.message); renderResult(state.currentResult); }
  }
  el('approve-run').addEventListener('click', () => saveDecision('approved'));
  el('reject-run').addEventListener('click', () => saveDecision('rejected'));
  buildExpertReviewForm();
  el('save-expert-review').addEventListener('click',saveExpertReview);

  el('canon-file').addEventListener('change', () => {
    state.selectedFile = el('canon-file').files?.[0] || null;
    el('import-canon').disabled = !state.selectedFile;
    showFieldError(el('canon-file-error'), '');
    setText(el('canon-result'), state.selectedFile ? `Выбран файл: ${state.selectedFile.name}` : '');
  });
  el('import-canon').addEventListener('click', async () => {
    if (!state.selectedFile) return;
    const button = el('import-canon'); button.disabled = true; setText(button, 'Проверяем модель…');
    try {
      const payload = JSON.parse(await state.selectedFile.text());
      const result = await api('/api/module/import', { method: 'POST', body: JSON.stringify(payload) });
      setText(el('canon-result'), `Проверка прошла. Версия ${result.version}; компетенций ${result.competencies}; пар занятий ${result.pairs}. Сохраняется только локально.`);
      const module = await api('/api/module'); renderModule(module); await loadSettings();
    } catch (error) { showFieldError(el('canon-file-error'), 'Импорт не завершён: ' + error.message); setText(el('canon-result'), 'Файл не изменил активную основу.'); }
    finally { setText(button, 'Проверить и импортировать'); button.disabled = !state.selectedFile; }
  });
  el('restore-sample').addEventListener('click', async () => {
    const button = el('restore-sample'); button.disabled = true;
    try { await api('/api/module/restore-sample', { method: 'POST' }); renderModule(await api('/api/module')); setText(el('canon-result'), 'Активирован самостоятельный синтетический образец.'); await loadSettings(); }
    catch (error) { showFieldError(el('canon-file-error'), error.message); }
    finally { button.disabled = false; }
  });

  for (const tab of by('[data-list-tab]')) tab.addEventListener('click', () => {
    const selected = tab.dataset.listTab;
    by('[data-list-tab]').forEach((other) => other.setAttribute('aria-selected', String(other === tab)));
    el('saved-materials').hidden = selected !== 'materials'; el('run-history').hidden = selected !== 'history';
  });
  for (const nav of by('[data-nav]')) nav.addEventListener('click', async () => {
    const view = nav.dataset.nav; showView(view);
    try { if (view === 'monitoring') await loadMonitoring(); if (view === 'settings') await loadSettings(); if (view === 'materials') await loadHistory(); }
    catch (error) { showGlobalError('Не удалось открыть раздел: ' + error.message); }
  });
  el('refresh-health').addEventListener('click', async () => { try { await loadSettings(); showGlobalError(''); } catch (error) { showGlobalError(error.message); } });
  el('retry-load').addEventListener('click', refreshAll);
  window.addEventListener('hashchange', () => showView(location.hash.slice(1)));

  refreshAll();
})();
