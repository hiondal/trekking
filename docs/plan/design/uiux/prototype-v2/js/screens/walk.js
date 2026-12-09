/* 함께 걷기 묶음: 20 함께 걷기(견본) · 21 ~ 26은 이어서 씀
   공통 도우미 App.walk.* — 걷는 중 화면(20 · 21 · 22)이 같은 자리 · 같은 크기를 쓰도록 함 */
(function () {
  const { ui, data } = App;

  App.walk = {
    /* 위치 · 전파 상태 줄. o.signal: 'good'|'weak'|'none', o.loc: 'on'|'searching'|'paused' */
    status(o = {}) {
      const loc = o.loc === 'searching' ? `<span class="ws-item t-warn">${icon('locate')}위치를 찾는 중</span>`
        : o.loc === 'paused' ? `<span class="ws-item muted">${icon('pause')}내 위치 멈춤</span>`
          : `<span class="ws-item t-primary"><i class="live"></i>위치 켜짐</span>`;
      const sig = o.signal === 'weak' ? `<span class="ws-item t-warn">${icon('signalLow')}전파 약함</span>`
        : o.signal === 'none' ? `<span class="ws-item t-danger">${icon('signalLow')}전파 없음</span>`
          : `<span class="ws-item sub">${icon('signal')}전파 좋음</span>`;
      return `<div class="walk-status">${loc}${sig}<span class="spacer"></span>${o.right != null ? o.right : `<button class="tb-btn" style="min-height:48px;padding:0 8px" data-go="20/settings">${icon('settings')}<span>설정</span></button>`}</div>`;
    },
    /* 큰 단추 넷 — 어떤 상태에서도 자리 · 크기 그대로 */
    grid() {
      return `<div class="walk-grid">
        <button class="walk-btn rest" data-go="22">${icon('bench')}<span>쉬고 싶어요</span></button>
        <button class="walk-btn toilet" data-go="23">${icon('toilet')}<span>화장실</span></button>
        <button class="walk-btn finish" data-go="26">${icon('flag')}<span>마치기</span></button>
        <button class="walk-btn sos" data-go="25">${icon('phone')}<span>119</span></button>
      </div>`;
    },
    nextRest(o = {}) {
      if (o.paused) return `<div class="next-rest"><div><div class="nr-label">${icon('pause')}다음 쉴곳</div><div class="nr-name">위치를 멈췄어요</div></div><button class="btn btn-tonal" style="min-height:52px;padding:0 16px;font-size:18px" data-go="20">다시 켜기</button></div>`;
      return `<div class="next-rest"><div class="flex1"><div class="nr-label">${icon('bench')}다음 쉴곳</div><div class="nr-name">${o.name || '솔숲 벤치 쉼터'}</div></div><div class="nr-time">${o.min || 12}<small>분</small></div></div>`;
    },
    sun(text) {
      return `<div class="sun-line">${icon('sunset')}<span>${text || `해 지는 시각 ${data.sunset} · 내려갈 시간 넉넉해요`}</span></div>`;
    },
    map(o = {}) {
      return ui.map({ viewBox: o.viewBox || '0 60 330 280', done: o.done != null ? o.done : 0.12, markers: App.courseMarkers().concat(o.markers || [{ at: o.me != null ? o.me : 0.12, type: 'me', label: '나' }]), extra: o.extra });
    },
  };
  const W = App.walk;

  /* ───────── 20 함께 걷기 ───────── */
  App.define('20', {
    device: '두 분 휴대폰 · 같은 화면',
    variants: [
      { id: '', label: '기본' },
      { id: 'soon', label: '곧 쉼터예요' },
      { id: 'late', label: '늦게 온 알림' },
      { id: 'down', label: '하산 안내' },
      { id: 'off', label: '길 벗어남' },
      { id: 'weak', label: '전파 약함' },
      { id: 'paused', label: '내 위치 멈춤' },
      { id: 'partner', label: '배우자 위치 보임' },
      { id: 'passed', label: '쉴곳 지나침(C)' },
      { id: 'settings', label: '설정 창' },
    ],
    note: '큰 단추 넷(쉬고 싶어요 · 화장실 · 마치기 · 119)은 어떤 띠가 떠도 같은 자리 · 같은 크기. 띠는 지도 위에만 겹침. 이 화면에는 뒤로 · 메인이 없고 나가는 길은 [마치기].',
    render({ v }) {
      if (v === 'settings') {
        return ui.sheet('20', `<h2>걷는 중 설정</h2>
          <div class="list flat" style="margin:0 -20px">
            <button class="row" data-go="20/paused"><span class="ibox">${icon('pause')}</span><span class="row-main"><span class="row-title" style="display:block">내 위치 잠깐 멈추기</span><span class="row-sub" style="display:block">다시 켤 때까지 위치를 쓰지 않아요</span></span></button>
            ${ui.switchRow('배우자에게 내 위치 보임', '켜면 배우자 지도에 내 자리가 보여요', false)}
            ${ui.row({ icon: 'eye', title: '글씨 크기', sub: '휴대폰 설정의 글씨 크기를 따라요' })}
          </div>
          <div class="mt-16">${ui.btn('닫기', { kind: 'secondary', back: true })}</div>`, { underV: '' });
      }
      let banner = '';
      if (v === 'soon') banner = `<div class="banner solid-rest float-banner" role="alert">${icon('bench')}<div class="b-main"><div class="b-title">곧 쉼터예요. 잠깐 쉬어 가요</div><div class="b-text">솔숲 벤치 쉼터까지 120m</div><div class="b-action"><button class="btn" style="background:#fff;color:var(--rest-ink);min-height:52px;font-size:18px" data-go="21">확인했어요</button></div></div></div>`;
      if (v === 'late') banner = `<div class="banner info float-banner">${icon('bell')}<div class="b-main"><div class="b-title">곧 쉼터예요. 잠깐 쉬어 가요</div><div class="b-text">${ui.badge('12분 전 알림', 'info')} 전파가 약해 늦게 왔어요</div></div></div>`;
      if (v === 'down') banner = `<div class="banner warn float-banner" role="alert">${icon('sunset')}<div class="b-main"><div class="b-title">해 지기 전에 내려가요</div><div class="b-text">남은 길 50분. 지금 내려가면 넉넉해요</div><div class="b-action"><button class="link-btn" style="color:inherit" data-go="24/down">내려가는 길 보기 ${icon('chevron')}</button></div></div></div>`;
      if (v === 'off') banner = `<div class="banner warn float-banner" role="alert">${icon('route')}<div class="b-main"><div class="b-title">길에서 벗어났어요</div><div class="b-action"><button class="link-btn" style="color:inherit" data-go="24/back">돌아가는 길 보기 ${icon('chevron')}</button></div></div></div>`;
      if (v === 'passed') banner = `<div class="banner neutral float-banner" style="background:#fff">${icon('info')}<div class="b-main"><div class="b-title">쉴곳을 지났어요</div><div class="b-text">다음 쉴곳은 18분 뒤예요</div></div></div>`;
      if (v === 'weak') banner = `<div class="banner warn float-banner">${icon('signalLow')}<div class="b-main"><div class="b-title">전파가 약해 알림이 늦을 수 있어요</div><div class="b-text">마지막 위치 확인 10:42</div></div></div>`;
      const mapOpts = v === 'off' ? { me: 0.3, markers: [{ xy: [150, 240], type: 'me', label: '나' }], extra: [{ pts: [[150, 240], [118, 220], [104, 226]], kind: 'back' }] }
        : v === 'partner' ? { markers: [{ at: 0.12, type: 'me', label: '나' }, { at: 0.18, type: 'partner', label: '아빠' }] }
          : v === 'passed' ? { done: 0.32, markers: [{ at: 0.32, type: 'me', label: '나' }] }
            : {};
      const sig = v === 'weak' || v === 'late' ? 'weak' : 'good';
      return `<div class="scr" style="background:var(--surface)">
        ${W.status({ signal: sig, loc: v === 'paused' ? 'paused' : 'on' })}
        <div class="walk-map">${W.map(mapOpts)}${banner}</div>
        <div class="walk-panel">
          ${v === 'passed' ? W.nextRest({ name: '전망 그늘막', min: 18 }) : W.nextRest({ paused: v === 'paused' })}
          ${W.sun(v === 'down' ? '해 지는 시각 17:16 · 지금 내려가면 넉넉해요' : '')}
          ${W.grid()}
        </div>
      </div>`;
    },
  });

  /* ═════════ 21 ~ 26 (데브-프론트) ═════════
     21 · 22는 20과 같은 틀(지도 + 패널 + 큰 단추 넷). 23 ~ 26은 머리줄 왼쪽 '걷는 화면으로', [메인] 없음 */
  const toWalk = `<button class="tb-btn" data-go="20" aria-label="걷는 화면으로">${icon('back')}<span>걷는 화면으로</span></button>`;
  const walkTop = (title) => ui.topbar({ title: title || '', left: toWalk, right: '', white: true });
  const CHEER = { from: '딸', text: '엄마 아빠 오늘도 천천히, 재밌게!', point: 10 };
  const SOS = { address: '서울 도봉구 도봉동 산 29', grid: '다사 5487 6213', near: '솔숲 벤치 쉼터', last: '10:42' };
  const smallBtn = 'min-height:52px;padding:0 16px;font-size:18px';

  /* ───────── 21 쉬는 중 ───────── */
  App.define('21', {
    device: '쉬는 분 휴대폰만(배우자 화면은 그대로)',
    variants: [
      { id: '', label: '기본(응원 열림)' },
      { id: 'nocheer', label: '열 응원 없음 · 20분 안 됨' },
      { id: 'pointmax', label: '포인트 다 받음' },
      { id: 'weak', label: '전파 약함' },
    ],
    note: '쉼터 가까이에 정한 시간 넘게 머물면 저절로 바뀜(누를 단추 없음). 다시 움직이면 20으로 돌아감. 큰 단추 넷은 20과 같은 자리 · 크기. 응원 포인트 사유는 \'자녀 응원 메시지\'만.',
    render({ v }) {
      const cheer = v === 'nocheer'
        ? `<div class="row-flex" style="background:var(--surface);border-radius:var(--radius-md);padding:14px 16px;margin-top:12px">${icon('leaf', 't-primary')}<span class="title-3">오늘도 잘 걷고 있어요</span></div>`
        : `<div style="background:var(--surface);border-radius:var(--radius-md);padding:14px 16px;margin-top:12px">
            <div class="row-flex" style="justify-content:space-between"><span class="label t-rest">${CHEER.from}이 보낸 응원이 열렸어요</span>${v === 'pointmax' ? '' : ui.badge(`+${CHEER.point}점`, 'rest', 'coin')}</div>
            <p style="margin:4px 0 0;font:700 20px/1.45 var(--font-sans)">"${CHEER.text}"</p>
            ${v === 'pointmax' ? `<div class="body-sm sub mt-8 row-flex" style="gap:6px">${icon('coin')}<span>오늘은 포인트를 다 받으셨어요</span></div>` : ''}
          </div>`;
      const banner = v === 'weak' ? `<div class="banner warn float-banner">${icon('signalLow')}<div class="b-main"><div class="b-title">전파가 약해 알림이 늦을 수 있어요</div><div class="b-text">마지막 위치 확인 10:42</div></div></div>` : '';
      return `<div class="scr" style="background:var(--surface)">
        ${W.status({ signal: v === 'weak' ? 'weak' : 'good' })}
        <div class="walk-map">${W.map({ done: 0.28, me: 0.28 })}${banner}</div>
        <div class="walk-panel">
          <div class="card rest" style="padding:14px 16px;margin-bottom:12px">
            <div class="row-flex"><span class="ibox rest sm" style="background:var(--surface)">${icon('bench')}</span><h1 class="title-3" style="margin:0;color:var(--rest-ink)">솔숲 벤치 쉼터에서 쉬는 중이에요</h1></div>
            ${cheer}
          </div>
          <div class="row-flex" style="padding:0 6px 12px;font:600 18px/1.3 var(--font-sans)"><span class="row-flex sub" style="gap:6px">${icon('bench')}다음 쉴곳</span><span class="flex1" style="font-size:20px;font-weight:700">전망 그늘막</span><span class="num" style="font:800 28px/1 var(--font-sans)">22<small style="font-size:18px">분</small></span></div>
          ${W.grid()}
        </div>
      </div>`;
    },
  });

  /* ───────── 22 '우리 쉼' 보냄 ───────── */
  const ourBand = (o = {}) => `<div class="banner solid-rest" role="alert" style="margin-bottom:14px;padding:18px">${icon('bench')}<div class="b-main">
      ${o.late ? `<div style="margin-bottom:6px">${ui.badge(`${o.late}분 전 알림`, 'white', 'clock')}</div>` : ''}
      <div style="font:700 26px/1.3 var(--font-sans)">우리 잠깐 쉬어 가요</div>
      ${o.noDist ? '' : `<div class="b-text" style="font-size:20px">쉴 곳까지 120m</div>`}
      <div class="row-flex mt-12"><span class="flex1" style="font-weight:700;font-size:20px">솔숲 벤치 쉼터</span><button class="btn" style="background:var(--surface);color:var(--rest-ink);${smallBtn}" data-go="20">알겠어요</button></div>
    </div></div>`;
  App.define('22', {
    device: '누른 분 휴대폰 / 두 분 휴대폰(상태별)',
    variants: [
      { id: '', label: '누른 분: 알렸어요 · 되돌리기 3초' },
      { id: 'undone', label: '되돌림(보내지 않았어요)' },
      { id: 'both', label: '두 분 화면(3초 뒤)' },
      { id: 'already', label: '1분 안에 또 누름' },
      { id: 'noloc', label: '위치 동의 없음(거리 없이)' },
      { id: 'failed', label: '전파 없음(이 휴대폰만 진동)' },
      { id: 'resent', label: '전파 돌아옴(저절로 보냄)' },
      { id: 'late', label: '많이 늦게 감(꼬리표)' },
    ],
    note: '누른 분 화면에만 "알렸어요" · 되돌리기 · [화장실이 급해요]. 3초가 지나면 두 분 화면이 똑같아짐(누가 · 왜 0건). [화장실이 급해요]는 누른 분만 23으로, 상대에게는 같은 \'우리 쉼\' 문구만.',
    render({ v }) {
      let top;
      if (v === '') {
        top = `<div class="card tight" style="box-shadow:inset 0 0 0 2px var(--primary);margin-bottom:12px">
            <div class="row-flex"><span class="ibox primary sm">${icon('check')}</span><span class="title-2 t-primary">알렸어요</span></div>
            <div class="row-flex mt-12">
              <button class="btn btn-secondary" style="${smallBtn}" data-go="22/undone">${icon('undo')}<span>되돌리기</span></button>
              <div class="flex1" style="height:10px;border-radius:5px;background:var(--surface-sunken);overflow:hidden"><i data-undo-bar style="display:block;height:100%;width:100%;background:var(--primary);border-radius:5px"></i></div>
              <span class="label sub num" data-undo-sec style="min-width:36px;text-align:right">3초</span>
            </div>
          </div>
          <div style="margin-bottom:12px">${ui.btn('화장실이 급해요', { kind: 'toilet', icon: 'toilet', go: '23' })}</div>`;
      } else if (v === 'undone') {
        top = `<div class="banner neutral" style="margin-bottom:12px">${icon('undo')}<div class="b-main"><div class="b-title">보내지 않았어요</div><div class="b-text">상대 휴대폰에는 아무것도 가지 않았어요</div></div></div>${W.nextRest()}`;
      } else if (v === 'already') {
        top = `<div class="banner info" style="margin-bottom:12px">${icon('checkCircle')}<div class="b-main"><div class="b-title">이미 보냈어요</div><div class="b-text">1분 안에 다시 누르면 한 번으로 묶어요</div></div></div>${W.nextRest()}`;
      } else if (v === 'failed') {
        top = `<div class="banner warn" role="alert" style="margin-bottom:12px">${icon('signalLow')}<div class="b-main"><div class="b-title">알리지 못했어요</div><div class="b-text">이 휴대폰만 진동으로 알려요. 전파가 돌아오면 저절로 알려요</div></div></div>${W.nextRest()}`;
      } else if (v === 'resent') {
        top = `<div class="banner success" style="margin-bottom:12px">${icon('checkCircle')}<div class="b-main"><div class="b-title">알렸어요</div><div class="b-text">전파가 돌아와 저절로 보냈어요</div></div></div>${W.nextRest()}`;
      } else {
        top = ourBand({ noDist: v === 'noloc', late: v === 'late' ? 8 : 0 });
      }
      return `<div class="scr" style="background:var(--surface)">
        ${walkTop('우리 쉼')}
        <div class="walk-map">${W.map({})}</div>
        <div class="walk-panel">${top}${W.grid()}</div>
      </div>`;
    },
    mount(root, { v }) {
      if (v !== '') return;
      try { if (navigator.vibrate && navigator.userActivation && navigator.userActivation.hasBeenActive) navigator.vibrate([60, 40, 60]); } catch (e) { /* 진동 없는 기기 */ }
      const bar = root.querySelector('[data-undo-bar]');
      const sec = root.querySelector('[data-undo-sec]');
      requestAnimationFrame(() => requestAnimationFrame(() => { bar.style.transition = 'width 3s linear'; bar.style.width = '0%'; }));
      let left = 3;
      const tick = setInterval(() => {
        left -= 1;
        if (location.hash !== '#/22') { clearInterval(tick); return; }
        if (left > 0) sec.textContent = `${left}초`;
        else { clearInterval(tick); location.hash = '#/22/both'; }
      }, 1000);
    },
  });

  /* ───────── 23 가까운 쉼터 · 화장실 길 ───────── */
  const NEAR = [
    { name: '우이령 찻집', min: 20, ok: true, checked: '11월 30일', go: '24' },
    { name: '도착점 공원 화장실', min: 35, ok: true, checked: '12월 2일', go: '24' },
    { name: '산 아래 찻집 화장실', min: 15, ok: false, go: '24/unknown' },
  ];
  const courseToilets = () => `<div class="list">${data.stops.filter((s) => s.type === 'toilet' || s.type === 'cafe')
    .map((s) => ui.row({ icon: App.stopIcon[s.type], tone: App.stopTone[s.type], title: s.name, sub: s.sub })).join('')}</div>`;
  App.define('23', {
    device: '요청한 분 휴대폰에만',
    variants: [
      { id: '', label: '기본(가장 가까운 곳)' },
      { id: 'more', label: '다른 곳 펼침' },
      { id: 'range', label: '20분 안 고름' },
      { id: 'none', label: '확인된 곳 없음' },
      { id: 'noloc', label: '위치 동의 없음' },
    ],
    note: '이용할 수 있는 곳 가운데 가장 가까운 곳을 먼저. 잠김 · 이용 불가는 빠지고 미확인은 \'? 미확인\'으로 아래에. 배우자 화면 · 자녀 화면 · 포인트 사유 어디에도 남지 않음. 큰 단추 넷은 이 화면에 없음.',
    render({ v }) {
      const only = `<p class="legal-line mt-24">${icon('lock')}<span>이 안내는 이 휴대폰에만 보이고 어디에도 남지 않아요</span></p>`;
      let body;
      if (v === 'none' || v === 'noloc') {
        body = `${ui.banner({ tone: v === 'none' ? 'warn' : 'info', icon: v === 'none' ? 'alert' : 'locate', title: v === 'none' ? '가까이에 확인된 화장실이 없어요' : '화장실 길은 위치 동의 뒤에 볼 수 있어요', text: v === 'none' ? '코스에 있는 화장실을 알려 드려요' : '코스에 있는 화장실은 지금도 볼 수 있어요' })}
          <div class="section-title">이 코스의 화장실</div>${courseToilets()}`;
      } else {
        const range = v === 'range' ? 20 : 0;
        const list = NEAR.filter((n) => !range || n.min <= range);
        const rows = list.map((n) => ui.row({ icon: 'toilet', tone: n.ok ? 'toilet' : '', title: n.name, sub: n.ok ? `확인 ${n.checked}` : '? 미확인 · 이용 여부를 아직 몰라요', right: `<span class="num">${n.min}분</span>`, go: n.go })).join('');
        const chips = [20, 40, 60].map((m) => `<button class="chip${m === range ? ' on' : ''}" data-chip>${m}분 안</button>`).join('');
        body = `<div class="section-title" style="margin-top:12px">가장 가까운 곳</div>
          <div class="card">
            <div class="row-flex"><span class="ibox toilet lg">${icon('toilet')}</span><div class="flex1"><h2 class="title-1" style="margin:0">들머리 화장실</h2><div class="body sub">지금 걸음으로 <b class="t-toilet num" style="font-size:26px">8분</b></div></div></div>
            <div class="chips mt-16">${ui.badge('11월 28일 확인', 'primary', 'check')}${ui.badge('오전 6시 ~ 오후 10시', '', 'clock')}</div>
            <div class="mt-16">${ui.btn('길 보기', { go: '24', icon: 'route' })}</div>
          </div>
          <details class="mt-16"${v === 'more' || v === 'range' ? ' open' : ''}>
            <summary class="link-btn" style="list-style:none;cursor:pointer;padding:0 4px">다른 곳도 볼래요 ${icon('chevronDown')}</summary>
            <div class="list mt-8">${rows || `<div class="row"><span class="row-main"><span class="row-title" style="display:block">${range}분 안에는 다른 곳이 없어요</span></span></div>`}</div>
            <div class="body-sm sub mt-16" style="padding:0 4px">걸어서 갈 시간으로 좁혀 보기</div>
            <div class="chips mt-8">${chips}</div>
          </details>`;
      }
      return `<div class="scr">${ui.topbar({ title: '', left: toWalk, right: '' })}
        <div class="scr-body">${ui.headline('가까운 쉼터 · 화장실 길')}<div class="mt-16">${body}</div>${only}</div>
      </div>`;
    },
  });

  /* ───────── 24 걷는 길 보기 ───────── */
  const ME = [160, 186];
  const ROUTE24 = {
    '': { title: '들머리 화장실까지 가는 길', min: 8, kind: 'toilet', pts: [ME, [142, 160], [114, 148], [84, 136]], dest: { xy: [84, 136], type: 'toilet', label: '화장실' }, vb: '30 80 240 180', steps: ['오른쪽 나무 계단으로 내려가요', "갈림길에서 '들머리' 표지판 쪽으로 가요"] },
    down: { title: '내려가는 길', min: 35, kind: 'exit', pts: [ME, [178, 208], [196, 232], [210, 256]], dest: { xy: [210, 256], type: 'end', label: '하산 입구' }, vb: '50 120 260 195', steps: ['소나무 숲 갈림길에서 왼쪽 길로 가요', '마을버스 정류장까지 이어져요'] },
    back: { title: '코스로 돌아가는 길', min: 4, kind: 'back', me: [150, 240], pts: [[150, 240], [118, 222], [104, 222]], dest: { xy: [104, 222], type: 'start', label: '코스' }, vb: '20 130 240 180', steps: ['왔던 흙길을 따라 위로 올라가요'] },
  };
  App.define('24', {
    device: '본 분 휴대폰에만',
    variants: [
      { id: '', label: '화장실 가는 길' },
      { id: 'down', label: '내려가는 길(하산 안내)' },
      { id: 'back', label: '코스로 돌아가는 길(벗어남)' },
      { id: 'nosteps', label: '길 안내 글 없음(지도만)' },
      { id: 'unknown', label: '경로를 확인할 수 없어요' },
      { id: 'finish', label: '마친 뒤 하산 길(27에서)' },
    ],
    note: '운영자가 현장에서 확인한 걷는 길만 점선으로 그림. 확인 안 된 곳은 "경로를 확인할 수 없어요"(직선 화살표 · 직선길 0건). 길 안내 글은 운영자가 넣은 곳만.',
    render({ v }) {
      const left = v === 'finish' ? `<button class="tb-btn" data-go="27" aria-label="나들이 결과로">${icon('back')}<span>나들이 결과로</span></button>` : toWalk;
      const top = ui.topbar({ title: '', left, right: '', white: false });
      if (v === 'unknown') {
        const map = ui.map({ viewBox: '30 80 240 180', markers: [{ xy: ME, type: 'me', label: '나' }, { xy: [84, 136], type: 'toilet', label: '찻집', dim: true }] });
        return `<div class="scr">${top}
          <div class="scr-body">${ui.headline('산 아래 찻집 화장실', '이용 여부를 아직 확인하지 못한 곳이에요')}
            <div class="map-card mt-16">${map}</div>
            <div class="mt-12">${ui.banner({ tone: 'warn', icon: 'alert', title: '경로를 확인할 수 없어요', text: '걸어서 가는 길을 아직 확인하지 못했어요' })}</div>
            <div class="section-title">걷던 길로 갈 수 있는 곳</div>${courseToilets()}
          </div>
          ${ui.cta(ui.btn('걷는 화면으로 돌아가기', { go: '20' }))}</div>`;
      }
      const r = ROUTE24[v === 'nosteps' ? '' : v === 'finish' ? 'down' : v] || ROUTE24[''];
      const me = r.me || ME;
      const map = ui.map({ markers: [r.dest, { xy: me, type: 'me', label: '나' }], extra: [{ pts: r.pts, kind: r.kind }], label: r.title, viewBox: r.vb });
      const lineCol = r.kind === 'exit' ? 'var(--map-exit)' : r.kind === 'back' ? 'var(--ink-sub)' : 'var(--toilet)';
      const legend = `<div class="map-legend"><span><i style="display:inline-block;width:16px;height:16px;border-radius:50%;background:var(--map-me)"></i>지금 내 자리</span><span><i style="display:inline-block;width:28px;border-top:5px dashed ${lineCol}"></i>현장에서 확인한 길</span></div>`;
      const steps = v === 'nosteps' ? '' : `<div class="section-title">이렇게 가요</div>
        <div class="card"><ol style="margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:12px">${r.steps.map((s, i) => `<li class="row-flex" style="align-items:flex-start"><span class="badge primary num" style="min-width:36px;justify-content:center">${i + 1}</span><span class="body">${s}</span></li>`).join('')}</ol></div>`;
      const extraNote = v === 'down' || v === 'finish' ? `<div class="mt-16">${W.sun('해 지는 시각 17:16 · 지금 내려가면 넉넉해요')}</div>` : '';
      const cta = v === 'finish' ? ui.btn('나들이 결과로 돌아가기', { go: '27' }) : ui.btn('걷는 화면으로 돌아가기', { go: '20' });
      return `<div class="scr">${top}
        <div class="scr-body">${ui.headline(r.title, `지금 걸음으로 <b class="num" style="color:var(--ink)">${r.min}분</b>`)}
          <div class="map-card mt-16">${map}</div>${legend}${extraNote}
          ${steps}
          ${v === 'nosteps' ? `<p class="body-sm sub mt-16" style="padding:0 4px">이 길은 안내 글 없이 지도로만 보여 드려요</p>` : ''}
        </div>
        ${ui.cta(cta)}</div>`;
    },
  });

  /* ───────── 25 119 ───────── */
  App.define('25', {
    device: '누른 분 휴대폰',
    variants: [
      { id: '', label: '기본(위치 있음)' },
      { id: 'weak', label: '전파 약함(문자 안내)' },
      { id: 'noloc', label: '위치 없음' },
      { id: 'nosign', label: '표지판 없는 구간' },
    ],
    note: '20의 \'119\'를 누르면 확인 창 없이 휴대폰 기본 전화로 119가 걸리고, 통화 화면 뒤에 이 화면이 열려 있음. 비행기 모드에서도 열림(휴대폰 안 값만 씀). 국가지점번호 형식은 소방청 · 산림청 안내와 대조 뒤 확정(가정).',
    render({ v }) {
      const loc = v === 'noloc'
        ? `<div class="title-2" style="margin:4px 0 8px">지금 위치를 찾지 못했어요</div>${ui.kv([['마지막 위치 확인', SOS.last], ['가까운 쉼터', SOS.near]])}`
        : `<div style="font:800 32px/1.3 var(--font-sans);letter-spacing:-0.02em;margin:4px 0 12px">${SOS.address}</div>${ui.kv([['국가지점번호', `<span class="num">${SOS.grid}</span>`], ['가까운 쉼터', SOS.near], ['마지막 위치 확인', SOS.last]])}`;
      const sign = v === 'nosign'
        ? `<div class="card flat row-flex mt-12">${icon('info')}<span class="title-3">표지판 없음 · 위 위치 글자를 불러 주세요</span></div>`
        : `<div class="card flat row-flex mt-12" style="align-items:flex-start"><span class="ibox sm primary">${icon('pin')}</span><span class="title-3">가까운 위치표지판 번호를 알려 주세요</span></div>`;
      return `<div class="scr">${ui.topbar({ title: '', left: toWalk, right: '' })}
        <div class="scr-body">
          <div class="row-flex" style="padding:4px"><span class="ibox danger lg">${icon('phone')}</span><div><h1 class="title-1 t-danger" style="margin:0">119에 전화하고 있어요</h1><div class="body-sm sub">휴대폰 전화 화면이 먼저 떠요</div></div></div>
          ${v === 'weak' ? `<div class="mt-16">${ui.banner({ tone: 'warn', icon: 'signalLow', role: 'alert', title: '전화가 안 되면 119에 문자로 알리세요', text: '지금 전파가 약해요' })}</div>` : ''}
          <div class="section-title">지금 내 위치</div>
          <div class="card">${loc}</div>
          ${sign}
          <div class="mt-24">${ui.legal()}</div>
        </div>
        ${ui.cta(ui.btn('119에 다시 전화하기', { kind: 'danger', icon: 'phone', toast: '휴대폰 전화로 119를 걸어요' }))}
      </div>`;
    },
  });

  /* ───────── 26 마치기 확인 ───────── */
  App.define('26', {
    device: '누른 분 휴대폰(배우자 화면은 그대로)',
    variants: [
      { id: '', label: '중간에서 마치기' },
      { id: 'noreply', label: '응답 없을 때(아직 걷고 계세요?)' },
      { id: 'arrive', label: '도착점(확인 없이 마침)' },
    ],
    note: '걷는 화면 위 확인 창. 도착점 가까이에서 [마치기]를 누르면 묻지 않고 바로 27. 한 분만 마쳐도 나들이는 하나이고 배우자 화면은 바뀌지 않음. \'아직 걷고 계세요?\'에 정한 시간 동안 답이 없을 때만 중단.',
    render({ v }) {
      let inner;
      if (v === 'noreply') {
        inner = `<h2>아직 걷고 계세요?</h2><p>한동안 움직임이 없어 여쭤봐요. 답이 없으면 나들이를 마쳐 둘게요</p>
          <div class="stack">${ui.btn('계속 걷고 있어요', { go: '20' })}${ui.btn('여기서 마치기', { kind: 'secondary', go: '27' })}</div>`;
      } else if (v === 'arrive') {
        inner = `<div class="center"><span class="ibox primary lg" style="margin:0 auto 14px">${icon('flag')}</span></div>
          <h2 class="center">끝까지 함께 걸었어요</h2><p class="center">나들이를 마쳤어요. 위치 기록도 멈췄어요</p>
          ${ui.btn('나들이 결과 보기', { go: '27' })}`;
      } else {
        inner = `<h2>여기까지도 좋은 나들이예요</h2><p>여기서 마칠까요, 더 걸을까요?<br>마치면 가까운 하산 길을 알려 드려요</p>
          <div class="stack">${ui.btn('여기서 마치기', { go: '27' })}${ui.btn('더 걷기', { kind: 'secondary', go: '20' })}</div>`;
      }
      return ui.dialog('20', inner);
    },
  });
})();
