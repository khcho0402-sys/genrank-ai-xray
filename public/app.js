/* AI 사각지대 X-Ray — 프론트엔드 (vanilla JS, 빌드 없음) */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const EMBED = (typeof window !== 'undefined' && window.__XRAY__) ? window.__XRAY__ : null;

  const state = {
    mode: 'demo',
    boot: null,
    catByKey: new Map(),
    catByName: new Map(),
    demoByKey: new Map(),
    brands: [],
    brandById: new Map(),
    presetBrandId: null,
    presetBrandName: null,
    diag: null,
    liveMeta: null,
    query: null,
    selected: null,
    checked: {},
  };
  try { state.checked = JSON.parse(localStorage.getItem('xray_checked_v1') || '{}'); } catch (e) { state.checked = {}; }
  const sim = [];

  // ------------------------------------------------------------ utils
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const pc = (rate, d = 1) => (rate * 100).toFixed(d) + '%';
  const n0 = (x) => (x === null || x === undefined || Number.isNaN(Number(x)) ? '-' : String(Math.round(Number(x))));
  const dt = (iso) => (iso ? String(iso).replace('T', ' ').slice(0, 16) : '');
  const actKey = (id) => `${state.query ? state.query.category_key : ''}|${state.query ? state.query.brand : ''}|${id}`;
  const slugify = (s) => String(s || '').trim().toLowerCase().replace(/[^0-9a-z가-힣]+/g, '-').replace(/^-+|-+$/g, '') || 'brand';

  function toast(msg) {
    const t = $('#toast');
    t.textContent = msg;
    t.classList.add('is-on');
    clearTimeout(toast._t);
    toast._t = setTimeout(() => t.classList.remove('is-on'), 1900);
  }

  async function fetchJSON(url, opts) {
    const res = await fetch(url, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok || !data || data.ok === false) {
      const err = (data && data.error) ? data.error : { code: 'HTTP_' + res.status, message: '요청을 처리하지 못했습니다.' };
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function showLoading(on, live) {
    $('#loading').hidden = !on;
    if (on) {
      $('#load-title').textContent = live ? 'GenRank API에서 실시간으로 읽는 중…' : '진단서를 만드는 중…';
      $('#load-sub').textContent = live ? '카테고리 순위·질문·인용·답변을 한 번에 조회합니다 (약 5~10초)' : '캐시된 GenRank 스냅샷을 계산합니다';
    }
  }

  // ------------------------------------------------------------ boot
  let inited = false;
  async function init() {
    if (inited) return;
    inited = true;
    // 카테고리·질문 페이지처럼 진단 폼이 없는 SSR 페이지에서는 상호작용 스크립트를 붙이지 않는다
    if (!$('#diag-form') || !$('#report')) return;
    bindMode();
    $('#diag-form').addEventListener('submit', onSubmit);
    $('#cat-input').addEventListener('change', onCatChange);
    $('#brand-input').addEventListener('input', () => { state.presetBrandId = null; });
    $('#report').addEventListener('click', onReportClick);
    $('#report').addEventListener('change', onReportChange);

    try {
      const boot = await fetchJSON('/api/bootstrap');
      state.boot = boot;
      boot.categories.forEach((c) => { state.catByKey.set(c.key, c); state.catByName.set(c.name_ko, c); });
      boot.demo.forEach((d) => state.demoByKey.set(d.category_key, d));
      $('#cat-list').innerHTML = boot.categories.map((c) => `<option value="${esc(c.name_ko)}"></option>`).join('');
      if (EMBED) { hydrateEmbed(boot); return; }
      renderPresets();
      applyMode('demo');
      const demo = boot.demo[0];
      if (demo) {
        $('#cat-input').value = demo.name_ko;
        onCatChange();
        $('#data-strip').innerHTML =
          `<span>측정주 <b>${esc(demo.week_start)}</b></span><span>방법론 <b>v${esc(demo.methodology_version)}</b></span>` +
          `<span><b>${esc(demo.name_ko)}</b> 브랜드 ${demo.brands}개</span><span>활성 질문 <b>${demo.questions}</b>개</span>` +
          `<span>AI 엔진 <b>${demo.surfaces.map((s) => esc(s.name)).join(' · ')}</b></span><span>Source: <b>GenRank.com</b></span>`;
        $('#brand-input').value = demo.presets && demo.presets[0] ? demo.presets[0].brand_name : '';
        state.presetBrandId = demo.presets && demo.presets[0] ? demo.presets[0].brand_id : null;
        state.presetBrandName = demo.presets && demo.presets[0] ? demo.presets[0].brand_name : null;
        $('#method-week').textContent = ` 이번 화면 기준: 측정주 ${demo.week_start} · 방법론 v${demo.methodology_version}.`;
      }
      handleHash();
    } catch (e) {
      $('#data-strip').innerHTML = `<span style="color:var(--coral)">서버 정보를 읽지 못했습니다: ${esc(e.message || e.code || e)}</span>`;
    }
  }

  // 서버 렌더링(SSR) 페이지 위에 상호작용만 얹는다. 입력값·수치·리포트는 첫 HTML에 이미 들어 있다.
  function hydrateEmbed(boot) {
    state.diag = EMBED.diagnosis;
    state.query = EMBED.query;
    state.mode = (EMBED.query && EMBED.query.mode) || 'demo';
    state.selected = EMBED.selected || null;
    const liveOk = !!(boot && boot.live_available);
    const lv = $('#mode-live');
    if (lv) { lv.disabled = !liveOk; lv.title = liveOk ? '' : '서버에 GENRANK_API_KEY가 없습니다'; }
    const cat = state.query ? state.catByKey.get(state.query.category_key) : null;
    if (cat && state.mode === 'demo') loadBrands(cat.key);
    $$('#report [data-check]').forEach((cb) => {
      const on = !!state.checked[actKey(cb.dataset.check)];
      cb.checked = on;
      const card = cb.closest('.action');
      if (card) card.classList.toggle('is-done', on);
    });
    updateActionProgress();
    paintSelection();
  }

  function handleHash() {
    const h = location.hash.replace(/^#/, '');
    if (!h || h === 'methodology') return;
    const p = new URLSearchParams(h);
    const cat = p.get('cat');
    const brand = p.get('brand');
    const mode = p.get('mode') === 'live' ? 'live' : 'demo';
    if (!cat || !brand) return;
    const c = state.catByKey.get(cat);
    if (!c) return;
    if (mode === 'live' && state.boot && state.boot.live_available) applyMode('live');
    $('#cat-input').value = c.name_ko;
    $('#brand-input').value = brand;
    state.presetBrandId = null;
    onSubmit(new Event('submit'));
  }

  // ------------------------------------------------------------ mode / presets
  function bindMode() {
    $('#mode-demo').addEventListener('click', () => applyMode('demo'));
    $('#mode-live').addEventListener('click', () => {
      if (state.boot && !state.boot.live_available) { toast('서버에 GenRank API 키가 없어 실시간 모드를 켤 수 없어요'); return; }
      applyMode('live');
    });
  }

  function applyMode(mode) {
    state.mode = mode;
    $('#mode-demo').classList.toggle('is-active', mode === 'demo');
    $('#mode-live').classList.toggle('is-active', mode === 'live');
    $('#mode-demo').setAttribute('aria-selected', mode === 'demo');
    $('#mode-live').setAttribute('aria-selected', mode === 'live');
    const liveOk = state.boot ? state.boot.live_available : false;
    $('#mode-live').disabled = !liveOk;
    $('#mode-live').title = liveOk ? '' : '서버에 GENRANK_API_KEY가 없습니다';

    if (mode === 'demo') {
      $('#cat-hint').textContent = '데모 캐시: 스포츠 영양 보충제 1개 카테고리 · 실시간 모드에서 622개 전체 조회';
      $('#brand-hint').textContent = '인덱스에 없는 브랜드도 진단됩니다 · 0회 언급 = 전부 사각지대';
      onCatChange();
    } else {
      $('#cat-hint').textContent = `실시간 API: GenRank 한국어 인덱스 622개 카테고리 · 진단 1회에 약 12~19건 사용 (분당 30건·하루 1,000건 한도)`;
      $('#brand-hint').textContent = '브랜드명으로 GenRank 인덱스를 검색해 자동 매칭합니다 · 없으면 미등재로 진단';
      $('#brand-list').innerHTML = '';
      state.brands = [];
    }
  }

  function renderPresets() {
    const wrap = $('#preset-chips');
    const demo = state.boot.demo[0];
    if (!demo) { wrap.innerHTML = ''; return; }
    wrap.innerHTML = (demo.presets || []).map((p, i) =>
      `<button type="button" class="chip" data-preset="${i}"><span class="chip-k">${esc(p.label)}</span></button>`).join('');
    wrap.addEventListener('click', (e) => {
      const b = e.target.closest('[data-preset]');
      if (!b) return;
      const p = demo.presets[Number(b.dataset.preset)];
      applyMode('demo');
      $('#cat-input').value = demo.name_ko;
      $('#brand-input').value = p.brand_name;
      state.presetBrandId = p.brand_id || null;
      state.presetBrandName = p.brand_name;
      onSubmit(new Event('submit'));
    });
  }

  function resolveCategory(v) {
    const t = (v || '').trim();
    if (!t) return null;
    if (state.catByKey.has(t)) return state.catByKey.get(t);
    if (state.catByName.has(t)) return state.catByName.get(t);
    const low = t.toLowerCase();
    for (const c of state.catByKey.values()) {
      if (c.name_ko.toLowerCase() === low || c.key.toLowerCase() === low) return c;
    }
    const hits = Array.from(state.catByKey.values()).filter((c) => c.name_ko.toLowerCase().includes(low) || low.includes(c.name_ko.toLowerCase()));
    if (hits.length === 1) return hits[0];
    hits.sort((a, b) => (a.level - b.level) || (b.brands - a.brands));
    return hits[0] || null;
  }

  function onCatChange() {
    const c = resolveCategory($('#cat-input').value);
    const hint = $('#cat-hint');
    hint.classList.remove('warn');
    if (!c) return;
    if (state.mode === 'demo' && state.boot && !state.demoByKey.has(c.key)) {
      hint.classList.add('warn');
      hint.textContent = '이 카테고리는 데모 캐시에 없어요 — 실시간 API 모드로 바꾸면 바로 진단됩니다.';
    } else if (state.mode === 'demo') {
      hint.textContent = '데모 캐시: 스포츠 영양 보충제 1개 카테고리 · 실시간 모드에서 622개 전체 조회';
    }
    if (state.mode === 'demo') loadBrands(c.key);
  }

  async function loadBrands(catKey) {
    try {
      const res = await fetchJSON('/api/brands?category_key=' + encodeURIComponent(catKey));
      state.brands = res.brands || [];
      state.brandById = new Map(state.brands.map((b) => [b.name, b]));
      $('#brand-list').innerHTML = state.brands.map((b) => `<option value="${esc(b.name)}"></option>`).join('');
    } catch (e) { /* ignore */ }
  }

  // ------------------------------------------------------------ submit
  async function onSubmit(e) {
    if (e && e.preventDefault) e.preventDefault();
    const cat = resolveCategory($('#cat-input').value);
    if (!cat) {
      const h = $('#cat-hint');
      h.classList.add('warn');
      h.textContent = '목록에 있는 카테고리 이름을 골라 주세요 (예: 스포츠 영양 보충제).';
      $('#cat-input').focus();
      return;
    }
    const brand = $('#brand-input').value.trim();
    if (!brand) { $('#brand-input').focus(); return; }

    if (state.mode === 'demo' && state.boot) {
      if (!state.demoByKey.has(cat.key)) { renderDemoMissing(cat); return; }
      // 데모 캐시에 있는 카테고리는 서버 렌더링 진단서 주소(/b/카테고리/브랜드)로 이동한다
      location.href = '/b/' + encodeURIComponent(cat.key) + '/' + encodeURIComponent(slugify(brand));
      return;
    }
    let brandId = null;
    if (state.presetBrandId && state.presetBrandName === brand) brandId = state.presetBrandId;
    await doDiagnose({ mode: 'live', category_key: cat.key, brand, brand_id: brandId });
  }

  async function doDiagnose(q) {
    showLoading(true, q.mode === 'live');
    $('#submit-btn').disabled = true;
    // 느린 응답: 45초를 넘기면 요청을 끊고 화면에 '느린 응답' 문구를 띄운다
    const ctl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    const slowTimer = setTimeout(() => { if (ctl) ctl.abort(); }, 45000);
    try {
      const res = await fetchJSON('/api/diagnose', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(q), signal: ctl ? ctl.signal : undefined,
      });
      clearTimeout(slowTimer);
      // 빈 결과: 측정 응답이 0건이면 히트맵 대신 안내 문구
      const diag = res.diagnosis || {};
      const cells = (diag.heatmap && diag.heatmap.cells) || [];
      if (!cells.length || !(diag.summary && Number(diag.summary.trials) > 0)) {
        showLoading(false);
        $('#submit-btn').disabled = false;
        renderError({ code: 'EMPTY_RESULT', message: '이 조건에서는 측정 응답이 0건이라 히트맵을 만들 수 없어요. 다른 질문·카테고리·브랜드로 다시 시도해 주세요.' }, q);
        return;
      }
      state.diag = res.diagnosis;
      state.liveMeta = res.live_meta || null;
      state.query = q;
      state.selected = null;
      const hash = `cat=${encodeURIComponent(q.category_key)}&brand=${encodeURIComponent(q.brand)}${q.mode === 'live' ? '&mode=live' : ''}`;
      history.replaceState(null, '', '#' + hash);
      renderReport(res.diagnosis, res.live_meta || null);
      const rep = $('#report');
      rep.hidden = false;
      showLoading(false);
      $('#submit-btn').disabled = false;
      setTimeout(() => rep.scrollIntoView({ behavior: 'smooth', block: 'start' }), 30);
    } catch (err) {
      clearTimeout(slowTimer);
      showLoading(false);
      $('#submit-btn').disabled = false;
      if (err && (err.name === 'AbortError' || (err.message || '').indexOf('aborted') >= 0)) {
        err = { code: 'SLOW_RESPONSE', message: '응답이 45초를 넘어 요청을 끊었어요. 서버나 GenRank API가 지연된 상태입니다 — 잠시 뒤 다시 시도해 주세요.' };
      }
      renderError(err, q);
    }
  }

  function renderDemoMissing(cat) {
    const rep = $('#report');
    const liveOk = state.boot && state.boot.live_available;
    rep.hidden = false;
    rep.innerHTML = `<div class="error-panel" id="err-panel">
      <h4>데모 캐시에 없는 카테고리예요</h4>
      <p>데모 캐시는 <b>스포츠 영양 보충제</b> 1개 카테고리만 담고 있어요. ‘${esc(cat.name_ko)}’ 카테고리는 실시간 API 모드에서 지금 바로 조회해 진단할 수 있습니다.${liveOk ? '' : ' (지금은 서버에 GenRank API 키가 없어 실시간 모드를 켤 수 없습니다.)'}</p>
      ${liveOk ? `<button type="button" class="btn-ghost" id="btn-go-live">실시간 API로 ‘${esc(cat.name_ko)}’ 진단하기</button>` : ''}
    </div>`;
    rep.scrollIntoView({ behavior: 'smooth', block: 'center' });
    const b = $('#btn-go-live');
    if (b) b.addEventListener('click', () => {
      applyMode('live');
      $('#cat-input').value = cat.name_ko;
      onSubmit(new Event('submit'));
    });
  }

  function renderError(err, q) {
    const rep = $('#report');
    const code = (err && err.code) || 'ERROR';
    const msg = (err && err.message) || '진단을 만들지 못했어요.';
    let extra = '';
    if (code === 'LIVE_KEY_MISSING') extra = '<button type="button" class="btn-ghost" id="btn-back-demo">데모 모드로 돌아가기</button>';
    if (code === 'RATE_LIMITED' || code === 'QUOTA_EXCEEDED') extra = `<p style="margin-top:8px">남은 한도: ${esc(JSON.stringify(err))}</p>`;
    if (['SLOW_RESPONSE', 'UPSTREAM_TIMEOUT', 'UPSTREAM_ERROR', 'UPSTREAM_UNREACHABLE', 'RATE_LIMITED', 'EMPTY_RESULT'].indexOf(code) >= 0) {
      extra += '<button type="button" class="btn-ghost" id="btn-retry">다시 시도</button>';
    }
    rep.hidden = false;
    rep.innerHTML = `<div class="error-panel">
      <h4>진단하지 못했어요 <span class="tag gray">${esc(code)}</span></h4>
      <p>${esc(msg)}${err && err.retry_after ? ` · ${esc(err.retry_after)}초 뒤에 다시 시도해 주세요.` : ''}</p>
      ${extra}
    </div>`;
    const bd = $('#btn-back-demo');
    if (bd) bd.addEventListener('click', () => { applyMode('demo'); onSubmit(new Event('submit')); });
    const rt = $('#btn-retry');
    if (rt && q) rt.addEventListener('click', () => { doDiagnose(q); });
    rep.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  // ------------------------------------------------------------ report
  function renderReport(d, liveMeta) {
    const m = d.meta, s = d.summary, h = d.heatmap, g = d.gaps;
    const week = m.week || {};
    const w4 = m.window_4w || {};
    const b = m.brand;
    const bench = m.benchmark;

    // ---- head (SSR 페이지와 같은 원장(ledger) 구성)
    const rankTag = b.ranked
      ? `<span class="tag blue">카테고리 ${b.rank}위 / ${m.category.brands}개</span>`
      : `<span class="tag coral">${b.matched ? '인덱스에 있지만 순위권 밖' : '인덱스 미등재'}</span>`;
    const delta = (b.ranked && b.previous_rank && b.rank) ? (b.previous_rank > b.rank ? `▲ ${b.previous_rank - b.rank}` : (b.previous_rank < b.rank ? `▼ ${b.rank - b.previous_rank}` : '－')) : '';
    const trend = g.trend && g.trend.points && g.trend.points.length
      ? `<div class="rh-meta" style="margin-top:6px"><span>최근 4주 순위 <b>${g.trend.points.map((p) => `${esc(p.week_start.slice(5))} ${p.rank}위`).join(' → ')}</b></span></div>` : '';

    const modeTag = m.mode === 'live'
      ? `<span class="tag amber">실시간 API${liveMeta && liveMeta.calls ? ' · 호출 ' + liveMeta.calls + '건' : ''}</span>`
      : `<span class="tag blue">데모 캐시</span>`;

    let html = `
    <div class="rep-top">
      <div class="rep-id">진단서 · <b>${esc(m.category.name_ko)}</b> / ${esc(b.name)} · 생성 ${esc(dt(m.generated_at))}</div>
      <div class="rep-actions">${modeTag}<button type="button" class="btn-ghost" id="btn-print">인쇄 · PDF 저장</button></div>
    </div>
    <header class="card report-head">
      <div class="rh-top">
        <div>
          <div class="rh-kicker">AI 사각지대 X-RAY 진단서</div>
          <h2>${esc(m.category.name_ko)}<span class="sep">/</span>${esc(b.name)}</h2>
          <div class="rh-meta">
            <span>측정주 <b>${esc(week.week_start)}</b> (KST)</span>
            <span>방법론 <b>v${esc(week.methodology_version)}</b></span>
            <span>4주 창 <b>${esc(w4.from_week)} ~ ${esc(w4.to_week)}</b></span>
            <span>비교 기준 <b>${esc(bench ? bench.name : '-')}</b>${bench ? ` (${bench.rank}위)` : ''}</span>
          </div>
          ${trend}
          <div class="rh-tags">
            ${rankTag}
            ${delta ? `<span class="tag ${delta.startsWith('▲') ? 'teal' : 'gray'}">전주 ${b.previous_rank}위 ${delta}</span>` : ''}
            <span class="tag gray">AI 엔진 ${m.allocation.surfaces.length}개 · 활성 질문 ${m.allocation.questions.length}개</span>
            ${b.inclusion_rate_4w !== undefined && b.inclusion_rate_4w !== null ? `<span class="tag gray">4주 포함률 ${pc(b.inclusion_rate_4w)}</span>` : ''}
          </div>
        </div>
      </div>
      <div class="ledger">
        <div class="ledger-score">
          <span class="ls-label">AI 가시성 점수</span>
          <div class="ls-num"><b>${Number(s.visibility_score).toFixed(1)}</b><small>/100</small></div>
          <span class="ls-sub">엔진 가중 노출률 · 4주 · ${s.cells_total}칸</span>
        </div>
        <dl class="ledger-facts">
          <div><dt>카테고리 순위</dt><dd><b>${b.ranked ? b.rank + '위' : '미등재'}</b><span>${b.ranked ? '/ ' + m.category.brands + '개' : ''}</span><small>${b.ranked ? (b.previous_rank ? `전주 ${b.previous_rank}위` : '전주 비교 없음') : '4주 언급 0회'}</small></dd></div>
          <div><dt>이름이 불린 칸</dt><dd><b>${s.presence_cells}</b><span>/ ${s.cells_total}칸</span><small>${pc(s.presence_cells / s.cells_total)} · 4주 언급 ${s.mentions}회</small></dd></div>
          <div><dt>사각지대 질문</dt><dd><b>${s.blind_question_count}</b><span>/ ${m.allocation.questions.length}개</span><small>${s.blind_questions.length ? esc(s.blind_questions.slice(0, 2).map((q) => q.keyword).join(' · ')) + (s.blind_questions.length > 2 ? ' 외' : '') : '모든 질문에서 불림'}</small></dd></div>
          <div><dt>한 번도 안 부르는 엔진</dt><dd><b>${s.blind_surface_count}</b><span>/ ${m.allocation.surfaces.length}개</span><small>${s.blind_surfaces.length ? esc(s.blind_surfaces.map((x) => `${x.name} (${Math.round(x.weight * 100)}%)`).join(' · ')) : '모든 엔진에서 언급'}</small></dd></div>
        </dl>
      </div>
    </header>

    <div class="verdict">
      <div class="v-label">진단 한 줄</div>
      <p>${esc(s.verdict)}</p>
    </div>

    <nav class="subnav" aria-label="진단서 목차">
      <a href="#sec-heatmap"><span class="n">01</span>사각지대 히트맵</a>
      <a href="#sec-gaps"><span class="n">02</span>갭 분석 — 질문·엔진·출처</a>
      <a href="#sec-actions"><span class="n">03</span>오늘의 처방</a>
      <a href="#sec-evidence"><span class="n">04</span>AI가 실제로 한 말</a>
      <a href="#methodology"><span class="n">05</span>방법론</a>
    </nav>
    `;

    // ---- 01 heatmap
    html += `
    <section class="sec" id="sec-heatmap">
      <div class="sec-head"><span class="sec-num">01</span><h3>사각지대 히트맵</h3>
        <p>행은 AI 엔진(가중치 순), 열은 실제 질문입니다. 칸의 숫자는 최근 4주 동안 그 엔진이 그 질문에서 <b>${esc(b.name)}</b>을(를) 부른 횟수 ÷ 측정 4회. 줄무늬 칸(0)이 사각지대입니다. 칸을 누르면 그 자리에서 AI가 실제로 누굴 골랐는지 보여줍니다.</p>
      </div>
      <div class="card hm-card">
        <div class="hm-scroll">${renderHeatmapTable(d)}</div>
        <div class="hm-legend">
          <span class="lg"><i class="l-blind"></i>사각지대 · 0회</span>
          <span class="lg"><i class="l-weak"></i>약함 · 1/4</span>
          <span class="lg"><i class="l-mid"></i>보통 · 2/4</span>
          <span class="lg"><i class="l-strong"></i>강함 · 3~4/4</span>
          <span class="lg">열 머리의 ‘관심’ = GenRank 질문 검색 관심도 점수</span>
          <span class="lg">측정: ${esc(w4.from_week)} ~ ${esc(w4.to_week)} (4주)</span>
        </div>
      </div>
      <div class="card cell-detail" id="cell-detail"></div>
    </section>`;

    // ---- 02 gaps
    html += `
    <section class="sec" id="sec-gaps">
      <div class="sec-head"><span class="sec-num">02</span><h3>갭 분석 — 1위는 있는데 나는 없는 것</h3>
        <p>같은 카테고리 1위 <b>${esc(bench ? bench.name : '-')}</b>와 비교해 질문·엔진·출처·키워드 중 어디가 비어 있는지 봅니다. 모든 숫자는 GenRank.com의 4주 셀과 최근 1주 인용 데이터 그대로입니다.</p>
      </div>
      ${renderVariants(d)}
      <div class="gap-grid">
        ${renderQuestionGaps(d)}
        ${renderSurfaceGaps(d)}
        ${renderSourceTypes(d)}
        ${renderDomainGaps(d)}
        ${renderKeywords(d)}
        ${renderCoMentions(d)}
      </div>
    </section>`;

    // ---- 03 actions
    html += `
    <section class="sec" id="sec-actions">
      <div class="sec-head"><span class="sec-num">03</span><h3>오늘 바로 고칠 것 — 체크리스트와 복붙 초안</h3>
        <p>사각지대를 겨냥한 실행 카드입니다. 각 카드의 <b>근거</b>는 위 데이터에서 나온 숫자이고, <b>복붙 초안</b>은 대괄호만 실제 제품 수치로 바꿔 바로 쓸 수 있게 만들었습니다. 완료 표시는 이 브라우저에 저장됩니다.</p>
      </div>
      <div class="act-top">
        <div class="act-progress">
          <div class="pbar"><i id="act-bar" style="width:0%"></i></div>
          <span><b id="act-done">0</b> / ${d.actions.length} 완료</span>
        </div>
        <span class="tag gray">P1 지금 · P2 오늘 · P3 이번 주</span>
      </div>
      <div id="action-list">
        ${d.actions.map((a, i) => renderActionCard(a, i)).join('')}
      </div>
    </section>`;

    // ---- 04 evidence
    html += `
    <section class="sec" id="sec-evidence">
      <div class="sec-head"><span class="sec-num">04</span><h3>AI가 실제로 한 말</h3>
        <p>질문별로 6개 엔진이 최근 1주에 실제로 뱉은 답변의 앞부분과, 고른 브랜드·인용한 출처입니다(GenRank.com 측정·발췌). ‘사각지대’ 표시는 최근 4주 언급 0회.</p>
      </div>
      ${d.question_details.map((q, i) => renderQuestionDetail(q, i)).join('')}
    </section>`;

    $('#report').innerHTML = html;
    $('#method-week').textContent = ` 이번 진단: 측정주 ${week.week_start} · 방법론 v${week.methodology_version} · ${m.mode === 'live' ? '실시간 API' : '데모 캐시'}.`;
    state.selected = pickDefaultCell(d);
    paintSelection();
    updateActionProgress();
  }

  // ------------------------------------------------------------ heatmap
  function renderHeatmapTable(d) {
    const { surfaces, questions, cells } = d.heatmap;
    const cmap = new Map(cells.map((c) => [c.q + '|' + c.m, c]));
    const brandId = d.meta.brand.id;
    const brandName = d.meta.brand.name;
    let head = `<thead><tr><th class="hm-corner">AI 엔진 <small>가중치</small></th>`;
    head += questions.map((q) => `<th class="hm-q"><button type="button" data-q="${esc(q.slug)}" title="${esc(q.text)}"><span class="q-kw">${esc(q.keyword)}</span><span class="q-score ${Number(q.search_score) >= 50 ? 'hot' : ''}">관심 ${q.search_score === null || q.search_score === undefined ? '-' : Math.round(q.search_score)}</span></button></th>`).join('');
    head += `<th class="hm-total">합계</th></tr></thead>`;

    const body = surfaces.map((sf) => {
      const tds = questions.map((q) => {
        const c = cmap.get(q.slug + '|' + sf.model_id) || { mentions: 0, trials: 4, state: 'blind' };
        const title = `${q.text} · ${sf.name} · ${c.mentions}/${c.trials}`;
        return `<td><button type="button" class="cell state-${c.state}" data-q="${esc(q.slug)}" data-m="${esc(sf.model_id)}" title="${esc(title)}" aria-label="${esc(title)}">${c.mentions}<small>/${c.trials}</small></button></td>`;
      }).join('');
      const top = sf.top_entity;
      const topTxt = top ? `1위 ${top.name} ${top.mentions}회${brandId && top.name === brandName ? ' (나)' : ''}` : '';
      return `<tr>
        <th class="hm-s ${sf.blind ? 'is-blind' : ''}">
          <span class="sname">${esc(sf.name)}</span>
          <div class="smeta"><span class="wbar"><i style="width:${Math.round(sf.weight * 100)}%"></i></span><span class="wpct">${Math.round(sf.weight * 100)}%</span>${sf.blind ? '<span class="tag coral" style="padding:1px 6px;font-size:10.5px">사각지대</span>' : ''}</div>
          <div class="srank">${esc(topTxt)}</div>
        </th>
        ${tds}
        <td class="hm-rowtotal ${sf.blind ? 'is-blind' : ''}">${sf.mentions}/${sf.trials}</td>
      </tr>`;
    }).join('');
    return `<table class="heatmap"><colgroup><col class="col-s">${questions.map(() => '<col>').join('')}<col class="col-t"></colgroup>${head}<tbody>${body}</tbody></table>`;
  }

  function pickDefaultCell(d) {
    const cells = d.heatmap.cells;
    const w = new Map(d.heatmap.surfaces.map((s) => [s.model_id, s.weight]));
    const score = new Map(d.heatmap.questions.map((q) => [q.slug, Number(q.search_score) || 0]));
    const blind = cells.filter((c) => c.state === 'blind');
    const pool = blind.length ? blind.slice() : cells.slice();
    pool.sort((a, b) => ((b.top.length === 0) - (a.top.length === 0)) || (w.get(b.m) - w.get(a.m)) || (score.get(b.q) - score.get(a.q)));
    return pool[0] || null;
  }

  function paintSelection() {
    const d = state.diag;
    if (!d) return;
    const sel = state.selected;
    $$('#report .cell').forEach((el) => {
      el.classList.toggle('is-selected', !!sel && el.dataset.q === sel.q && el.dataset.m === sel.m);
    });
    $$('#report .hm-q button').forEach((el) => el.classList.toggle('is-col-active', !!sel && el.dataset.q === sel.q));
    const box = $('#cell-detail');
    if (box) box.innerHTML = sel ? renderCellDetail(d, sel.q, sel.m) : '';
    simRender();
  }

  // ------------------------------------------------------------ 점령 시뮬레이터
  function simHas(q, m) { return sim.some((x) => x.q === q && x.m === m); }
  function simWeight(m) { const sf = (state.diag.heatmap.surfaces || []).find((s) => s.model_id === m); return sf ? Number(sf.weight) : 0; }
  function simDen(d) { return d.heatmap.cells.reduce((a, c) => a + c.trials * simWeight(c.m), 0); }
  function simGain(q, m) {
    const d = state.diag;
    if (!d) return 0;
    const c = d.heatmap.cells.find((x) => x.q === q && x.m === m);
    const den = simDen(d);
    if (!c || !den) return 0;
    return ((c.trials - c.mentions) * simWeight(m) / den) * 100;
  }
  function simExample(d) {
    const base = Number(d.summary.visibility_score) || 0;
    const sel = pickDefaultCell(d);
    if (!sel) return '';
    const q = d.heatmap.questions.find((x) => x.slug === sel.q);
    const sf = d.heatmap.surfaces.find((s) => s.model_id === sel.m);
    if (!q || !sf) return '';
    const g = simGain(sel.q, sel.m);
    return `예: 가중치가 가장 큰 사각지대 <b>${esc(sf.name)}(${Math.round(sf.weight * 100)}%) × ‘${esc(q.text)}’</b>을 4주 중 4번 모두 부르게 만들면 <b>${base.toFixed(1)} → ${Math.min(100, base + g).toFixed(1)} (+${g.toFixed(1)})</b>. 1번만 불려도 +${(g / Math.max(1, sel.trials)).toFixed(2)}점입니다.`;
  }
  function simRender() {
    const d = state.diag;
    if (!d || !d.heatmap) return;
    const base = Number(d.summary.visibility_score) || 0;
    const add = sim.reduce((a, t) => a + simGain(t.q, t.m), 0);
    const $b = $('#sim-base'), $n = $('#sim-next'), $dl = $('#sim-delta'), $t = $('#sim-targets');
    if ($b) $b.textContent = base.toFixed(1);
    if ($n) $n.textContent = Math.min(100, base + add).toFixed(1);
    if ($dl) $dl.textContent = add > 0 ? `+${add.toFixed(1)}점` : '';
    if ($t) {
      if (!sim.length) {
        $t.innerHTML = `<p class="cd-empty">아직 고른 칸이 없습니다. ${simExample(d)}</p>`;
      } else {
        $t.innerHTML = sim.map((t) => {
          const q = d.heatmap.questions.find((x) => x.slug === t.q);
          const sf = d.heatmap.surfaces.find((x) => x.model_id === t.m);
          return `<span class="sim-tag">${esc(q ? q.keyword : t.q)} × ${esc(sf ? sf.name : t.m)} <b>+${simGain(t.q, t.m).toFixed(1)}</b><button type="button" data-sim-rm="1" data-sim-q="${esc(t.q)}" data-sim-m="${esc(t.m)}" aria-label="이 칸 빼기">×</button></span>`;
        }).join('');
      }
    }
    $$('#cell-detail .sim-add').forEach((b) => {
      const on = simHas(b.dataset.q, b.dataset.m);
      b.textContent = on ? '점령 대상에서 빼기' : `점령 대상에 넣기 · 4/4 채우면 +${simGain(b.dataset.q, b.dataset.m).toFixed(1)}점`;
    });
  }
  function simToggle(q, m) {
    const i = sim.findIndex((x) => x.q === q && x.m === m);
    if (i >= 0) sim.splice(i, 1); else sim.push({ q, m });
    paintSelection();
  }
  function simRemove(q, m) {
    const i = sim.findIndex((x) => x.q === q && x.m === m);
    if (i >= 0) sim.splice(i, 1);
    paintSelection();
  }

  function grLinks() { return (EMBED && EMBED.gr) || { cat: '', sources: 'https://www.genrank.com/ko-kr/sources', q: {}, e: {}, eName: {} }; }

  function renderCellDetail(d, qSlug, mId) {
    const q = d.heatmap.questions.find((x) => x.slug === qSlug);
    const sf = d.heatmap.surfaces.find((x) => x.model_id === mId);
    const c = d.heatmap.cells.find((x) => x.q === qSlug && x.m === mId);
    if (!q || !sf || !c) return '';
    const brand = d.meta.brand;
    const gr = grLinks();
    const tops = c.top || [];
    const cites = Array.from(new Set(c.citations || []));
    const topHtml = tops.length
      ? `<ol class="rank-list">${tops.map((t, i) => {
        const url = gr.e[t.id] || gr.eName[t.name];
        const gl = url ? ` <a class="gr-mini" href="${esc(url)}" target="_blank" rel="noopener">GenRank ↗</a>` : '';
        return `<li><span class="rk">${t.rank ?? i + 1}</span><span class="rname ${brand.id && t.id === brand.id ? 'is-brand' : ''}">${esc(t.name)}${brand.id && t.id === brand.id ? ' (내 브랜드)' : ''}</span>${gl}</li>`;
      }).join('')}</ol>`
      : `<p class="cd-empty">이 엔진은 이 질문에서 브랜드를 한 명도 부르지 않았어요.${c.mentions === 0 ? ' 그래서 위 칸이 사각지대입니다.' : ''}</p>`;
    const citeHtml = cites.length
      ? `<div class="cite-chips">${cites.map((x) => `<span class="cite-chip">${esc(x)}</span>`).join('')}</div>`
      : `<p class="cd-empty">이 답변은 출처를 인용하지 않았어요.</p>`;
    const quoteHtml = c.quote
      ? `<blockquote class="quote"><span class="qsrc">실제 답변 발췌 · ${esc(sf.name)} · ‘${esc(q.text)}’ · 최근 1주 (GenRank.com 측정)</span>${esc(c.quote)}</blockquote>`
      : '';
    const qUrl = gr.q[qSlug] || ('https://www.genrank.com/ko-kr/q/' + encodeURIComponent(qSlug));
    const qPage = '/q/' + encodeURIComponent(qSlug);
    const gain = simGain(qSlug, mId);
    const on = simHas(qSlug, mId);
    return `
      <div class="cd-head">
        <div>
          <div class="cd-q">질문 · <a href="${qPage}">${esc(q.text)}</a> <a class="gr-ext" href="${esc(qUrl)}" target="_blank" rel="noopener">GenRank.com에서 이 질문 보기 ↗</a></div>
          <h4 class="cd-title">${esc(q.keyword)} <span style="font-weight:600;color:var(--muted);font-size:14px">× ${esc(sf.name)}</span></h4>
          <div class="cd-sub">엔진 가중치 ${Math.round(sf.weight * 100)}% · 4주 측정 ${c.trials}회 중 내 브랜드 언급 ${c.mentions}회 · 질문 검색 관심도 ${q.search_score ?? '-'}</div>
        </div>
        <div class="cd-mstat"><span class="tag ${c.mentions === 0 ? 'coral' : 'teal'}">${c.mentions === 0 ? '사각지대' : '노출 ' + c.mentions + '/' + c.trials}</span><button type="button" class="btn-ghost sim-add" data-q="${esc(qSlug)}" data-m="${esc(mId)}">${on ? '점령 대상에서 빼기' : `점령 대상에 넣기 · 4/4 채우면 +${gain.toFixed(1)}점`}</button></div>
      </div>
      <div class="cd-grid">
        <div class="cd-box"><h5>이 엔진이 이 질문에서 고른 브랜드</h5>${topHtml}</div>
        <div class="cd-box"><h5>이 답변이 인용한 출처 <a class="gr-mini" href="${esc(gr.sources)}" target="_blank" rel="noopener">GenRank 출처 지수 ↗</a></h5>${citeHtml}</div>
      </div>
      ${quoteHtml}`;
  }

  // ------------------------------------------------------------ gap cards
  function renderVariants(d) {
    const v = d.gaps.variants;
    if (!v || !v.count) return '';
    const tok = (v.tokens || [])[0] || '';
    const chips = v.items.map((x) => `<span class="oc">${esc(x.name)} <small>${x.rank ? x.rank + '위 · ' : ''}${x.mentions}회</small></span>`).join('');
    const more = v.count > v.items.length ? `<span class="oc">외 ${v.count - v.items.length}개</span>` : '';
    return `<div class="card variant-card">
      <div class="vc-flag">!</div>
      <div class="vc-body">
        <h4>제품명 분산 — ‘${esc(tok)}’ 이름이 GenRank 인덱스에 <b>${v.count + 1}개</b>로 나뉘어 있어요</h4>
        <p>내 엔티티 <b>${esc(d.meta.brand.name)}</b>${josaEul(d.meta.brand.name)} 4주 <b>${v.brand_mentions}회</b> 불리는 동안, 같은 이름을 쓰는 다른 제품명이 ${v.count}개 있습니다. 합치면 <b>${v.family_mentions}회</b>로 이 카테고리 단일 엔티티 최다(${v.top_single_entity_mentions}회)보다 많아요. <small>(진단용 참고 합산 · GenRank 공식 순위 아님)</small></p>
        <p>AI가 답할 때 다른 제품명을 쓰면 이 진단에선 0회로 잡히니, 공식몰·쇼핑 상품명을 ‘${esc(tok)} [대표 제품명]’ 하나로 통일하는 게 먼저예요.</p>
        <div class="only-chips">${chips}${more}</div>
      </div>
    </div>`;
  }

  function josaEul(word) {
    const w = String(word || '').trim();
    let ch = '';
    for (let i = w.length - 1; i >= 0; i--) { if (!')]}”"\'’.'.includes(w[i])) { ch = w[i]; break; } }
    if (!ch) return '는';
    const code = ch.charCodeAt(0);
    if (code >= 0xAC00 && code <= 0xD7A3) return ((code - 0xAC00) % 28) ? '은' : '는';
    if (/[0-9]/.test(ch)) return '013678'.includes(ch) ? '은' : '는';
    if (/[a-zA-Z]/.test(ch)) return 'aeiouyAEIOUY'.includes(ch) ? '는' : '은';
    return '는';
  }

  function renderQuestionGaps(d) {
    const list = d.gaps.questions.slice().sort((a, b) => (b.brand_mentions - a.brand_mentions) || ((b.search_score || 0) - (a.search_score || 0)));
    const max = Math.max(1, ...list.map((x) => Math.max(x.brand_mentions, x.leader ? x.leader.mentions : 0)));
    const rows = list.map((x) => {
      const lm = x.leader ? x.leader.mentions : 0;
      const leadName = x.leader ? (x.leader.name === d.meta.brand.name ? '나' : x.leader.name) : '-';
      return `<div class="g-row">
        <div class="g-top">
          <span class="g-name">${esc(x.keyword)} <small>관심 ${x.search_score ?? '-'}</small></span>
          <span class="g-nums">${x.blind ? '<span class="mine-blind">사각지대</span> · ' : ''}내 <b>${x.brand_mentions}</b> · 1위 <b>${esc(leadName)}</b> ${lm}</span>
        </div>
        <div class="bar2">
          <div class="b2 mine"><i style="width:${(x.brand_mentions / max * 100).toFixed(1)}%"></i></div>
          <div class="b2 lead"><i style="width:${(lm / max * 100).toFixed(1)}%"></i></div>
        </div>
      </div>`;
    }).join('');
    return `<div class="card gap-card">
      <h4>질문 커버리지 <span class="tag coral" style="margin-left:4px">${d.summary.blind_question_count}개 질문 사각지대</span></h4>
      <p class="g-desc">질문마다 4주 언급 수(6개 엔진 합). ‘관심’은 GenRank 질문 검색 관심도 점수(0~100).</p>
      <div class="g-list">${rows}</div>
      <div class="b2-legend"><span class="mine">내 브랜드 언급</span><span>같은 질문 1위 브랜드</span></div>
    </div>`;
  }

  function renderSurfaceGaps(d) {
    const list = d.gaps.surfaces;
    const rows = list.map((sf) => {
      const prof = (sf.source_types || []).slice(0, 3).map((t) => `${esc(t.type_ko)} ${Math.round(t.share * 100)}%`).join(' · ');
      const eds = (sf.cited_domains || []).slice(0, 3).map((x) => esc(x.domain)).join(', ');
      return `<div class="g-row">
        <div class="g-top">
          <span class="g-name">${esc(sf.name)} <small>가중치 ${Math.round(sf.weight * 100)}%</small></span>
          <span class="g-nums">${sf.blind ? '<span class="mine-blind">사각지대</span> · ' : ''}내 <b>${sf.mentions}</b>/${sf.trials}</span>
        </div>
        <div class="bar"><i class="mine ${sf.mentions === 0 ? 'zero' : ''}" style="width:${Math.max(0, Math.min(100, sf.rate * 100)).toFixed(1)}%"></i></div>
        <div class="sprofile">이 엔진 1위 <b>${esc(sf.top_entity ? sf.top_entity.name : '-')}</b> ${sf.top_entity ? sf.top_entity.mentions + '회' : ''}${prof ? ` · 주로 인용 <b>${prof}</b>` : ''}${eds ? ` · ${eds}` : ''}</div>
      </div>`;
    }).join('');
    return `<div class="card gap-card">
      <h4>엔진 커버리지</h4>
      <p class="g-desc">엔진(가중치)별 4주 언급 수. ‘주로 인용’은 이 엔진이 이 카테고리 답변에서 인용한 출처 유형 비중입니다.</p>
      <div class="g-list">${rows}</div>
    </div>`;
  }

  function renderSourceTypes(d) {
    const types = d.gaps.sources.category_types || [];
    const max = Math.max(1, ...types.map((t) => t.responses));
    const answers = (d.gaps.sources.answers || []).reduce((a, x) => a + (x.answers || 0), 0);
    const rows = types.map((t) => `<div class="tb">
        <span class="tb-name">${esc(t.type_ko)}</span>
        <span class="tb-bar"><i style="width:${(t.responses / max * 100).toFixed(1)}%"></i></span>
        <span class="tb-val"><b>${t.responses}</b>답변 · ${Math.round(t.share * 100)}%</span>
      </div>`).join('');
    return `<div class="card gap-card">
      <h4>출처 유형 — AI 답변 ${answers}개가 인용한 것</h4>
      <p class="g-desc">최근 1주(${esc(d.gaps.sources.week_start || '')}) 답변의 인용 출처를 유형별로 묶었습니다. 한 답변이 여러 유형을 인용하면 유형마다 셉니다.</p>
      <div class="type-bars">${rows}</div>
    </div>`;
  }

  function renderDomainGaps(d) {
    const doms = (d.gaps.sources.category_domains || []).slice(0, 12);
    const rows = doms.map((x) => `<tr>
        <td class="dom">${esc(x.domain)}<small>${esc(x.type_ko)}${x.url && x.url.title ? ' · “' + esc(String(x.url.title).slice(0, 34)) + '”' : ''}</small></td>
        <td class="num">${x.responses}</td>
        <td class="c ${x.benchmark_cited ? 'yes' : 'no'}">${x.benchmark_cited ? '✓' : '·'}</td>
        <td class="c ${x.brand_cited ? 'yes' : 'no'}">${x.brand_cited ? '✓' : '·'}</td>
      </tr>`).join('');
    const only = (d.gaps.sources.leader_only_domains || []).slice(0, 10).map((x) => `<span class="oc">${esc(x.domain)} <small>${x.answers}답변</small></span>`).join('');
    const mine = (d.gaps.sources.brand_sources || []).slice(0, 10).map((x) => `<span class="oc mine">${esc(x.domain)} <small>${x.answers}답변</small></span>`).join('');
    return `<div class="card gap-card">
      <h4>도메인 갭 — 1위만 가진 출처</h4>
      <p class="g-desc">최근 1주 답변에 가장 많이 인용된 도메인. ‘1위’는 카테고리 1위 브랜드(${esc(d.meta.benchmark ? d.meta.benchmark.name : '-')})가 불린 답변, ‘나’는 내 브랜드가 불린 답변에서 인용된 비율입니다.</p>
      <div style="overflow-x:auto"><table class="src-table">
        <thead><tr><th>도메인</th><th class="num">인용 답변</th><th class="c">1위</th><th class="c">나</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
      <div class="subhead">1위만 가진 출처 (${d.gaps.sources.leader_only_domains ? d.gaps.sources.leader_only_domains.length : 0}개)</div>
      <div class="only-chips">${only || '<span class="cd-empty">없음</span>'}</div>
      <div class="subhead">내가 이미 가진 출처</div>
      <div class="only-chips">${mine || '<span class="cd-empty">아직 AI 답변에 내 브랜드가 불린 적이 없어 인용 출처가 없습니다.</span>'}</div>
    </div>`;
  }

  function renderKeywords(d) {
    const kws = d.gaps.keywords || [];
    const blind = kws.filter((k) => !k.covered), cov = kws.filter((k) => k.covered);
    return `<div class="card gap-card">
      <h4>키워드 갭</h4>
      <p class="g-desc">질문 문장에서 뽑은 키워드입니다. 빨간 키워드가 내 이름 없이 답변이 만들어지는 질문입니다.</p>
      <div class="subhead">사각지대 키워드 ${blind.length}개</div>
      <div class="kw-chips">${blind.map((k) => `<span class="kw blind">${esc(k.keyword)} <small>${k.search_score ?? '-'}점</small></span>`).join('') || '<span class="cd-empty">없음</span>'}</div>
      <div class="subhead">내가 들어가 있는 키워드 ${cov.length}개</div>
      <div class="kw-chips">${cov.map((k) => `<span class="kw covered">${esc(k.keyword)} <small>${k.mentions}회</small></span>`).join('') || '<span class="cd-empty">없음</span>'}</div>
    </div>`;
  }

  function renderCoMentions(d) {
    const co = d.gaps.co_mentions || { brand: [], benchmark: [] };
    const bn = new Set(co.benchmark.map((x) => x.name));
    const bHtml = (co.brand || []).map((x) => `<span class="co ${bn.has(x.name) ? 'overlap' : ''}">${esc(x.name)} <b>${x.answers}</b></span>`).join('') || '<span class="cd-empty">아직 함께 불린 브랜드가 없습니다.</span>';
    const mHtml = (co.benchmark || []).map((x) => `<span class="co">${esc(x.name)} <b>${x.answers}</b></span>`).join('') || '<span class="cd-empty">-</span>';
    return `<div class="card gap-card">
      <h4>함께 불리는 경쟁사</h4>
      <p class="g-desc">같은 답변에서 나란히 언급된 횟수(최근 4주). 노란 칩은 나와 1위가 함께 언급한 상대입니다.</p>
      <div class="co-cols">
        <div><div class="subhead" style="margin-top:0">나와 함께 불리는 브랜드</div><div class="co-list">${bHtml}</div></div>
        <div><div class="subhead" style="margin-top:0">1위와 함께 불리는 브랜드</div><div class="co-list">${mHtml}</div></div>
      </div>
    </div>`;
  }

  // ------------------------------------------------------------ actions
  function renderActionCard(a, i) {
    const key = actKey(a.id);
    const isDone = !!state.checked[key];
    const ev = a.evidence.map((e) => `<li>${esc(e)}</li>`).join('');
    const st = a.steps.map((s) => `<li>${esc(s)}</li>`).join('');
    return `<article class="action card ${isDone ? 'is-done' : ''}" data-action="${esc(a.id)}">
      <div class="act-main">
        <div class="act-check">
          <input type="checkbox" id="chk-${i}" data-check="${esc(a.id)}" ${isDone ? 'checked' : ''}>
          <label class="box" for="chk-${i}" aria-label="완료 표시"><svg viewBox="0 0 16 16" fill="none"><path d="M3 8.5l3.2 3.2L13 4.5" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></label>
        </div>
        <div class="act-content">
          <div class="act-meta"><span class="prio ${esc(a.priority)}">${esc(a.priority)}</span><span class="act-chan">${esc(a.channel)}</span><span class="act-hours">약 ${a.hours}시간</span></div>
          <h4>${esc(a.title)}</h4>
          <p class="act-why">${esc(a.why)}</p>
          <span class="act-target">겨냥: ${esc(a.target ? a.target.label : '')}</span>
        </div>
      </div>
      <div class="act-body">
        <details ${i === 0 ? 'open' : ''}>
          <summary>근거 ${a.evidence.length} · 실행 ${a.steps.length}단계 · 복붙 초안 보기</summary>
          <div class="act-grid">
            <div><div class="subhead">왜 이 카드인가</div><ul class="ev-list">${ev}</ul></div>
            <div><div class="subhead">실행 순서</div><ol class="steps-list">${st}</ol></div>
            <div class="draft">
              <div class="draft-head"><span>복붙 초안 — ${esc(a.draft.label)}</span><button type="button" class="copy-btn" data-copy="${esc(a.id)}">복사</button></div>
              <pre>${esc(a.draft.text)}</pre>
            </div>
          </div>
        </details>
      </div>
    </article>`;
  }

  function updateActionProgress() {
    const d = state.diag;
    if (!d) return;
    const done = d.actions.filter((a) => state.checked[actKey(a.id)]).length;
    const el = $('#act-done');
    if (el) el.textContent = String(done);
    const bar = $('#act-bar');
    if (bar) bar.style.width = (d.actions.length ? (done / d.actions.length * 100) : 0) + '%';
  }

  // ------------------------------------------------------------ evidence
  function renderQuestionDetail(q, i) {
    const per = q.per_model.map((pm) => {
      const top = pm.top && pm.top.length
        ? '고른 브랜드: ' + pm.top.map((t, j) => `<b>${t.rank ?? j + 1}. ${esc(t.name)}</b>`).join(' · ')
        : '이 엔진은 이 질문에서 브랜드를 한 명도 부르지 않았어요.';
      const citesRaw = (pm.citations || []).filter((c, i, arr) => arr.findIndex((x) => x.domain === c.domain) === i);
      const cites = citesRaw.length
        ? `<div class="qm-cites">${citesRaw.map((c) => `<span class="cite-chip" title="${esc(c.title || '')}">${esc(c.domain)}</span>`).join('')}</div>` : '';
      const quote = pm.quote
        ? `<blockquote class="quote"><span class="qsrc">답변 발췌 · ${esc(pm.name)} · 최근 1주</span>${esc(pm.quote)}</blockquote>` : '';
      return `<div class="qm ${pm.brand_mentions === 0 ? 'is-blind' : ''}">
        <div class="qm-head"><span class="qm-name">${esc(pm.name)}</span><span class="qm-w">${Math.round(pm.weight * 100)}%</span><span class="qm-m">내 브랜드 ${pm.brand_mentions}/${pm.trials}</span></div>
        <div class="qm-top">${top}</div>
        ${cites}
        ${quote}
      </div>`;
    }).join('');
    const lead = q.leaders && q.leaders[0];
    return `<details class="qacc card" ${i === 0 ? 'open' : ''}>
      <summary>
        <span class="chev" aria-hidden="true"><svg width="10" height="10" viewBox="0 0 10 10" fill="none"><path d="M3 1.5L7 5l-4 3.5" stroke="#3B4753" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
        <div class="q-main">
          <div class="q-kw">${esc(q.keyword)} ${q.blind ? '<span class="tag coral">사각지대</span>' : '<span class="tag teal">노출</span>'}<span class="qm-w">관심 ${q.search_score ?? '-'}</span></div>
          <div class="q-txt">“${esc(q.text)}” · ${q.engine_blind_count}/6 엔진에서 0회</div>
        </div>
        <div class="q-side">내 언급 <b>${q.brand_mentions}/${q.trials}</b> · 1위 <b>${esc(lead ? lead.name : '-')}</b> ${lead ? lead.mentions + '회' : ''}</div>
      </summary>
      <div class="q-body">${per}</div>
    </details>`;
  }

  // ------------------------------------------------------------ events
  function onReportClick(e) {
    const cell = e.target.closest('.cell');
    if (cell) {
      state.selected = { q: cell.dataset.q, m: cell.dataset.m };
      paintSelection();
      const box = $('#cell-detail');
      if (box && box.getBoundingClientRect().top > window.innerHeight - 80) box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      return;
    }
    const qbtn = e.target.closest('.hm-q button');
    if (qbtn) {
      const q = qbtn.dataset.q;
      const d = state.diag;
      const sf = d.heatmap.surfaces.find((s) => s.blind) || d.heatmap.surfaces[0];
      state.selected = { q, m: sf.model_id };
      paintSelection();
      return;
    }
    const simBtn = e.target.closest('.sim-add');
    if (simBtn) { simToggle(simBtn.dataset.q, simBtn.dataset.m); return; }
    const simRm = e.target.closest('[data-sim-rm]');
    if (simRm) { simRemove(simRm.dataset.simQ, simRm.dataset.simM); return; }
    const copyBtn = e.target.closest('[data-copy]');
    if (copyBtn) {
      const a = state.diag.actions.find((x) => x.id === copyBtn.dataset.copy);
      if (!a) return;
      const text = a.draft.text;
      const done = () => { toast('초안을 클립보드에 복사했어요'); copyBtn.textContent = '복사됨 ✓'; setTimeout(() => { copyBtn.textContent = '복사'; }, 1500); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
      } else fallbackCopy(text, done);
      return;
    }
    if (e.target.closest('#btn-print')) { window.print(); return; }
  }

  function fallbackCopy(text, done) {
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); done(); } catch (err) { toast('복사에 실패했어요 — 초안을 직접 선택해 복사해 주세요'); }
    document.body.removeChild(ta);
  }

  function onReportChange(e) {
    const cb = e.target.closest('[data-check]');
    if (!cb) return;
    const id = cb.dataset.check;
    state.checked[actKey(id)] = cb.checked;
    if (!cb.checked) delete state.checked[actKey(id)];
    try { localStorage.setItem('xray_checked_v1', JSON.stringify(state.checked)); } catch (err) { /* ignore */ }
    const card = cb.closest('.action');
    if (card) card.classList.toggle('is-done', cb.checked);
    updateActionProgress();
  }

  window.addEventListener('hashchange', () => { if (state.boot) handleHash(); });
  document.addEventListener('DOMContentLoaded', init);
  if (document.readyState !== 'loading') init();
})();
