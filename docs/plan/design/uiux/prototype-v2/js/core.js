/* 쉬엄쉬엄 v2 — 앱 틀: 화면 목록 · 이동 · 상태 · 공통 부품 */
(function () {
  const App = (window.App = { defs: {}, state: {}, ui: {}, hist: [] });

  /* ───────── 화면 목록(48개) ───────── */
  App.groups = [
    { id: 'p1', name: '처음 한 번', who: 'parent' },
    { id: 'p2', name: '메인 · 코스 고르기', who: 'parent' },
    { id: 'p3', name: '함께 걷기', who: 'parent' },
    { id: 'p4', name: '남기기 · 추억', who: 'parent' },
    { id: 'p5', name: '내 정보', who: 'parent' },
    { id: 'c1', name: '자녀 · 대리가입', who: 'child' },
    { id: 'c2', name: '자녀 · 연결 · 응원', who: 'child' },
  ];
  App.catalog = [
    ['01', '앱 소개', 'p1', 'UFR-MEMB-060'],
    ['02', '휴대폰 연결', 'p1', 'UFR-MEMB-070 · 090'],
    ['03', '개인정보 동의', 'p1', 'UFR-MEMB-080 · NFR-COMM-100'],
    ['04', '내 정보 확인', 'p1', 'UFR-MEMB-080'],
    ['05', '간편 핀 만들기', 'p1', 'UFR-MEMB-070'],
    ['06', '간편 핀 입력', 'p1', 'UFR-MEMB-070'],
    ['07', '메인', 'p2', 'UFR-CRSE-010 · 020 · 030a · 030b · 040 · 050, UFR-WALK-180 · 260 · 300, UFR-MEMB-110'],
    ['08', '지역 고르기', 'p2', 'UFR-CRSE-010'],
    ['09', '자녀 연결 요청', 'p2', 'UFR-MEMB-110'],
    ['10', '자녀에게 보이는 것', 'p2', 'UFR-MEMB-120'],
    ['11', '코스 상세', 'p2', 'UFR-CRSE-060 · 070 · 080 · 090 · 100 · 110 · 030b, UFR-WALK-010'],
    ['12', '쉼터 목록', 'p2', 'UFR-CRSE-070'],
    ['13', '쉼터 상세', 'p2', 'UFR-CRSE-070 · 120'],
    ['14', '다음에 갈 길 담기', 'p2', 'UFR-CRSE-090'],
    ['15', '길 정보 내려받기', 'p2', 'UFR-CRSE-100'],
    ['16', '함께 걷기 요청', 'p3', 'UFR-WALK-010, UFR-CRSE-010'],
    ['17', '함께 걷기 참여 요청', 'p3', 'UFR-WALK-010'],
    ['18', '위치 동의', 'p3', 'UFR-WALK-010 · 050b · 310b, NFR-COMM-100'],
    ['19', '시작 확인', 'p3', 'UFR-WALK-010'],
    ['20', '함께 걷기', 'p3', 'UFR-WALK-020 · 030a · 040 · 050a · 050b · 060 · 070 · 100 · 120a'],
    ['21', '쉬는 중', 'p3', 'UFR-WALK-080 · 090'],
    ['22', "'우리 쉼' 보냄", 'p3', 'UFR-WALK-160 · 170'],
    ['23', '가까운 쉼터 · 화장실 길', 'p3', 'UFR-WALK-140 · 150'],
    ['24', '걷는 길 보기', 'p3', 'UFR-WALK-140 · 100 · 120b'],
    ['25', '119', 'p3', 'UFR-WALK-110'],
    ['26', '마치기 확인', 'p3', 'UFR-WALK-120a · 120b'],
    ['27', '나들이 결과', 'p4', 'UFR-WALK-120a · 120b · 130 · 180 · 220 · 240'],
    ['28', '한 줄 후기 쓰기', 'p4', 'UFR-WALK-190 · 200 · 220'],
    ['29', '사진 남기기', 'p4', 'UFR-WALK-210 · 220'],
    ['30', '세 가지 질문', 'p4', 'UFR-WALK-230'],
    ['31', '남기기 완료', 'p4', 'UFR-WALK-250 · 220'],
    ['32', '추억 상세', 'p4', 'UFR-WALK-270 · 280 · 290 · 190 · 210, UFR-CRSE-130'],
    ['33', '포인트 이력', 'p4', 'UFR-WALK-260 · 220'],
    ['34', '내 정보', 'p5', 'UFR-MEMB-130, UFR-WALK-310b'],
    ['35', '전화로 요청하기', 'p5', 'UFR-MEMB-130'],
    ['36', '탈퇴하기', 'p5', 'UFR-MEMB-130'],
    ['37', '배우자 휴대폰 연결 끊기', 'p5', 'UFR-MEMB-090'],
    ['40', '부모님 번호 등록', 'c1', 'UFR-MEMB-010'],
    ['41', '번호 다시 확인', 'c1', 'UFR-MEMB-010'],
    ['42', '문자 확인번호 넣기', 'c1', 'UFR-MEMB-010'],
    ['43', '두 분 정보 준비', 'c1', 'UFR-MEMB-020'],
    ['44', '시작 문자 결과', 'c1', 'UFR-MEMB-030 · 100'],
    ['45', '부모님 연결 요청', 'c2', 'UFR-MEMB-100 · 110'],
    ['46', '응원 보내기', 'c2', 'UFR-WALK-330, UFR-MEMB-120'],
    ['47', '응원 저장 완료', 'c2', 'UFR-WALK-330'],
    ['48', '링크 만료', 'c2', 'UFR-MEMB-100, UFR-WALK-330'],
    ['49', '내 번호 확인', 'c2', 'UFR-MEMB-100, UFR-WALK-330'],
    ['50', '부모님 휴대폰 연결 끊기', 'c2', 'UFR-MEMB-090'],
  ].map(([id, name, group, stories]) => ({ id, name, group, stories }));
  App.meta = (id) => App.catalog.find((c) => c.id === id);

  /* ───────── 그림 ───────── */
  App.IMG = {
    pine: 'images/course-pine.jpg',
    valley: 'images/course-valley.jpg',
    lake: 'images/course-lake.jpg',
    ridge: 'images/course-ridge.jpg',
    couple: 'images/couple-walk.jpg',
    bench: 'images/rest-bench.jpg',
    restroom: 'images/restroom.jpg',
    hands: 'images/memory-hands.jpg',
  };
  App.img = (k) => App.IMG[k] || k;
  App.bg = (k) => `style="background-image:url('${App.img(k)}')"`;

  /* ───────── 예시 데이터(모든 화면이 같은 값을 씀) ───────── */
  App.data = {
    me: { nick: '엄마', spouse: '아빠', couple: '솔바람 부부' },
    region: '서울 북부',
    course: {
      id: 'pine', name: '솔숲 둘레길 1코스', place: '북한산 우이령 입구', km: 4.2, time: '2시간 30분', walkTime: '1시간 50분',
      climb: '오르막 조금', stairs: '계단 짧게 1곳', reason: '쉼터 4곳이 20분 안팎마다 있어 두 분 걸음에 맞춘 길이에요',
      checked: '12월 2일', likes: 12, img: 'pine',
    },
    stops: [
      { type: 'toilet', name: '들머리 화장실', min: 0, sub: '출발점 · 12월 2일 확인' },
      { type: 'bench', name: '솔숲 벤치 쉼터', min: 18, sub: '벤치 6개 · 12월 2일 확인' },
      { type: 'shade', name: '전망 그늘막', min: 22, sub: '그늘막 · 11월 28일 확인' },
      { type: 'cafe', name: '우이령 찻집', min: 20, sub: '찻집 · 화장실 있음 · 11월 30일 확인' },
      { type: 'toilet', name: '도착점 공원 화장실', min: 25, sub: '도착점 · 12월 2일 확인' },
    ],
    otherCourses: [
      { id: 'valley', name: '물소리 계곡 데크길', km: 3.1, time: '1시간 50분', rests: 5, img: 'valley' },
      { id: 'lake', name: '호숫가 산책길', km: 2.6, time: '1시간 20분', rests: 6, img: 'lake' },
      { id: 'ridge', name: '단풍 능선길', km: 5.0, time: '3시간 10분', rests: 3, img: 'ridge' },
    ],
    sunset: '17:16',
    points: 1240,
  };
  App.stopIcon = { toilet: 'toilet', bench: 'bench', shade: 'shade', cafe: 'cafe' };
  App.stopTone = { toilet: 'toilet', bench: 'rest', shade: 'primary', cafe: 'rest' };
  App.stopLabel = { toilet: '화장실', bench: '벤치', shade: '그늘', cafe: '찻집' };

  /* ───────── 상태(새로고침해도 남음) ───────── */
  const KEY = 'gatgeol-v2';
  App.state = Object.assign({ region: '서울 북부', saved: [], pinSet: false }, JSON.parse(localStorage.getItem(KEY) || '{}'));
  App.save = () => localStorage.setItem(KEY, JSON.stringify(App.state));
  App.reset = () => { localStorage.removeItem(KEY); location.hash = '#/01'; location.reload(); };

  /* ───────── 화면 등록 · 이동 ───────── */
  App.define = (id, def) => { App.defs[id] = def; };
  App.parse = () => {
    const h = (location.hash || '#/01').replace(/^#\/?/, '');
    const [id, v] = h.split('/');
    return { id: id || '01', v: v || '' };
  };
  App.go = (target) => {
    const cur = App.parse();
    App.hist.push(cur.id + (cur.v ? '/' + cur.v : ''));
    location.hash = '#/' + target;
  };
  App.back = () => {
    const prev = App.hist.pop();
    if (prev) { App._skipPush = true; location.hash = '#/' + prev; }
    else location.hash = '#/07';
  };

  /* ───────── 공통 부품(HTML 글을 돌려줌) ───────── */
  const ui = App.ui;
  ui.icon = (n, c) => window.icon(n, c);
  ui.topbar = (o = {}) => {
    const back = o.back === false ? '' : `<button class="tb-btn" data-back aria-label="뒤로">${icon('back')}<span>뒤로</span></button>`;
    const home = o.home === false ? '' : `<button class="tb-btn" data-go="07" aria-label="메인으로">${icon('home')}<span>메인</span></button>`;
    return `<header class="topbar${o.white ? ' white' : ''}">
      <div class="tb-side">${o.left != null ? o.left : back}</div>
      <div class="tb-title">${o.title || ''}</div>
      <div class="tb-side right">${o.right != null ? o.right : home}</div>
    </header>`;
  };
  ui.headline = (title, text) => `<div class="headline"><h1>${title}</h1>${text ? `<p>${text}</p>` : ''}</div>`;
  ui.btn = (label, o = {}) => {
    const kind = o.kind || 'primary';
    const attrs = [o.go ? `data-go="${o.go}"` : '', o.back ? 'data-back' : '', o.toast ? `data-toast="${o.toast}"` : '', o.attrs || ''].join(' ');
    return `<button class="btn btn-${kind}${o.block === false ? '' : ' btn-block'}${o.cls ? ' ' + o.cls : ''}" ${attrs}${o.disabled ? ' disabled' : ''}>${o.icon ? icon(o.icon) : ''}<span>${label}</span></button>`;
  };
  ui.cta = (inner, note) => `<div class="cta">${note ? `<p class="cta-note">${note}</p>` : ''}${inner}</div>`;
  ui.badge = (t, tone, ic) => `<span class="badge ${tone || ''}">${ic ? icon(ic) : ''}${t}</span>`;
  ui.banner = (o) => `<div class="banner ${o.tone || 'info'}" role="${o.role || 'status'}">${icon(o.icon || 'info')}<div class="b-main">${o.title ? `<div class="b-title">${o.title}</div>` : ''}${o.text ? `<div class="b-text">${o.text}</div>` : ''}${o.action ? `<div class="b-action">${o.action}</div>` : ''}</div></div>`;
  ui.row = (o) => {
    const tag = o.go || o.toast || o.attrs ? 'button' : 'div';
    const lead = o.thumb ? `<span class="row-thumb" ${App.bg(o.thumb)}></span>` : o.icon ? `<span class="ibox ${o.tone || ''}">${icon(o.icon)}</span>` : '';
    return `<${tag} class="row" ${o.go ? `data-go="${o.go}"` : ''} ${o.toast ? `data-toast="${o.toast}"` : ''} ${o.attrs || ''}>${lead}<span class="row-main"><span class="row-title" style="display:block">${o.title}</span>${o.sub ? `<span class="row-sub" style="display:block">${o.sub}</span>` : ''}</span>${o.right ? `<span class="row-right">${o.right}</span>` : ''}${o.go && o.chev !== false ? icon('chevron', 'chev') : ''}</${tag}>`;
  };
  ui.legal = (t) => `<p class="legal-line">${icon('info')}<span>${t || '이 서비스는 의료 서비스가 아니에요. 위급하면 119에 전화하세요.'}</span></p>`;
  ui.switchRow = (title, sub, on, attrs) => `<button class="switch-row" role="switch" aria-checked="${on ? 'true' : 'false'}" data-switch ${attrs || ''}><span class="s-main"><span class="s-title" style="display:block">${title}</span>${sub ? `<span class="s-sub" style="display:block">${sub}</span>` : ''}</span><span class="switch${on ? ' on' : ''}"></span></button>`;
  ui.choice = (title, sub, on, o = {}) => `<button class="choice${on ? ' on' : ''}" data-choice ${o.attrs || ''} aria-pressed="${on ? 'true' : 'false'}"><span class="${o.multi ? 'check' : 'radio'}">${o.multi ? icon('check') : ''}</span><span class="c-main">${title}${sub ? `<span class="c-sub">${sub}</span>` : ''}</span></button>`;
  ui.steps = (cur, total) => `<div class="steps"><span>${cur} / ${total}</span><span class="bar"><i style="width:${(cur / total) * 100}%"></i></span></div>`;
  ui.otp = (val = '', o = {}) => `<div class="otp${o.error ? ' error' : ''}" aria-label="6자리 번호">${Array.from({ length: 6 }, (_, i) => `<span class="${i === val.length ? 'on' : ''}">${val[i] || ''}</span>`).join('')}</div>`;
  ui.pinDots = (n, o = {}) => `<div class="pin-dots${o.error ? ' error' : ''}" aria-label="${n}자리 넣음">${Array.from({ length: 6 }, (_, i) => `<i class="${i < n ? 'on' : ''}"></i>`).join('')}</div>`;
  ui.keypad = () => `<div class="keypad" data-keypad>${['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((k) => `<button data-key="${k}">${k}</button>`).join('')}<button class="fn" data-key="clear">전체 지움</button><button data-key="0">0</button><button class="fn" data-key="del" aria-label="하나 지움">${icon('back')}</button></div>`;
  ui.stat = (label, value, unit) => `<div class="stat"><span class="stat-label">${label}</span><span class="stat-value">${value}${unit ? `<small>${unit}</small>` : ''}</span></div>`;
  ui.kv = (pairs) => `<div class="kv">${pairs.map(([k, v]) => `<div><span class="k">${k}</span><span class="v">${v}</span></div>`).join('')}</div>`;
  ui.bullets = (items, ic, cls) => `<ul class="bullets ${cls || ''}">${items.map((t) => `<li>${icon(ic || 'check')}<span>${t}</span></li>`).join('')}</ul>`;
  ui.result = (o) => `<div class="result"><div class="r-icon ${o.tone || ''}">${icon(o.icon || 'checkCircle')}</div><h1>${o.title}</h1>${o.text ? `<p>${o.text}</p>` : ''}</div>`;
  /* 아래 창 · 확인 창: 밑 화면을 흐리게 깔고 위에 띄움 */
  ui.sheet = (underId, inner, o = {}) => `${ui.under(underId, o.underV)}<div class="overlay" data-overlay><div class="sheet" role="dialog" aria-modal="true"><div class="grabber"></div>${inner}</div></div>`;
  ui.dialog = (underId, inner, o = {}) => `${ui.under(underId, o.underV)}<div class="overlay center" data-overlay><div class="dialog" role="alertdialog" aria-modal="true">${inner}</div></div>`;
  ui.under = (id, v) => {
    const d = App.defs[id];
    if (!d) return '';
    return `<div class="under" aria-hidden="true" inert>${d.render({ v: v || '', state: App.state, id, under: true })}</div>`;
  };

  /* ───────── 지도(그림 지도) ─────────
     o.route: [[x,y]...] viewBox 400×300 · o.markers: [{at|xy,type,label,labelPos:'above'|'below'}] · o.done: 0~1 · o.extra: [{pts, kind}] */
  App.routes = {
    pine: [[46, 252], [92, 226], [128, 214], [160, 186], [196, 172], [232, 140], [262, 128], [292, 98], [326, 76], [360, 52]],
    valley: [[40, 230], [90, 214], [140, 200], [190, 170], [240, 160], [290, 130], [350, 110]],
  };
  const lerpOn = (pts, t) => {
    const segs = []; let total = 0;
    for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); segs.push(d); total += d; }
    let target = Math.max(0, Math.min(1, t)) * total;
    for (let i = 0; i < segs.length; i++) {
      if (target <= segs[i]) { const r = segs[i] ? target / segs[i] : 0; return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * r, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * r]; }
      target -= segs[i];
    }
    return pts[pts.length - 1];
  };
  const splitAt = (pts, t) => {
    const p = lerpOn(pts, t); const a = [pts[0]]; const b = [p];
    let acc = 0, total = 0; const segs = [];
    for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); segs.push(d); total += d; }
    const target = t * total;
    for (let i = 1; i < pts.length; i++) { acc += segs[i - 1]; if (acc < target) a.push(pts[i]); else b.push(pts[i]); }
    a.push(p);
    return [a, b];
  };
  const poly = (pts) => pts.map((p) => p.map((n) => n.toFixed(1)).join(',')).join(' ');
  const MCOL = { toilet: 'var(--toilet)', bench: 'var(--rest)', shade: 'var(--primary)', cafe: 'var(--rest)', start: 'var(--ink)', end: 'var(--ink)', me: 'var(--map-me)', partner: 'var(--rest)', exit: 'var(--map-exit)' };
  ui.map = (o = {}) => {
    const pts = o.route || App.routes.pine;
    const id = 'm' + Math.random().toString(36).slice(2, 7);
    let routeSvg;
    if (o.done != null && o.done > 0) {
      const [a, b] = splitAt(pts, o.done);
      routeSvg = `<polyline points="${poly(a)}" fill="none" stroke="#fff" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
        <polyline points="${poly(a)}" fill="none" stroke="var(--map-done)" stroke-width="7" stroke-dasharray="2 11" stroke-linecap="round"/>
        <polyline points="${poly(b)}" fill="none" stroke="#fff" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
        <polyline points="${poly(b)}" fill="none" stroke="var(--map-route)" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>`;
    } else {
      routeSvg = `<polyline points="${poly(pts)}" fill="none" stroke="#fff" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
        <polyline points="${poly(pts)}" fill="none" stroke="var(--map-route)" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>`;
    }
    const extra = (o.extra || []).map((e) => {
      const col = e.kind === 'exit' ? 'var(--map-exit)' : e.kind === 'back' ? 'var(--ink-sub)' : 'var(--toilet)';
      return `<polyline points="${poly(e.pts)}" fill="none" stroke="#fff" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/><polyline points="${poly(e.pts)}" fill="none" stroke="${col}" stroke-width="6" stroke-dasharray="12 8" stroke-linecap="round" stroke-linejoin="round"/>`;
    }).join('');
    const marks = (o.markers || []).map((m) => {
      const [x, y] = m.xy || lerpOn(pts, m.at || 0);
      const col = MCOL[m.type] || 'var(--ink)';
      const label = m.label ? `<g transform="translate(${x},${y + (m.labelPos === 'above' ? -56 : m.labelPos === 'below' ? 34 : m.type === 'me' ? -52 : 34)})"><rect x="${-(m.label.length * 10 + 12)}" y="-4" width="${m.label.length * 20 + 24}" height="28" rx="14" fill="#fff" opacity=".95"/><text x="0" y="17" text-anchor="middle" font-size="21" font-weight="700" fill="${col}" font-family="var(--font-sans)">${m.label}</text></g>` : '';
      if (m.type === 'me') return `<g><circle cx="${x}" cy="${y}" r="22" fill="var(--map-me)" opacity=".18"/><circle cx="${x}" cy="${y}" r="11" fill="var(--map-me)" stroke="#fff" stroke-width="4"/></g>${label}`;
      if (m.type === 'partner') return `<g><path d="M${x} ${y - 13} L${x + 12} ${y + 9} L${x - 12} ${y + 9}Z" fill="var(--rest)" stroke="#fff" stroke-width="3" stroke-linejoin="round"/></g>${label}`;
      if (m.type === 'start' || m.type === 'end') return `<g><circle cx="${x}" cy="${y}" r="13" fill="#fff" stroke="${col}" stroke-width="4"/>${m.type === 'end' ? `<circle cx="${x}" cy="${y}" r="5" fill="${col}"/>` : ''}</g>${label}`;
      const ic = (window.ICONS[App.stopIcon[m.type]] || window.ICONS.info);
      const dim = m.dim ? ' opacity=".55"' : '';
      return `<g${dim}><circle cx="${x}" cy="${y}" r="21" fill="#fff" stroke="${col}" stroke-width="3.5"/><g transform="translate(${x - 12},${y - 12})" stroke="${col}" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${ic}</g></g>${label}`;
    }).join('');
    return `<svg viewBox="${o.viewBox || '0 0 400 300'}" preserveAspectRatio="xMidYMid slice" role="img" aria-label="${o.label || '코스 그림 지도'}">
      <rect x="-200" y="-200" width="800" height="700" fill="var(--map-ground)"/>
      <path d="M-20 60 C 60 20, 140 40, 170 90 S 120 180, 30 170 Z" fill="var(--map-park)"/>
      <path d="M230 200 C 300 160, 420 190, 430 260 L 430 320 L 210 320 Z" fill="var(--map-park)"/>
      <path d="M260 -10 C 300 40, 330 50, 420 40 L 420 -10 Z" fill="var(--map-park)" opacity=".8"/>
      <path d="M-10 300 C 60 270, 90 290, 150 320" fill="none" stroke="var(--map-water)" stroke-width="14" stroke-linecap="round"/>
      <path d="M0 120 L 400 210" stroke="var(--map-road)" stroke-width="10"/>
      <path d="M190 -10 L 230 320" stroke="var(--map-road)" stroke-width="7"/>
      ${routeSvg}${extra}${marks}
    </svg>`;
  };
  /* 기본 코스 지도 마커 */
  App.courseMarkers = (o = {}) => [
    { at: 0, type: 'toilet', label: o.labels === false ? '' : '화장실' },
    { at: 0.27, type: 'bench', label: o.labels === false ? '' : '벤치' },
    { at: 0.52, type: 'shade', label: o.labels === false ? '' : '그늘' },
    { at: 0.76, type: 'cafe', label: o.labels === false ? '' : '찻집' },
    { at: 1, type: 'end', label: o.labels === false ? '' : '도착' },
  ];

  /* ───────── 잠깐 알림 ───────── */
  App.toast = (msg, o = {}) => {
    const host = document.querySelector('.screen-host');
    if (!host) return;
    host.querySelectorAll('.toast').forEach((t) => t.remove());
    const el = document.createElement('div');
    el.className = 'toast'; el.setAttribute('role', 'status');
    el.innerHTML = `${icon(o.icon || 'checkCircle')}<span>${msg}</span>${o.action ? `<button class="t-act" data-go="${o.go || ''}">${o.action}</button>` : ''}`;
    host.appendChild(el);
    setTimeout(() => el.remove(), o.ms || 2600);
  };

  /* ───────── 그리기 ───────── */
  App.render = () => {
    const { id, v } = App.parse();
    const host = document.querySelector('.screen-host');
    const def = App.defs[id];
    const meta = App.meta(id);
    if (!def) {
      host.innerHTML = `<div class="scr">${ui.topbar({ title: meta ? meta.name : '' })}<div class="scr-body">${ui.result({ icon: 'clock', tone: 'warn', title: '아직 만드는 중이에요', text: `${id} ${meta ? meta.name : ''} 화면` })}</div></div>`;
    } else {
      const ctx = { id, v, state: App.state };
      host.innerHTML = def.render(ctx);
      host.querySelectorAll('.scr-body').forEach((b) => (b.scrollTop = 0));
      if (def.mount) def.mount(host, ctx);
    }
    document.dispatchEvent(new CustomEvent('app:render', { detail: { id, v, def, meta } }));
  };

  /* ───────── 눌렀을 때(전역 위임) ───────── */
  document.addEventListener('click', (e) => {
    const host = e.target.closest('.screen-host');
    if (!host) return;
    const t = e.target.closest('[data-go],[data-back],[data-toast],[data-switch],[data-choice],[data-chip],[data-seg],[data-overlay]');
    if (!t) return;
    if (t.hasAttribute('data-overlay')) { if (e.target === t) App.back(); return; }
    if (t.hasAttribute('data-switch')) {
      const sw = t.querySelector('.switch'); const on = !sw.classList.contains('on');
      sw.classList.toggle('on', on); t.setAttribute('aria-checked', on ? 'true' : 'false');
    }
    if (t.hasAttribute('data-choice')) {
      const multi = !!t.querySelector('.check');
      const group = t.closest('.choices');
      if (!multi && group) group.querySelectorAll('[data-choice]').forEach((c) => { c.classList.remove('on'); c.setAttribute('aria-pressed', 'false'); });
      const on = multi ? !t.classList.contains('on') : true;
      t.classList.toggle('on', on); t.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    if (t.hasAttribute('data-chip')) {
      const group = t.closest('.chips');
      if (group && !group.hasAttribute('data-multi')) group.querySelectorAll('[data-chip]').forEach((c) => c.classList.remove('on'));
      t.classList.toggle('on', group && group.hasAttribute('data-multi') ? !t.classList.contains('on') : true);
    }
    if (t.hasAttribute('data-seg')) {
      t.parentElement.querySelectorAll('[data-seg]').forEach((c) => c.classList.remove('on'));
      t.classList.add('on');
    }
    if (t.hasAttribute('data-toast')) App.toast(t.getAttribute('data-toast'));
    if (t.hasAttribute('data-back')) { e.preventDefault(); App.back(); return; }
    if (t.hasAttribute('data-go')) { e.preventDefault(); const g = t.getAttribute('data-go'); if (g) App.go(g); }
  });
  window.addEventListener('hashchange', () => { App._skipPush = false; App.render(); });
})();
