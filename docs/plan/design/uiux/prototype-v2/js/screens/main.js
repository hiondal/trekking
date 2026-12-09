/* 07 메인 · 08 지역 고르기 · 11 코스 상세 (견본 화면) */
(function () {
  const { ui, data } = App;
  const C = data.course;

  /* ───────── 07 메인 ───────── */
  App.define('07', {
    variants: [
      { id: '', label: '기본' },
      { id: 'warn', label: '특보 날' },
      { id: 'request', label: '자녀 연결 요청' },
      { id: 'planned', label: '예정 코스 있음' },
      { id: 'one', label: '한 분만 연결됨' },
      { id: 'noweather', label: '날씨 못 불러옴' },
      { id: 'noregion', label: '지역 미설정' },
      { id: 'first', label: '첫 나들이 전' },
    ],
    note: '첫 화면에서 누를 곳은 지역 · 내 정보 · (요청 띠) · 큰 카드 4개 이하. 거리 · 쉼터 수 · 지도는 코스 상세에서 보여 줌.',
    render({ v }) {
      const region = v === 'noregion' ? '지역 고르기' : App.state.region || data.region;
      const top = `<header class="topbar" style="padding:8px 12px 4px">
        <button class="tb-btn" data-go="08" style="font:700 24px/1.2 var(--font-sans);gap:2px">${region}${icon('chevronDown')}</button>
        <div class="spacer"></div>
        <button class="tb-btn" data-go="34">${icon('user')}<span>내 정보</span></button>
      </header>`;
      const warnCard = v === 'warn'
        ? `<div class="card rest" style="padding:22px"><div class="row-flex" style="align-items:flex-start"><span class="ibox rest">${icon('sun')}</span><div><div class="title-3">오늘은 쉬어 가요</div><p class="card-text" style="color:#7d2e06">서울 북부에 폭염주의보가 있어요. 오늘은 그늘에서 쉬고, 걷기는 다음에 해요.</p></div></div></div>`
        : '';
      const weather = v === 'noweather'
        ? ui.banner({ tone: 'warn', icon: 'alert', text: '오늘 날씨를 확인하지 못했어요. 출발 전에 기상청에서 확인해 주세요' })
        : v === 'warn' ? '' : `<div class="row-flex sub" style="padding:0 4px;font:500 18px/1.4 var(--font-sans)">${icon('sun')}<span>맑음 · 낮 최고 9도 · 오전 7시 기준</span></div>`;
      const request = v === 'request'
        ? `<button class="banner info" data-go="09" style="width:100%;text-align:left">${icon('users')}<span class="b-main"><span class="b-title" style="display:block">딸이 연결을 요청했어요</span><span class="b-text" style="display:block">눌러서 확인해 주세요</span></span>${icon('chevron')}</button>`
        : '';
      const one = v === 'one'
        ? ui.banner({ tone: 'neutral', icon: 'info', text: '두 분이 모두 연결되면 함께 걷기를 시작할 수 있어요. 길은 지금도 볼 수 있어요.' })
        : '';
      const hero = (c, label) => `
        <div class="section-title">${label}</div>
        <article class="hero-card" data-go="11" role="button" tabindex="0" aria-label="${c.name} 자세히 보기">
          <div class="hero-img" ${App.bg(c.img)}><span class="badge white">${icon('bench')}쉼터 4곳</span></div>
          <div class="hero-body">
            <h2 class="card-title" style="font-size:28px">${c.name}</h2>
            <p class="card-text">${c.reason}</p>
            <div class="card-meta"><span>${icon('thumb')}좋았어요 ${c.likes}</span></div>
          </div>
        </article>`;
      let main;
      if (v === 'noregion') {
        main = `<div class="section-title">오늘 걷기 좋은 길</div><div class="card center" style="padding:32px 20px"><span class="ibox lg primary" style="margin:0 auto 16px">${icon('pin')}</span><div class="title-2">어느 쪽에서 걸을까요?</div><p class="card-text">지역을 고르면 두 분께 맞는 길을 골라 드려요</p><div class="mt-24">${ui.btn('지역 고르기', { go: '08' })}</div></div>`;
      } else if (v === 'planned') {
        main = `<div class="section-title">다가오는 나들이</div>
          <article class="hero-card" data-go="11" role="button" tabindex="0">
            <div class="hero-img" ${App.bg('ridge')}><span class="badge solid">${icon('calendar')}12월 13일 토요일</span></div>
            <div class="hero-body"><h2 class="card-title" style="font-size:28px">단풍 능선 산책길</h2><p class="card-text">담아 둔 길이에요. 출발 전에 길 정보를 받아 두세요</p>
            <div class="card-meta"><span class="t-warn">${icon('alert')}통제 정보가 바뀌었어요</span></div></div>
          </article>${hero(C, '오늘 걷기 좋은 길')}`;
      } else {
        main = hero(C, '오늘 걷기 좋은 길');
      }
      const last = v === 'first'
        ? `<div class="card flat" style="padding:20px"><div class="title-3">아직 함께 걸은 날이 없어요</div><p class="card-text">첫 나들이를 골라 볼까요? 위의 길이 두 분께 맞는 길이에요</p></div>`
        : `<div class="list">${ui.row({ thumb: 'valley', title: '물소리 계곡 데크길', sub: '11월 30일 · 함께 걸은 날', go: '32' })}</div>`;
      const planned = v === 'planned' || v === 'first' || v === 'noregion' ? '' : `
        <div class="section-title">다음에 갈 길</div>
        <div class="list">${ui.row({ thumb: 'ridge', title: '단풍 능선 산책길', sub: '12월 13일 토요일', go: '11' })}</div>`;
      const others = v === 'noregion' ? '' : `
        <div class="section-title">다른 추천 길</div>
        <div class="list">${data.otherCourses.slice(0, 2).map((o) => ui.row({ thumb: o.img, title: o.name, sub: `${o.km}km · 쉼터 ${o.rests}곳`, go: '11' })).join('')}</div>`;
      return `<div class="scr">${top}
        <div class="scr-body"><div class="stack">${weather}${warnCard}${request}${one}</div>
          ${main}
          <div class="section-title">지난 나들이</div>${last}
          ${planned}${others}
          <div class="list mt-24">${ui.row({ icon: 'coin', tone: 'primary', title: `포인트 ${data.points.toLocaleString()}점`, sub: '쉼을 잘 지킨 날 쌓여요', go: '33' })}</div>
          ${v === 'first' ? '' : `<p class="body-sm muted mt-16" style="padding:0 4px">지난 나들이는 위치 기록 없이 끝났어요.</p>`}
        </div></div>`;
    },
  });

  /* ───────── 08 지역 고르기(아래 창) ───────── */
  const REGIONS = [['서울 북부', '북한산 · 도봉산 쪽'], ['서울 동부', '아차산 · 용마산 쪽'], ['서울 남부', '관악산 · 우면산 쪽'], ['경기 북부', '의정부 · 양주 쪽'], ['경기 남부', '수원 · 용인 쪽'], ['인천 · 경기 서부', '계양산 · 부천 쪽']];
  App.define('08', {
    note: '위치 권한을 묻지 않음. 고른 지역은 저장되어 다음에도 그대로.',
    render() {
      const cur = App.state.region || data.region;
      return ui.sheet('07', `<h2>어느 쪽에서 걸을까요?</h2><p class="sheet-text">고른 지역은 다음에도 그대로 써요</p>
        <div class="choices">${REGIONS.map(([n, s]) => ui.choice(n, s, n === cur, { attrs: `data-region="${n}"` })).join('')}</div>
        <div class="mt-24 stack">${ui.btn('이 지역으로', { attrs: 'data-pick-region' })}${ui.btn('닫기', { kind: 'ghost', back: true })}</div>`);
    },
    mount(root) {
      root.querySelector('[data-pick-region]').addEventListener('click', () => {
        const on = root.querySelector('[data-region].on');
        if (on) { App.state.region = on.dataset.region; App.save(); }
        App.hist = []; location.hash = '#/07';
        setTimeout(() => App.toast(`${App.state.region} 길을 골라 드릴게요`), 50);
      });
    },
  });

  /* ───────── 11 코스 상세 ───────── */
  App.define('11', {
    variants: [
      { id: '', label: '기본' },
      { id: 'closed', label: '통제 중' },
      { id: 'unknown', label: '통제 정보 못 불러옴' },
      { id: 'waiting', label: '배우자 기다리는 중' },
      { id: 'warn', label: '특보 날' },
    ],
    note: '이유 문장은 AI가 문장만 다듬고 숫자는 운영자가 현장에서 확인한 값. 출처 · 공공누리 표시는 맨 아래 고정 자리.',
    render({ v }) {
      const control = v === 'closed'
        ? `<div class="banner danger" role="alert">${icon('alert')}<div class="b-main"><div class="b-title">지금은 들어갈 수 없는 구간이 있어요</div><div class="b-text">우이령 고개 구간 산불 조심 기간 통제 · 12월 9일 9:00 확인</div><div class="b-action"><button class="link-btn" style="color:inherit" data-toast="공식 사이트를 열어요">공식 사이트 열기 ${icon('chevron')}</button></div></div></div>`
        : v === 'unknown'
          ? ui.banner({ tone: 'warn', icon: 'alert', title: '통제 정보를 확인하지 못했어요', text: '공식 사이트에서 꼭 확인해 주세요', action: `<button class="link-btn" style="color:inherit" data-toast="공식 사이트를 열어요">공식 사이트 열기 ${icon('chevron')}</button>` })
          : `<div class="card tight row-flex" style="align-items:flex-start"><span class="ibox primary sm">${icon('shieldCheck')}</span><div class="flex1"><div class="label">출입 통제 없음</div><div class="body-sm sub">12월 9일 9:00 확인 · 최종 확인은 직접 해 주세요</div><button class="link-btn" data-toast="공식 사이트를 열어요">공식 사이트 열기 ${icon('chevron')}</button></div></div>`;
      const bottom = v === 'closed'
        ? ui.btn('다른 길 보기', { go: '07', kind: 'primary' })
        : v === 'waiting'
          ? ui.btn('아빠 준비 기다리는 중 보기', { go: '16', icon: 'clock' })
          : ui.btn('함께 걷기 시작', { go: '16', icon: 'walk' });
      const warnNote = v === 'warn' ? `<div class="banner rest" style="padding:12px 16px">${icon('sun')}<div class="b-main"><b>오늘은 쉬어 가요</b> · 폭염주의보가 있어요</div></div>` : '';
      return `<div class="scr">${ui.topbar({ title: C.name })}
        <div class="scr-body">
          <div class="map-card">${ui.map({ markers: App.courseMarkers() })}</div>
          <div class="mt-16" style="padding:0 4px">
            <h1 class="title-1" style="margin:0">${C.name}</h1>
            <p class="body-sm sub" style="margin:4px 0 0">${C.place}</p>
          </div>
          <div class="stat-grid mt-16">
            ${ui.stat('거리', C.km, 'km')}
            ${ui.stat('예상 시간', '2시간 30분')}
          </div>
          <p class="body-sm sub" style="margin:8px 4px 0">쉬는 시간을 넣은 두 분 걸음 기준이에요</p>
          <div class="chips mt-12">${ui.badge(C.climb, '', 'mountain')}${ui.badge(C.stairs, '', 'stairs')}${ui.badge('화장실 2곳', 'toilet', 'toilet')}</div>

          <div class="section-title">왜 이 길이에요?</div>
          <div class="card">
            <p class="body" style="margin:0">${C.reason}</p>
            <details class="mt-12"><summary class="link-btn" style="list-style:none;cursor:pointer">확인한 숫자 보기 ${icon('chevronDown')}</summary>
              <div class="mt-8">${ui.kv([['쉼터 사이 가장 긴 시간', '22분'], ['가장 가파른 곳', '짧은 계단 40칸'], ['화장실', '2곳 · 12월 2일 확인']])}</div>
            </details>
          </div>

          <div class="section-title">쉼터 4곳 <button class="more" data-go="12">목록 보기${icon('chevron')}</button></div>
          <div class="card">
            <div class="stops">${data.stops.slice(0, 4).map((s, i) => `
              <div class="stop"><div class="s-rail"><span class="ibox sm ${App.stopTone[s.type]}">${icon(App.stopIcon[s.type])}</span></div>
              <div class="s-body"><div class="s-time">${i === 0 ? '출발점' : `앞 쉼터에서 ${s.min}분`}</div><div class="s-name">${s.name}</div></div></div>`).join('')}
            </div>
          </div>

          <div class="section-title">출입 통제</div>
          ${control}

          <div class="list mt-16">
            ${ui.row({ icon: 'bookmark', tone: 'primary', title: '다음에 갈 길로 담기', go: '14' })}
            ${ui.row({ icon: 'download', tone: 'primary', title: '길 정보 받기', sub: '산에서 전파가 없을 때 대비해요', go: '15' })}
          </div>

          <div class="card flat mt-16 row-flex">
            <div class="flex1"><div class="label">두 분이 함께 쓰는 이용권을 준비하고 있어요</div><div class="body-sm sub">지금은 모두 무료예요</div></div>
            <button class="btn btn-tonal" style="min-height:48px;padding:0 14px;font-size:18px" data-interest>관심 있어요</button>
          </div>
          <p class="body-sm muted mt-24" style="padding:0 4px">출처: 산림청 숲길 정보(공공누리 제1유형) · 쉼터는 쉬엄쉬엄이 현장에서 확인</p>
        </div>
        ${ui.cta(warnNote + bottom)}
      </div>`;
    },
    mount(root) {
      const b = root.querySelector('[data-interest]');
      if (b) b.addEventListener('click', () => { b.innerHTML = `${icon('check')}관심 남김`; App.toast('지금은 모두 무료예요. 준비되면 알려 드릴게요'); });
    },
  });
})();
