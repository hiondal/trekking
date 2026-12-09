/* 코스 고르기 · 함께 걷기 시작 묶음: 12 쉼터 목록 · 13 쉼터 상세 · 14 다음에 갈 길 담기 · 15 길 정보 내려받기
   16 함께 걷기 요청 · 17 함께 걷기 참여 요청 · 18 위치 동의 · 19 시작 확인  (맡은 사람: 데브-프론트) */
(function () {
  const { ui, data } = App;
  const C = data.course;
  const ME = data.me.nick;      // 엄마
  const SP = data.me.spouse;    // 아빠

  /* ───────── 도우미 ───────── */
  // 같은 화면의 다른 상태로 바꿈(뒤로 가기 기록을 늘리지 않음)
  const swap = (target) => { history.replaceState(null, '', '#/' + target); App.render(); };
  // 아래 창 · 내려받기를 마치고 밑 화면으로 돌아감 + 잠깐 알림
  const returnTo = (id, msg) => {
    const last = App.hist[App.hist.length - 1];
    if (last && last.split('/')[0] === id) App.hist.pop();
    location.hash = '#/' + id;
    if (msg) setTimeout(() => App.toast(msg), 120);
  };
  const courseRow = (o = {}) => ui.row({ thumb: C.img, title: C.name, sub: `${C.km}km · 예상 ${C.time} · 쉼터 4곳`, go: o.go === undefined ? '11' : o.go });
  const dot = (ok) => `<span class="${ok ? 'dot-ok' : 'dot-no'}">${icon(ok ? 'check' : 'alert')}</span>`;
  const waitDot = () => `<span class="dot-no" style="background:var(--surface-sunken);color:var(--ink-sub)">${icon('clock')}</span>`;
  const stateText = (st) => st === 'ok' ? '<span class="label t-primary">됨</span>'
    : st === 'wait' ? '<span class="label sub">받는 중</span>'
      : '<span class="label t-warn">덜 됨</span>';

  /* 쉼터 자료(예시 데이터 + 화면에 필요한 자세한 값) */
  const STOPS = [
    { key: 'toilet', type: 'toilet', name: data.stops[0].name, where: '출발점 바로 앞', has: '화장실 · 손 씻는 곳', open: '6:00 ~ 20:00', date: '12월 2일', img: 'restroom' },
    { key: '', type: 'bench', name: data.stops[1].name, where: `앞 쉼터에서 ${data.stops[1].min}분`, has: '벤치 6개 · 그늘 있음', date: '12월 2일', img: 'bench' },
    { key: 'shade', type: 'shade', name: data.stops[2].name, where: `앞 쉼터에서 ${data.stops[2].min}분`, has: '그늘막 · 벤치 2개', date: '11월 28일' },
    { key: 'cafe', type: 'cafe', name: data.stops[3].name, where: `앞 쉼터에서 ${data.stops[3].min}분`, has: '찻집 · 화장실', open: '10:00 ~ 17:00', date: '11월 30일' },
    { key: 'end', type: 'toilet', name: data.stops[4].name, where: `앞 쉼터에서 ${data.stops[4].min}분 · 도착점`, has: '화장실 · 손 씻는 곳', open: '늘 열림', date: '12월 2일', img: 'restroom' },
  ];
  // 상태: ok(확인함) · checking(확인 뒤 6개월 지나 다시 확인 중) · unknown(이용 상태 미확인)
  const statusLine = (s, st) => st === 'checking'
    ? `${ui.badge('다시 확인 중', 'warn', 'refresh')} <span class="sub">마지막 확인 5월 28일</span>`
    : st === 'unknown'
      ? `${ui.badge('미확인', '', 'help')} <span class="sub">아직 현장 확인 전</span>`
      : `<span class="t-primary" style="display:inline-flex;align-items:center;gap:4px">${icon('checkCircle')}${s.date} 확인</span>`;

  /* ───────── 12 쉼터 목록 ───────── */
  App.define('12', {
    variants: [
      { id: '', label: '기본(모두 확인함)' },
      { id: 'checking', label: '다시 확인 중' },
      { id: 'unknown', label: '미확인' },
    ],
    note: '아이콘 모양 + 글자(화장실 · 벤치 · 그늘 · 찻집)로 구분해 색 없이도 알아봄. 모든 줄에 확인 날짜, 확인 뒤 6개월이 지나면 \'다시 확인 중\', 현장 확인 전이면 \'미확인\'. 줄을 누르면 13.',
    render({ v }) {
      const rows = STOPS.map((s, i) => {
        const st = v === 'checking' && i === 2 ? 'checking' : v === 'unknown' && i === 3 ? 'unknown' : 'ok';
        const go = st === 'checking' ? '13/checking' : st === 'unknown' ? '13/unknown' : '13' + (s.key ? '/' + s.key : '');
        return `<button class="row" data-go="${go}" style="align-items:flex-start">
          <span class="ibox ${App.stopTone[s.type]}">${icon(App.stopIcon[s.type])}</span>
          <span class="row-main">
            <span class="row-title" style="display:block">${i + 1}. ${s.name}</span>
            <span class="row-sub" style="display:block">${App.stopLabel[s.type]} · ${s.where}</span>
            <span class="row-sub" style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:6px">${statusLine(s, st)}</span>
          </span>${icon('chevron', 'chev')}</button>`;
      }).join('');
      return `<div class="scr">${ui.topbar({ title: '쉼터 목록' })}
        <div class="scr-body">
          ${ui.headline(C.name, '출발점에서 걷는 순서예요')}
          <div class="chips mt-12">${ui.badge('쉼터 4곳', 'rest', 'bench')}${ui.badge('화장실 2곳', 'toilet', 'toilet')}</div>
          ${v === 'checking' ? `<div class="mt-16">${ui.banner({ tone: 'warn', icon: 'refresh', text: '확인한 지 6개월이 지난 곳은 같이걷길이 다시 확인하고 있어요' })}</div>` : ''}
          ${v === 'unknown' ? `<div class="mt-16">${ui.banner({ tone: 'neutral', icon: 'help', text: '\'미확인\'은 아직 현장에서 보지 못한 곳이에요. 다른 쉼터를 먼저 생각해 두세요' })}</div>` : ''}
          <div class="list mt-16">${rows}</div>
          <p class="body-sm muted mt-16" style="padding:0 4px">확인 날짜는 같이걷길이 현장에서 직접 본 날이에요. 6개월이 지나면 다시 확인해요.</p>
        </div>
      </div>`;
    },
  });

  /* ───────── 13 쉼터 상세 ───────── */
  App.define('13', {
    variants: [
      { id: '', label: '벤치 쉼터' },
      { id: 'toilet', label: '화장실' },
      { id: 'shade', label: '그늘막' },
      { id: 'cafe', label: '찻집' },
      { id: 'end', label: '도착점 화장실' },
      { id: 'checking', label: '다시 확인 중' },
      { id: 'unknown', label: '미확인' },
      { id: 'reported', label: '알려 준 뒤' },
    ],
    note: '[잠겼어요] · [없어졌어요]를 누르면 운영자 목록에 접수되고 "알려 주셔서 고마워요". 알려 준 것만으로 쉼터 상태는 바뀌지 않음(운영자가 확인한 뒤 바뀜). 걷는 중에도 두 번 안에 누를 수 있게 단추를 위쪽에 둠.',
    render({ v }) {
      const st = v === 'checking' ? 'checking' : v === 'unknown' ? 'unknown' : 'ok';
      const s = v === 'checking' ? STOPS[2] : v === 'unknown' ? STOPS[3] : (STOPS.find((x) => x.key === v) || STOPS[1]);
      const photo = s.img && st === 'ok'
        ? `<div class="photo" style="background-image:url('${App.img(s.img)}');aspect-ratio:2/1;border-radius:var(--radius-lg)" role="img" aria-label="${s.name} 사진"></div>`
        : `<div class="card flat center" style="padding:28px 20px"><span class="ibox lg ${App.stopTone[s.type]}" style="margin:0 auto 12px">${icon(App.stopIcon[s.type])}</span><p class="body-sm sub" style="margin:0">사진은 현장 확인 때 찍어 올려요</p></div>`;
      const checkVal = st === 'checking' ? `${ui.badge('다시 확인 중', 'warn')} 5월 28일` : st === 'unknown' ? ui.badge('미확인') : s.date;
      const reported = v === 'reported';
      return `<div class="scr">${ui.topbar({ title: s.name })}
        <div class="scr-body">
          ${reported ? `<div style="margin-bottom:12px">${ui.banner({ tone: 'success', icon: 'checkCircle', title: '알려 주셔서 고마워요', text: '같이걷길이 현장을 확인한 뒤 바꿀게요' })}</div>` : ''}
          ${photo}
          <div class="mt-16" style="padding:0 4px">
            ${ui.badge(App.stopLabel[s.type] + (s.type === 'bench' ? ' 쉼터' : ''), App.stopTone[s.type] === 'primary' ? 'primary' : App.stopTone[s.type], App.stopIcon[s.type])}
            <h1 class="title-1" style="margin:10px 0 0">${s.name}</h1>
            <p class="body sub" style="margin:4px 0 0">${s.where}</p>
          </div>
          <div class="card mt-16">${ui.kv([['있는 것', s.has]].concat(s.open ? [['여는 시간', s.open]] : [], [['마지막 확인', checkVal]]))}<p class="body-sm sub" style="margin:4px 0 0">${st === 'unknown' ? '아직 같이걷길이 현장에서 보지 못했어요' : st === 'checking' ? '마지막으로 현장에서 확인한 날이에요' : '같이걷길 운영자가 현장에서 확인했어요'}</p></div>
          ${st === 'checking' ? `<div class="mt-12">${ui.banner({ tone: 'warn', icon: 'refresh', text: '확인한 지 6개월이 지나 다시 확인하고 있어요. 그사이 달라졌을 수 있어요' })}</div>` : ''}
          ${st === 'unknown' ? `<div class="mt-12">${ui.banner({ tone: 'neutral', icon: 'help', text: '아직 현장에서 확인하지 못했어요. 열려 있는지 알 수 없어요' })}</div>` : ''}

          <div class="section-title">가 보니 달랐나요?</div>
          <div class="btn-row">
            <button class="btn btn-secondary" data-report="locked">${icon('lock')}<span>잠겼어요</span></button>
            <button class="btn btn-secondary" data-report="gone">${icon('x')}<span>없어졌어요</span></button>
          </div>
          <p class="body-sm sub mt-12" style="padding:0 4px">다음에 오는 분이 헛걸음하지 않게 알려 주세요. 같이걷길이 확인한 뒤 바꿔요.</p>
        </div>
      </div>`;
    },
    mount(root) {
      root.querySelectorAll('[data-report]').forEach((b) => b.addEventListener('click', () => {
        swap('13/reported');
        App.toast('알려 주셔서 고마워요');
      }));
    },
  });

  /* ───────── 14 다음에 갈 길 담기(아래 창) ───────── */
  // 예시 달력: 앱 예시 데이터(12월 13일 토요일)에 맞춰 1일을 월요일로 그림. 오늘은 9일, 지난 날은 고를 수 없음
  const calendar = () => {
    const days = ['월', '화', '수', '목', '금', '토', '일'];
    const head = days.map((d, i) => `<span style="text-align:center;font:600 18px/1 var(--font-sans);color:${i > 4 ? 'var(--rest-ink)' : 'var(--ink-sub)'};padding:6px 0">${d}</span>`).join('');
    let cells = '';
    for (let d = 1; d <= 31; d++) {
      if (d < 9) cells += `<span style="display:flex;align-items:center;justify-content:center;min-height:48px;font:500 18px/1 var(--font-sans);color:var(--ink-muted);text-decoration:line-through" aria-label="${d}일 지난 날">${d}</span>`;
      else cells += `<button class="chip${d === 13 ? ' on' : ''}" data-chip style="padding:0;justify-content:center;min-width:0;min-height:48px;border-radius:14px" aria-label="12월 ${d}일">${d}</button>`;
    }
    return `<div class="card flat tight mt-12" style="padding:10px 6px">
      <div class="row-flex" style="justify-content:space-between;padding:0 4px 8px"><span class="title-3">2026년 12월</span><span class="body-sm sub">오늘 9일</span></div>
      <div class="chips" style="display:grid;grid-template-columns:repeat(7,1fr);gap:2px">${head}${cells}</div>
    </div>`;
  };
  App.define('14', {
    variants: [
      { id: '', label: '기본' },
      { id: 'calendar', label: '날짜 고르기' },
      { id: 'again', label: '이미 담은 길' },
    ],
    note: '담으면 코스 상세(11)에 그대로 남고 "담았어요. 메인에서 두 분 모두 볼 수 있어요". 같은 길을 다시 담으면 한 건으로 두고 날짜만 바꿈. 지난 날짜는 고를 수 없음.',
    render({ v }) {
      const cal = v === 'calendar';
      const opts = [
        ['이번 주말', '12월 13일 토요일', !cal && v !== 'again', 'week'],
        ['다음 주말', '12월 20일 토요일', v === 'again', 'next'],
        ['날짜 고르기', cal ? '12월 13일 토요일 고름' : '달력에서 골라요', cal, 'pick'],
        ['날짜 없이 담기', '날짜는 나중에 정해요', false, 'none'],
      ];
      return ui.sheet('11', `<h2>언제 갈까요?</h2>
        <p class="sheet-text">${cal ? '지난 날은 고를 수 없어요' : v === 'again' ? '이미 담은 길이에요. 날짜만 바꿀게요' : `${C.name}를 다음에 갈 길로 담아요`}</p>
        ${cal ? `${calendar()}<button class="link-btn mt-8" data-quick>${icon('back')}이번 주말 · 다음 주말로 고르기</button>`
    : `<div class="choices">${opts.map(([t, s, on, k]) => ui.choice(t, s, on, { attrs: `data-when="${k}"` })).join('')}</div>`}
        <div class="mt-24 stack">${ui.btn(v === 'again' ? '날짜 바꾸기' : '담기', { attrs: 'data-save', icon: 'bookmark' })}${ui.btn('닫기', { kind: 'ghost', back: true })}</div>`);
    },
    mount(root, { v }) {
      const pick = root.querySelector('[data-when="pick"]');
      if (pick && v !== 'calendar') pick.addEventListener('click', () => swap('14/calendar'));
      const quick = root.querySelector('[data-quick]');
      if (quick) quick.addEventListener('click', () => swap('14'));
      root.querySelector('[data-save]').addEventListener('click', () => {
        const saved = (App.state.saved || []).filter((s) => s.id !== C.id);
        const on = root.querySelector('[data-when].on');
        const day = root.querySelector('[data-chip].on');
        saved.push({ id: C.id, when: day ? '12-' + day.textContent : on ? on.dataset.when : 'none' });
        App.state.saved = saved; App.save();
        returnTo('11', v === 'again' ? '날짜를 바꿨어요. 메인에서 두 분 모두 볼 수 있어요' : '담았어요. 메인에서 두 분 모두 볼 수 있어요');
      });
    },
  });

  /* ───────── 15 길 정보 내려받기 ───────── */
  const HELP = {
    loc: '다음 쉼터까지 남은 시간을 알려 드리는 데 써요. 위치 동의는 함께 걷기 시작 직전에 따로 받아요',
    noti: '"곧 쉼터예요. 잠깐 쉬어 가요" 알림을 받으려면 필요해요',
    bat: '휴대폰이 배터리를 아끼느라 알림을 늦추지 않게 해요',
    data: '산에서 전파가 없어도 길과 쉼터, 해 지는 시각을 볼 수 있어요',
  };
  const prepItem = (key, name, st, fix) => `<div class="check-item" data-prep="${key}" style="align-items:flex-start">
    <span style="margin-top:4px">${st === 'ok' ? dot(true) : st === 'wait' ? waitDot() : dot(false)}</span>
    <div class="ci-main">
      <div class="row-flex" style="justify-content:space-between;gap:8px"><span>${name}</span>${stateText(st)}</div>
      ${fix && st === 'todo' ? `<button class="link-btn" data-fix="${key}">바꾸러 가기 ${icon('chevron')}</button>` : ''}
      <details><summary class="link-btn" style="list-style:none;color:var(--ink-sub)">이게 왜 필요해요? ${icon('chevronDown')}</summary><small>${HELP[key]}</small></details>
    </div>
  </div>`;
  App.define('15', {
    variants: [
      { id: '', label: '받는 중' },
      { id: 'todo', label: '다 받음 · 덜 된 칸 있음' },
      { id: 'done', label: '다 됨' },
      { id: 'stopped', label: '받다가 멈춤' },
      { id: 'failed', label: '받지 못함' },
      { id: 'nospace', label: '공간 모자람' },
      { id: 'old', label: '새로 받기 권유' },
    ],
    note: '휴대폰 준비 네 칸(위치 · 알림 · 배터리 절약 예외 · 길 정보)을 \'됨 / 덜 됨\' 아이콘 + 글자로. 덜 된 칸의 [바꾸러 가기]는 휴대폰 설정을 엶. 반쯤 받은 길 정보로는 걷기를 시작할 수 없음(19에서 안내). 위치 동의는 여기서 받지 않음.',
    render({ v }) {
      const pct = { '': 70, todo: 100, done: 100, stopped: 45, failed: 0, nospace: 0, old: 100 }[v];
      const dl = v === '' ? 'wait' : ['todo', 'done', 'old'].includes(v) ? 'ok' : 'todo';
      const bat = v === 'done' || v === 'old' ? 'ok' : 'todo';
      const progressLabel = { '': '받는 중 · 3.4MB / 4.8MB', todo: '다 받았어요 · 4.8MB', done: '다 받았어요 · 4.8MB', stopped: '멈춤 · 2.2MB / 4.8MB', failed: '받지 못했어요', nospace: '받지 못했어요', old: '12월 2일에 받음 · 4.8MB' }[v];
      let alert = '';
      if (v === 'stopped') alert = ui.banner({ tone: 'warn', icon: 'pause', title: '받다가 멈췄어요', text: '반쯤 받은 길 정보로는 걷기를 시작할 수 없어요. 이어 받아 주세요' });
      if (v === 'failed') alert = ui.banner({ tone: 'warn', icon: 'alert', title: '길 정보를 받지 못했어요', text: '와이파이가 잘 되는 곳에서 다시 받아 주세요' });
      if (v === 'nospace') alert = ui.banner({ tone: 'warn', icon: 'alert', title: '휴대폰 공간이 모자라요', text: '안 쓰는 사진이나 앱을 지운 뒤 다시 받아 주세요' });
      if (v === 'old') alert = ui.banner({ tone: 'info', icon: 'refresh', title: '길 정보를 새로 받아 주세요', text: '출입 통제 정보를 확인한 지 7일이 지났어요' });
      if (v === 'done') alert = ui.banner({ tone: 'success', icon: 'checkCircle', title: '준비가 다 됐어요', text: '전파가 없어도 길과 쉼터를 볼 수 있어요' });
      let cta;
      if (v === 'stopped') cta = ui.btn('이어 받기', { attrs: 'data-restart' }) + ui.btn('처음부터 받기', { kind: 'secondary', attrs: 'data-restart' });
      else if (v === 'failed') cta = ui.btn('다시 받기', { attrs: 'data-restart', icon: 'refresh' });
      else if (v === 'nospace') cta = ui.btn('다시 받기', { attrs: 'data-restart', icon: 'refresh' }) + ui.btn('공간 비우기 안내', { kind: 'secondary', toast: '휴대폰 설정 → 저장 공간에서 안 쓰는 것을 지울 수 있어요' });
      else if (v === 'old') cta = ui.btn('새로 받기', { attrs: 'data-restart', icon: 'download' });
      else cta = ui.btn('다 됐어요', { attrs: 'data-finish' });
      return `<div class="scr">${ui.topbar({ title: '길 정보 받기' })}
        <div class="scr-body">
          ${ui.headline('산에서 전파가 약해도 길과 쉼터를 볼 수 있게 받아 둬요', '와이파이에서 받으면 좋아요(5MB 이하)')}
          <div class="card mt-16">
            <div class="row-flex" style="justify-content:space-between;align-items:flex-end">
              <div class="flex1"><div class="label">${C.name}</div><div class="body-sm sub" data-dl-label>${progressLabel}</div></div>
              <div class="title-1 num" data-dl-pct style="margin:0">${pct}%</div>
            </div>
            <div class="progress mt-12" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><i data-dl-bar style="width:${pct}%;transition:width .25s linear"></i></div>
            <p class="body-sm sub" style="margin:12px 0 0">길 선 · 쉼터 · 화장실 위치 · 쉼터 사이 시간 · 해 지는 시각을 받아요</p>
          </div>
          ${alert ? `<div class="mt-12">${alert}</div>` : ''}
          <div class="section-title">휴대폰 준비</div>
          <div class="list check-list">
            ${prepItem('loc', '위치 사용', 'ok')}
            ${prepItem('noti', '알림 받기', 'ok')}
            ${prepItem('bat', '배터리 절약 예외', bat, true)}
            ${prepItem('data', '길 정보', dl)}
          </div>
        </div>
        ${ui.cta(cta)}
      </div>`;
    },
    mount(root, { v }) {
      root.querySelectorAll('[data-fix]').forEach((b) => b.addEventListener('click', () => {
        const item = b.closest('.check-item');
        item.querySelector('.dot-no').outerHTML = dot(true);
        item.querySelector('.t-warn').outerHTML = stateText('ok');
        b.remove();
        App.toast('휴대폰 설정에서 바꾸고 돌아왔어요');
      }));
      root.querySelectorAll('[data-restart]').forEach((b) => b.addEventListener('click', () => swap('15')));
      const fin = root.querySelector('[data-finish]');
      if (fin) fin.addEventListener('click', () => {
        const left = root.querySelectorAll('.check-item .t-warn').length;
        const loading = root.querySelector('[data-prep="data"] .sub.label');
        returnTo('11', loading ? '길 정보는 마저 받고 있어요. 다 받으면 알려 드릴게요' : left ? '덜 된 칸은 출발 전에 한 번 더 봐 주세요' : '길 정보를 받아 뒀어요');
      });
      if (v !== '') return;
      // 받는 중: 70% → 100%(약 1.5초)
      const bar = root.querySelector('[data-dl-bar]');
      let n = 70;
      const timer = setInterval(() => {
        if (!document.body.contains(bar)) { clearInterval(timer); return; }
        n = Math.min(100, n + 5);
        bar.style.width = n + '%';
        bar.parentElement.setAttribute('aria-valuenow', n);
        root.querySelector('[data-dl-pct]').textContent = n + '%';
        root.querySelector('[data-dl-label]').textContent = n < 100 ? `받는 중 · ${(4.8 * n / 100).toFixed(1)}MB / 4.8MB` : '다 받았어요 · 4.8MB';
        if (n >= 100) {
          clearInterval(timer);
          const item = root.querySelector('[data-prep="data"]');
          item.querySelector('.dot-no').outerHTML = dot(true);
          item.querySelector('.sub.label').outerHTML = stateText('ok');
        }
      }, 250);
    },
  });

  /* ───────── 16 함께 걷기 요청 ───────── */
  const who = (name, me, st) => {
    const s = { ok: [dot(true), '<span class="label t-primary">준비됐어요</span>'], wait: [waitDot(), '<span class="label sub">참여를 기다려요</span>'], notyet: [waitDot(), '<span class="label sub">앱 시작 전</span>'], loc: [waitDot(), '<span class="label sub">위치 허용을 기다려요</span>'] }[st];
    return `<div class="check-item">${s[0]}<div class="ci-main">${name}${me ? ' <span class="sub" style="font-weight:500">(나)</span>' : ''}</div>${s[1]}</div>`;
  };
  App.define('16', {
    device: `${ME} 휴대폰 · 먼저 시작한 분`,
    variants: [
      { id: '', label: '배우자 기다림' },
      { id: 'ready', label: '배우자 준비됨' },
      { id: 'notyet', label: '배우자 앱 시작 전' },
    ],
    note: '배우자가 [참여할게요]를 누르면 이 화면이 저절로 18 위치 동의로 넘어감. 두 분이 거의 같이 시작을 눌러도 나들이는 하나로 합쳐짐. 요청 취소 단추는 두지 않고 [뒤로]로 나감(uiux 12.3 확인 필요).',
    render({ v }) {
      const head = v === 'ready' ? ui.headline(`${SP}도 함께 걷기로 했어요`, '이제 각자 휴대폰에서 위치 사용을 확인해요')
        : v === 'notyet' ? ui.headline(`${SP}가 앱을 시작하면 함께 걸을 수 있어요`, '')
          : ui.headline(`${SP} 휴대폰에 함께 걷자고 알렸어요`, '');
      const spState = v === 'ready' ? 'ok' : v === 'notyet' ? 'notyet' : 'wait';
      const cta = v === 'ready'
        ? ui.btn('다음', { go: '18', icon: 'chevron' })
        : ui.btn('코스 다시 보기', { kind: 'secondary', go: '11' }) + ui.btn(`${SP} 휴대폰 화면 보기(시연)`, { kind: 'ghost', go: '17' });
      return `<div class="scr">${ui.topbar({ title: '함께 걷기' })}
        <div class="scr-body">
          ${head}
          ${v === 'notyet' ? `<div class="mt-12">${ui.banner({ tone: 'neutral', icon: 'info', text: `${SP}가 아직 앱을 시작하지 않으셨어요. 시작하시면 함께 걸을 수 있어요. 길은 지금도 볼 수 있어요` })}</div>` : ''}
          <div class="section-title">준비 상태</div>
          <div class="list check-list">${who(ME, true, 'ok')}${who(SP, false, spState)}</div>
          ${v === '' ? `<p class="body-sm sub mt-12" style="padding:0 4px">${SP}가 [참여할게요]를 누르면 이 화면이 저절로 넘어가요</p>` : ''}
          <div class="section-title">함께 걸을 길</div>
          <div class="list">${courseRow()}</div>
          ${v === 'ready' ? '' : '<p class="body-sm sub mt-12" style="padding:0 4px">기다리는 동안 코스를 보셔도 돼요</p>'}
        </div>
        ${ui.cta(cta)}
      </div>`;
    },
  });

  /* ───────── 17 함께 걷기 참여 요청(배우자 휴대폰) ───────── */
  App.define('17', {
    device: `${SP} 휴대폰 · 요청 받은 분`,
    variants: [
      { id: '', label: '기본' },
      { id: 'push', label: '알림 왔을 때' },
      { id: 'missed', label: '알림 놓친 뒤 앱 열기' },
    ],
    note: '알림 문구는 "솔숲 둘레길 1코스를 함께 걷자는 요청이 왔어요" + 호칭 한 줄(엄마가 보냈어요). 알림을 놓쳐도 앱을 열면 메인보다 먼저 이 화면이 보임.',
    render({ v }) {
      if (v === 'push') {
        return `<div class="scr dark">
          <div class="scr-body" style="padding-top:48px">
            <div class="center" style="color:var(--ink-inverse)"><div class="display" style="font-size:64px">10:12</div><div class="body" style="opacity:.85">12월 9일 수요일</div></div>
            <div class="card mt-32" data-go="17" role="button" tabindex="0" style="cursor:pointer;box-shadow:var(--shadow-float)">
              <div class="row-flex" style="gap:8px"><span class="ibox sm primary">${icon('walk')}</span><span class="label">같이걷길</span><span class="spacer"></span><span class="body-sm sub">지금</span></div>
              <p class="body" style="margin:12px 0 0;font-weight:600">${C.name}를 함께 걷자는 요청이 왔어요</p>
              <p class="body-sm sub" style="margin:4px 0 0">${ME}가 보냈어요 · 눌러서 열기</p>
            </div>
          </div>
        </div>`;
      }
      return `<div class="scr">${ui.topbar({ title: '함께 걷기 요청' })}
        <div class="scr-body">
          ${v === 'missed' ? `<div style="margin-bottom:12px">${ui.banner({ tone: 'info', icon: 'bell', title: '기다리는 요청이 있어요', text: '10:12에 온 요청이에요' })}</div>` : ''}
          ${ui.headline('같은 길을 함께 걸어요', `${ME}가 보냈어요`)}
          <article class="hero-card mt-16" style="cursor:default">
            <div class="hero-img" ${App.bg(C.img)}><span class="badge white">${icon('bench')}쉼터 4곳</span></div>
            <div class="hero-body">
              <h2 class="card-title">${C.name}</h2>
              <p class="body-sm sub" style="margin:4px 0 0">${C.place}</p>
              <div class="card-meta"><span>${icon('route')}${C.km}km</span><span>${icon('clock')}예상 ${C.time}</span></div>
              <p class="card-text">${C.reason}</p>
            </div>
          </article>
          ${W_SUN()}
        </div>
        ${ui.cta(ui.btn('참여할게요', { go: '18' }) + ui.btn('코스 자세히 보기', { kind: 'secondary', go: '11' }))}
      </div>`;
    },
  });
  function W_SUN() {
    return `<div class="card tight mt-12 row-flex"><span class="ibox sm warn">${icon('sunset')}</span><div class="flex1"><div class="label">오늘 해 지는 시각 ${data.sunset}</div><div class="body-sm sub">걷는 시간을 넉넉히 잡았어요</div></div></div>`;
  }

  /* ───────── 18 위치 동의 ───────── */
  const permRow = (name, ok) => `<div class="check-item">${dot(ok)}<div class="ci-main">${name}${ok ? '' : `<button class="link-btn" style="display:flex" data-toast="휴대폰 설정을 열어요">바꾸러 가기 ${icon('chevron')}</button>`}</div>${stateText(ok ? 'ok' : 'todo')}</div>`;
  App.define('18', {
    device: '두 분 휴대폰 · 각자 따로',
    variants: [
      { id: '', label: '기본(동의 전)' },
      { id: 'checked', label: '동의 칸 누름' },
      { id: 'declined', label: '동의하지 않음' },
    ],
    note: '위치 동의는 이때 처음 받음. \'배우자에게 내 위치 보임\'은 꺼진 채로 시작(19에서 직접 켬). 보유 기간 문구(90일 · 추억 지도 1년)는 약관 · 34 내 정보와 글자까지 같게. 거절해도 코스 보기는 계속, 이 분은 19에서 \'준비 덜 됨\'.',
    render({ v }) {
      if (v === 'declined') {
        return `<div class="scr">${ui.topbar({ title: '위치 동의' })}
          <div class="scr-body">
            ${ui.result({ icon: 'bell', tone: 'warn', title: '알림이 늦을 수 있어요', text: '위치를 쓰지 않으면 쉼터 알림이 늦거나 오지 않을 수 있어요. 코스 보기는 그대로 할 수 있어요' })}
            <div class="card mt-24">${ui.bullets([`${SP} 화면에는 '준비 덜 됨'으로 보여요`, '마음이 바뀌면 언제든 다시 동의할 수 있어요'], 'info', 'x')}</div>
          </div>
          ${ui.cta(ui.btn('다시 생각해 볼게요', { go: '18' }) + ui.btn('코스 보기', { kind: 'secondary', go: '11' }))}
        </div>`;
      }
      const on = v === 'checked';
      return `<div class="scr">${ui.topbar({ title: '위치 동의' })}
        <div class="scr-body">
          ${ui.headline('걷는 동안 위치를 쓸게요', '')}
          <div class="card mt-16">
            <div class="title-3">왜 쓰나요?</div>
            <div class="mt-8">${ui.bullets(['다음 쉼터까지 시간을 알려 드리려고', '두 분이 멀리 떨어지면 알림 시각을 맞추려고 서로의 위치를 씁니다'])}</div>
            <div class="title-3 mt-24">얼마나 두나요?</div>
            <div class="mt-8">${ui.bullets(['나들이가 끝난 뒤 90일(추억 지도로 남기기를 고르면 1년)'], 'clock')}</div>
            <div class="title-3 mt-24">배우자에게 보이나요?</div>
            <div class="mt-8">${ui.bullets(['시작할 때 직접 켜야만 보여요(처음엔 꺼짐)', '보이게 하면 배우자에게 \'제공\'하는 것이에요'], 'eye')}</div>
          </div>
          <div class="choices mt-16">${ui.choice('위치 이용에 동의해요', '걷기에 꼭 필요해요', on, { multi: true, attrs: 'data-agree' })}</div>
          <div class="section-title">휴대폰에서 이렇게 허용해 주세요</div>
          <div class="list check-list">${permRow('위치: 항상 허용', true)}${permRow('알림: 허용', true)}${permRow('배터리 절약 예외', false)}</div>
          <p class="body-sm sub mt-16" style="padding:0 4px">동의를 거두려면 내 정보 → 전화로 요청하기에서 할 수 있어요.</p>
          <div class="row-flex mt-8" style="flex-wrap:wrap;gap:0 16px">
            <button class="link-btn" data-toast="위치 이용 약관을 열어요">위치 이용 약관 ${icon('chevron')}</button>
            <button class="link-btn" data-toast="개인정보 처리방침을 열어요">개인정보 처리방침 ${icon('chevron')}</button>
          </div>
        </div>
        ${ui.cta(ui.btn('동의하고 다음', { go: '19', disabled: !on, attrs: 'data-next' }) + ui.btn('동의하지 않을게요', { kind: 'ghost', go: '18/declined' }), on ? '' : '위 동의 칸을 눌러야 다음으로 갈 수 있어요')}
      </div>`;
    },
    mount(root) {
      const agree = root.querySelector('[data-agree]');
      if (!agree) return;
      agree.addEventListener('click', () => setTimeout(() => {
        const on = agree.classList.contains('on');
        const next = root.querySelector('[data-next]');
        next.disabled = !on;
        const note = root.querySelector('.cta-note');
        if (note) note.style.visibility = on ? 'hidden' : 'visible';
      }, 0));
    },
  });

  /* ───────── 19 시작 확인 ───────── */
  App.define('19', {
    device: '두 분 휴대폰 · 각자 따로',
    variants: [
      { id: '', label: '두 분 준비됨' },
      { id: 'warn', label: '특보 날' },
      { id: 'nosun', label: '해가 모자람' },
      { id: 'noweather', label: '날씨 확인 못 함' },
      { id: 'nodown', label: '길 정보 안 받음(와이파이)' },
      { id: 'nodownnet', label: '길 정보 안 받음(전파)' },
      { id: 'partial', label: '반쯤 받은 길 정보' },
      { id: 'closed', label: '통제 중' },
      { id: 'stale', label: '통제 정보 오래됨' },
      { id: 'waiting', label: '한 분 준비 덜 됨' },
    ],
    note: '특보는 막지 않고 한 번 더 물음([그래도 시작]). 통제 중 · 통제 정보가 오래됨 · 반쯤 받은 길 정보는 시작을 막음. 해 지는 시각 줄은 늘 보임. \'배우자에게 내 위치 보임\'은 꺼진 채로 시작. 시작하면 두 분 휴대폰 모두 20으로.',
    render({ v }) {
      const waiting = v === 'waiting';
      const head = waiting ? ui.headline(`${SP} 준비를 기다려요`, '두 분 모두 준비되면 함께 시작해요') : ui.headline('두 분 모두 준비됐어요', '');
      const sunLeft = v === 'nosun' ? '1시간 50분' : '3시간 10분';
      const sun = `<div class="card tight row-flex" style="align-items:flex-start"><span class="ibox sm warn">${icon('sunset')}</span><div class="flex1">
          <div class="label">오늘 해 지는 시각 ${data.sunset}</div>
          <div class="body-sm sub">해 지기까지 ${sunLeft} · 예상 걷는 시간 ${C.time}</div>
          ${v === 'nosun' ? `<div class="body-sm t-warn" style="font-weight:600;margin-top:4px">해 지기 전에 내려오기 어려울 수 있어요</div>` : ''}
        </div></div>`;
      let band = '';
      if (v === 'warn') band = `<div class="card rest" style="padding:18px 20px"><div class="row-flex" style="align-items:flex-start"><span class="ibox rest">${icon('sun')}</span><div><div class="title-3">오늘은 쉬어 가요</div><p class="card-text" style="color:var(--rest-ink)">${data.region}에 폭염주의보가 있어요. 다른 날 가는 건 어떨까요?</p></div></div></div>`;
      if (v === 'noweather') band = ui.banner({ tone: 'warn', icon: 'alert', text: '오늘 날씨를 확인하지 못했어요. 출발 전에 기상청에서 확인해 주세요' });
      if (v === 'nodown') band = ui.banner({ tone: 'info', icon: 'wifi', title: '길 정보를 아직 받지 않았어요', text: '지금 와이파이에 연결돼 있어요. 받아 두면 전파가 없어도 길을 볼 수 있어요', action: `<button class="link-btn" style="color:inherit" data-go="15">길 정보 받기 ${icon('chevron')}</button>` });
      if (v === 'nodownnet') band = ui.banner({ tone: 'info', icon: 'signalLow', title: '길 정보를 받지 않았어요', text: '전파가 없으면 안내가 늦을 수 있어요' });
      if (v === 'partial') band = ui.banner({ tone: 'warn', icon: 'download', title: '길 정보를 마저 받아 주세요', text: '반쯤 받은 길 정보로는 시작할 수 없어요' });
      if (v === 'closed') band = `<div class="banner danger" role="alert">${icon('alert')}<div class="b-main"><div class="b-title">지금은 들어갈 수 없는 구간이 있어요</div><div class="b-text">우이령 고개 구간 산불 조심 기간 통제 · 12월 9일 9:00 확인</div><div class="b-action"><button class="link-btn" style="color:inherit" data-toast="공식 사이트를 열어요">공식 사이트 열기 ${icon('chevron')}</button></div></div></div>`;
      if (v === 'stale') band = ui.banner({ tone: 'warn', icon: 'alert', title: '출입 통제 정보를 확인한 지 오래됐어요', text: '마지막 확인 12월 2일 · 길 정보를 새로 받은 뒤 시작할 수 있어요' });
      let cta;
      if (v === 'warn') cta = ui.btn('다른 날 갈래요', { go: '14', icon: 'calendar' }) + ui.btn('그래도 시작', { kind: 'secondary', go: '20' });
      else if (v === 'partial') cta = ui.btn('이어 받기', { go: '15', icon: 'download' });
      else if (v === 'closed') cta = ui.btn('다른 길 보기', { go: '07' });
      else if (v === 'stale') cta = ui.btn('길 정보 새로 받기', { go: '15', icon: 'refresh' });
      else if (waiting) cta = ui.cta(ui.btn('배우자 준비 기다림', { disabled: true, icon: 'clock' }), `${SP}가 위치 허용을 마치면 시작할 수 있어요`);
      else cta = ui.btn('함께 걷기 시작', { go: '20', icon: 'walk' });
      const blocked = ['partial', 'closed', 'stale'].includes(v);
      return `<div class="scr">${ui.topbar({ title: '시작 확인' })}
        <div class="scr-body">
          ${head}
          <div class="list check-list mt-16">${who(ME, true, 'ok')}${who(SP, false, waiting ? 'loc' : 'ok')}</div>
          ${band ? `<div class="mt-12">${band}</div>` : ''}
          <div class="mt-12">${sun}</div>
          <div class="list mt-12">${ui.switchRow('배우자에게 내 위치 보임', `켜면 걷는 동안 ${SP} 화면에 내 위치가 보여요. 처음엔 꺼져 있어요`, false)}</div>
          <div class="list mt-12">${courseRow()}</div>
          <div class="mt-16" style="padding:0 4px">${ui.legal()}</div>
        </div>
        ${waiting ? cta : ui.cta(cta, blocked || v === 'warn' ? '' : '시작하면 두 분 휴대폰 모두 걷는 화면으로 바뀌어요')}
      </div>`;
    },
  });
})();
