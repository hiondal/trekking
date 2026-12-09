/* 남기기 · 추억 묶음: 27 나들이 결과 · 28 한 줄 후기 쓰기 · 29 사진 남기기 · 30 세 가지 질문 ·
   31 남기기 완료 · 32 추억 상세 · 33 포인트 이력
   흐름: 26 → 27 → (28 · 29 → 27 남김 표시) → 30 → 31 → 07 · 32 */
(function () {
  const { ui, data } = App;
  const C = data.course;
  const ME = data.me.nick;
  const SP = data.me.spouse;

  /* 오늘 나들이(27 · 31 · 32가 같은 값을 씀) */
  const TODAY = { course: C.name, route: 'pine', date: '12월 9일(수)', dateShort: '12월 9일', time: '2시간 40분', km: '3.9' };
  /* 메인 '지난 나들이'에서 들어온 추억(07 → 32) */
  const PAST = { course: '물소리 계곡 데크길', route: 'valley', date: '11월 30일(일)', dateShort: '11월 30일', time: '1시간 50분', km: '3.1' };

  /* 사진 칸 · 큰 그림(그림 + 다른 style을 함께 쓰려고 App.bg 대신 씀) */
  const pic = (k, style) => `style="background-image:url('${App.img(k)}');background-size:cover;background-position:center;${style || ''}"`;
  const hero = (k, ratio) => `<div role="img" aria-label="나들이 그림" ${pic(k, `aspect-ratio:${ratio || '16 / 9'};border-radius:var(--radius-lg);background-color:var(--surface-sunken)`)}></div>`;

  /* 남긴 뒤 돌아갈 곳: 27에서 왔으면 27(남김 표시), 32에서 왔으면 32 */
  function finishLeave(kind, msg) {
    const prev = App.hist[App.hist.length - 1] || '';
    App.hist.pop();
    let target;
    if (prev.startsWith('32')) target = '32';
    else {
      const pv = prev.split('/')[1] || '';
      const other = kind === 'review' ? pv === 'photo' || pv === 'both' : pv === 'review' || pv === 'both';
      target = '27/' + (other ? 'both' : kind);
    }
    location.hash = '#/' + target;
    setTimeout(() => App.toast(msg, { icon: 'coin' }), 80);
  }

  /* ───────── 27 나들이 결과 ───────── */
  App.define('27', {
    variants: [
      { id: '', label: '끝까지(아무것도 안 남김)' },
      { id: 'mid', label: '중간 마침' },
      { id: 'review', label: '후기 남김 표시' },
      { id: 'photo', label: '사진 남김 표시' },
      { id: 'both', label: '후기 · 사진 남김 표시' },
      { id: 'visible', label: '배우자에게 내 위치 보였음' },
      { id: 'novalue', label: "못 잰 값('-')" },
      { id: 'keep', label: '추억 지도 1년 남기기(C)' },
    ],
    note: '결과(코스 · 날짜 · 걸은 시간 · 거리)가 먼저, 남기기는 고를 때만. 후기 · 사진은 순서 없이 하나만 또는 둘 다. 휴대폰 안 기록으로 바로 보임(전파 없어도). 못 잰 값은 \'-\'(지어낸 숫자 0건). [다 남겼어요] · [나중에 남기기] 모두 30 세 가지 질문으로. 걷기가 끝나 [뒤로]는 없음.',
    render({ v }) {
      const mid = v === 'mid';
      const review = v === 'review' || v === 'both';
      const photo = v === 'photo' || v === 'both';
      const time = mid ? '1시간 20분' : TODAY.time;
      const km = v === 'novalue' ? '-' : mid ? '2.1' : TODAY.km;
      const done = ui.badge('남겼어요', 'primary', 'check');
      const leave = `
        <div class="section-title" style="margin:24px 4px 4px">오늘을 남겨 볼까요?</div>
        <p class="body-sm sub" style="margin:0 4px 12px">언제든 추억에서도 남길 수 있어요</p>
        <div class="list">
          ${ui.row({ icon: 'edit', tone: 'primary', title: '후기 남기기', sub: review ? `${SP}에게 쓴 한 줄 고치기` : `${SP}에게 한 줄`, go: '28', right: review ? done : '' })}
          ${ui.row({ icon: 'camera', tone: 'primary', title: '사진 남기기', sub: photo ? '사진 더하기' : '두 분 사진을 한곳에', go: '29', right: photo ? done : '' })}
        </div>`;
      const keep = v === 'keep'
        ? `<div class="list mt-16">${ui.switchRow('이 길을 추억 지도로 1년 남길까요?', '켜면 내가 걸은 길을 1년 둬요. 끄면 90일 뒤 지워져요', false)}</div>`
        : '';
      const visible = v === 'visible'
        ? `<div class="mt-16">${ui.banner({ tone: 'neutral', icon: 'eye', text: '이번 나들이에서 배우자에게 내 위치가 보였어요' })}</div>`
        : '';
      const cta = review || photo
        ? ui.btn('다 남겼어요', { go: '30' }) + ui.btn('나중에 남기기', { kind: 'ghost', go: '30' })
        : ui.btn('나중에 남기기', { kind: 'secondary', go: '30' });
      return `<div class="scr">${ui.topbar({ title: '나들이 결과', back: false })}
        <div class="scr-body">
          ${hero(mid ? 'couple' : 'bench', '21 / 9')}
          <div class="headline mt-16"><h1>${mid ? '여기까지도 좋은 나들이예요' : '오늘 함께 잘 걸었어요'}</h1><p>${TODAY.course} · ${TODAY.date}</p></div>
          <div class="card mt-12" style="display:grid;grid-template-columns:1fr 1px 1fr;gap:16px;padding:18px 20px">
            <div class="stat"><span class="stat-label">걸은 시간</span><span class="stat-value" style="font-size:26px;white-space:nowrap">${time}</span></div>
            <div style="background:var(--line)"></div>
            <div class="stat"><span class="stat-label">걸은 거리</span><span class="stat-value" style="font-size:26px;white-space:nowrap">${km}${km === '-' ? '' : '<small style="font-size:20px">km</small>'}</span></div>
            ${v === 'novalue' ? `<p class="body-sm sub" style="grid-column:1 / -1;margin:0">전파가 약해 거리를 재지 못했어요. 못 잰 값은 '-'로 보여 드려요</p>` : ''}
          </div>
          ${mid ? `<div class="list mt-12">${ui.row({ icon: 'route', tone: 'primary', title: '가까운 하산 길 보기', sub: '가장 가까운 내려가는 길', go: '24/down' })}</div>` : ''}
          ${leave}${keep}${visible}
        </div>
        ${ui.cta(cta)}
      </div>`;
    },
  });

  /* ───────── 28 한 줄 후기 쓰기 ───────── */
  const PRESETS = ['고마웠어요', '같이 걸어 좋았어요', '다음에 또 가요'];
  let draft = '';
  App.define('28', {
    variants: [
      { id: '', label: '새로 쓰기' },
      { id: 'typing', label: '쓰는 중' },
      { id: 'empty', label: '별점만 고름(남기기 막힘)' },
      { id: 'edit', label: '이미 쓴 후기 고치기' },
      { id: 'leave', label: '쓰다가 메인으로(확인 창)' },
      { id: 'pick', label: '고르는 문구 · 말로 쓰기(C)' },
      { id: 'nomic', label: '말로 쓰기 · 마이크 허용 없음(C)' },
    ],
    note: '받는 사람은 배우자. 한 줄이 비면 [남기기]를 누를 수 없음(별점만으로는 남기지 않음). 한 사람 후기 1개, 이미 쓴 사람은 같은 화면이 고치기로 열림. 남기면 27로 돌아가 \'남겼어요\' 표시 + 잠깐 알림 "+20점 · 트래킹 후기". 쓰다가 [메인]을 누르면 확인 창.',
    render({ v }) {
      if (v === 'leave') {
        return ui.dialog('28', `<h2>쓰던 내용이 사라져요</h2><p>메인으로 가면 쓰던 한 줄은 남지 않아요</p>
          <div class="stack">${ui.btn('계속 쓰기', { back: true })}${ui.btn('메인으로 가기', { kind: 'ghost', attrs: 'data-drop-draft' })}</div>`, { underV: 'typing' });
      }
      const edit = v === 'edit';
      const text = v === 'typing' ? '오늘 쉬어 가자고 해 줘서 고마웠어요' : edit ? '쉬어 가자고 해 줘서 고마웠어요' : '';
      const stars = edit ? 5 : v === 'empty' ? 4 : 0;
      const pick = v === 'pick' || v === 'nomic';
      const chips = pick ? `
        <div class="label sub mt-16">눌러서 고르기</div>
        <div class="chips mt-8">${PRESETS.map((p) => `<button class="chip" data-chip data-preset="${p}">${p}</button>`).join('')}</div>
        <div class="mt-12">${ui.btn('말로 쓰기', { kind: 'secondary', icon: 'mic', attrs: 'data-mic' })}</div>
        ${v === 'nomic' ? `<div class="mt-12">${ui.banner({ tone: 'warn', icon: 'mic', title: '말로 쓰려면 허용이 필요해요', text: '휴대폰 설정에서 마이크를 허용해 주세요', action: `<button class="link-btn" style="color:inherit" data-toast="휴대폰 설정을 열어요">설정 열기 ${icon('chevron')}</button>` })}</div>` : ''}` : '';
      return `<div class="scr white">${ui.topbar({ title: edit ? '한 줄 후기 고치기' : '한 줄 후기', white: true })}
        <div class="scr-body">
          ${ui.badge(`받는 사람 · ${SP}`, 'primary', 'heart')}
          ${ui.headline(edit ? `${SP}에게 쓴 한 줄` : `${SP}에게 한 줄`, '오늘 함께 걸은 마음을 짧게 남겨요')}
          <div class="field mt-16">
            <label for="rv-text" class="sr-only">한 줄 후기</label>
            <div class="input-box${v === 'empty' ? ' error' : ''}"><textarea id="rv-text" rows="2" maxlength="60" placeholder="예: 쉬어 가자고 해 줘서 고마웠어요">${text}</textarea></div>
            <div class="row-flex">
              <span class="f-error" data-err style="${v === 'empty' ? '' : 'display:none'}">${icon('alert')}한 줄을 써 주세요</span>
              <span class="spacer"></span>
              <span class="f-help num" data-count>${text.length} / 60자</span>
            </div>
          </div>
          ${chips}
          <div class="section-title">별점 <span class="body-sm sub" style="font-weight:400">고르고 싶을 때만</span></div>
          <div class="stars" data-stars>${[1, 2, 3, 4, 5].map((n) => `<button class="${n <= stars ? 'on' : ''}" data-star="${n}" aria-label="별 ${n}개" aria-pressed="${n <= stars}">${icon('star')}</button>`).join('')}</div>
          <p class="body-sm sub" style="margin:8px 4px 0">같은 별을 한 번 더 누르면 지워져요</p>
        </div>
        ${ui.cta(ui.btn(edit ? '고쳐서 남기기' : '남기기', { attrs: 'data-save', disabled: !text }), text ? '' : '한 줄을 쓰면 남길 수 있어요')}
      </div>`;
    },
    mount(root, { v }) {
      if (v === 'leave') {
        root.querySelector('[data-drop-draft]').addEventListener('click', () => { draft = ''; App.hist = []; location.hash = '#/07'; });
        return;
      }
      const ta = root.querySelector('#rv-text');
      const count = root.querySelector('[data-count]');
      const err = root.querySelector('[data-err]');
      const save = root.querySelector('[data-save]');
      const note = root.querySelector('.cta-note');
      if (v === '' && draft) ta.value = draft;
      const sync = () => {
        const has = !!ta.value.trim();
        count.textContent = `${ta.value.length} / 60자`;
        save.disabled = !has;
        if (note) note.style.display = has ? 'none' : '';
        if (has) { err.style.display = 'none'; ta.parentElement.classList.remove('error'); }
        draft = ta.value;
      };
      ta.addEventListener('input', sync);
      sync();
      root.querySelectorAll('[data-preset]').forEach((c) => c.addEventListener('click', () => { ta.value = c.dataset.preset; sync(); }));
      const mic = root.querySelector('[data-mic]');
      if (mic) mic.addEventListener('click', () => {
        if (v === 'nomic') { App.toast('말로 쓰려면 허용이 필요해요', { icon: 'mic' }); return; }
        ta.value = '오늘 쉬어 가자고 해 줘서 고마웠어요'; sync();
        App.toast('들은 대로 채웠어요. 남기기 전에 고칠 수 있어요', { icon: 'mic' });
      });
      let stars = root.querySelectorAll('[data-stars] .on').length;
      const paint = () => root.querySelectorAll('[data-star]').forEach((b) => { const on = +b.dataset.star <= stars; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
      root.querySelectorAll('[data-star]').forEach((b) => b.addEventListener('click', () => { const n = +b.dataset.star; stars = stars === n ? 0 : n; paint(); }));
      /* 쓰던 글이 있으면 [메인]을 눌렀을 때 확인 창 */
      const home = root.querySelector('.topbar [data-go="07"]');
      if (home) home.addEventListener('click', (e) => { if (ta.value.trim()) { e.stopPropagation(); App.go('28/leave'); } });
      save.addEventListener('click', () => {
        if (!ta.value.trim()) { err.style.display = ''; ta.parentElement.classList.add('error'); return; }
        draft = '';
        finishLeave('review', v === 'edit' ? '고친 한 줄을 남겼어요' : '+20점 · 트래킹 후기');
      });
    },
  });

  /* ───────── 29 사진 남기기 ───────── */
  const MAX = 20;
  const photoCell = (k, st) => {
    if (!st) return `<div class="photo" role="img" aria-label="고른 사진" ${pic(k)}></div>`;
    if (st === 'more') return `<div role="img" aria-label="사진 15장 더" style="position:relative;aspect-ratio:1;border-radius:var(--radius-md);overflow:hidden;background:var(--surface-dark)"><div ${pic(k, 'position:absolute;inset:0;opacity:.45')}></div><span class="title-2" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--ink-inverse)">+15장</span></div>`;
    return `<div role="img" aria-label="${st === 'up' ? '올리는 중인 사진' : '대기 중인 사진'}" style="position:relative;aspect-ratio:1;border-radius:var(--radius-md);overflow:hidden;background:var(--surface)"><div ${pic(k, 'position:absolute;inset:0;opacity:.5')}></div><span style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center"><span class="ibox sm" style="background:var(--surface);color:var(--ink-sub)">${icon(st === 'up' ? 'upload' : 'clock')}</span></span></div>`;
  };
  App.define('29', {
    variants: [
      { id: '', label: '고르는 중(3장 올림)' },
      { id: 'empty', label: '아직 사진 없음' },
      { id: 'uploading', label: '올리는 중 2/3' },
      { id: 'offline', label: '전파 없음(모두 대기 중)' },
      { id: 'noperm', label: '사진 · 카메라 허용 없음' },
      { id: 'full', label: '20장 가득' },
    ],
    note: '두 분 휴대폰 사진이 같은 나들이 하나에 모임. 사진 속 위치 정보는 지우고 크기를 줄여 올림. 전파가 없으면 휴대폰에 \'대기 중\'으로 두고 전파가 돌아오면 저절로 올림. 최대 장수(20장)는 설정값. 남기면 27로 돌아가 \'남겼어요\' 표시 + "+20점 · 사진 등록".',
    render({ v }) {
      const imgs = ['couple', 'valley', 'bench', 'pine', 'lake'];
      let cells = '';
      let status = '';
      if (v === '' ) { cells = imgs.slice(0, 3).map((k) => photoCell(k)).join(''); status = `${icon('checkCircle')}<span>3장 모두 올렸어요</span>`; }
      if (v === 'uploading') { cells = photoCell('couple') + photoCell('valley', 'up') + photoCell('bench', 'wait'); status = `${icon('upload')}<span>올리는 중 2/3 · 1장 대기 중</span>`; }
      if (v === 'offline') { cells = imgs.slice(0, 3).map((k) => photoCell(k, 'wait')).join(''); status = `${icon('clock')}<span>3장 대기 중 · 전파가 돌아오면 올려요</span>`; }
      if (v === 'full') { cells = imgs.map((k) => photoCell(k)).join('') + photoCell('ridge', 'more'); status = `${icon('checkCircle')}<span>20장 모두 올렸어요</span>`; }
      const n = v === 'full' ? 20 : v === 'empty' || v === 'noperm' ? 0 : 3;
      const add = `<button class="photo-add" data-add="lake"${v === 'full' ? ' disabled style="opacity:.5"' : ''}>${icon('plus')}<span>더하기</span></button>`;
      const picks = v === 'noperm'
        ? ui.banner({ tone: 'warn', icon: 'camera', title: '사진을 남기려면 허용이 필요해요', text: '휴대폰 설정에서 사진 · 카메라를 허용해 주세요', action: `<button class="link-btn" style="color:inherit" data-toast="휴대폰 설정을 열어요">설정 열기 ${icon('chevron')}</button>` })
        : `<div class="list">
            ${ui.row({ icon: 'camera', tone: 'primary', title: '카메라로 지금 찍기', attrs: 'data-add="couple"' })}
            ${ui.row({ icon: 'image', tone: 'primary', title: '사진첩에서 고르기', sub: '여러 장을 한 번에 골라도 돼요', attrs: 'data-add="pine"' })}
          </div>`;
      const top = v === 'offline'
        ? `<div class="mt-16">${ui.banner({ tone: 'warn', icon: 'signalLow', title: '전파가 없어 휴대폰에 먼저 모아 둬요', text: '전파가 돌아오면 저절로 올려요' })}</div>`
        : v === 'full' ? `<div class="mt-16">${ui.banner({ tone: 'info', icon: 'info', text: `이 나들이에는 ${MAX}장까지 남길 수 있어요` })}</div>` : '';
      const grid = v === 'noperm' ? '' : `
        <div class="section-title">고른 사진 <span class="body-sm sub num" data-n style="font-weight:600">${n} / ${MAX}장</span></div>
        <div class="photo-grid" data-grid style="gap:8px">${cells}${add}</div>
        ${status ? `<p class="row-flex body-sm sub" data-status style="margin:12px 4px 0;gap:8px">${status}</p>` : ''}`;
      return `<div class="scr">${ui.topbar({ title: '사진 남기기' })}
        <div class="scr-body">
          ${ui.headline('오늘 사진을 모아요', '두 분 사진이 한 나들이에 모여요')}
          <div class="mt-16">${picks}</div>
          ${top}${grid}
          <div class="mt-24">${ui.legal('사진 속 위치 정보는 지우고 올려요')}</div>
        </div>
        ${ui.cta(ui.btn('다 골랐어요', { attrs: 'data-save', disabled: n === 0 }), n === 0 ? '사진을 하나 넣어 주세요' : '')}
      </div>`;
    },
    mount(root, { v }) {
      const grid = root.querySelector('[data-grid]');
      const save = root.querySelector('[data-save]');
      const nEl = root.querySelector('[data-n]');
      let n = v === 'full' ? MAX : v === 'empty' || v === 'noperm' ? 0 : 3;
      root.querySelectorAll('[data-add]').forEach((b) => b.addEventListener('click', () => {
        if (!grid) return;
        if (n >= MAX) { App.toast(`이 나들이에는 ${MAX}장까지 남길 수 있어요`, { icon: 'info' }); return; }
        grid.querySelector('.photo-add').insertAdjacentHTML('beforebegin', photoCell(b.dataset.add));
        n++;
        nEl.textContent = `${n} / ${MAX}장`;
        save.disabled = false;
        const note = root.querySelector('.cta-note'); if (note) note.style.display = 'none';
      }));
      save.addEventListener('click', () => finishLeave('photo', '+20점 · 사진 등록'));
    },
  });

  /* ───────── 30 세 가지 질문 ───────── */
  const face = (k) => `<svg class="ic" viewBox="0 0 24 24" style="width:36px;height:36px;color:var(--primary)" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M8.5 9.5h.01M15.5 9.5h.01" stroke-width="3"/><path d="M8 15.5 Q12 ${(15.5 + k * 1.6).toFixed(1)} 16 15.5"/></svg>`;
  const faceRow = (k, t) => `<span style="display:inline-flex;align-items:center;gap:12px">${face(k)}${t}</span>`;
  App.define('30', {
    variants: [
      { id: '', label: '질문 1/3' },
      { id: 'q2', label: '질문 2/3' },
      { id: 'q2why', label: "질문 2/3 · '있었어요' 고른 뒤" },
      { id: 'q3', label: '질문 3/3' },
      { id: 'notice', label: '저녁 알림으로 들어옴' },
    ],
    note: '두 분 각자 휴대폰에서 따로 답함. 답은 배우자 · 자녀 화면에 보이지 않음. 포인트 없음. 1번 보기 글은 시범 설계 확인 뒤 확정(가정). 답하지 않으면 그날 저녁 한 번만 다시 알림("오늘 나들이, 세 가지만 여쭤봐도 될까요?") → 이 화면, 그 뒤 다시 묻지 않음. [건너뛰기] 한 번 또는 3/3 마침 → 31.',
    render({ v }) {
      const step = v === 'q2' || v === 'q2why' ? 2 : v === 'q3' ? 3 : 1;
      let q, body;
      if (step === 1) {
        q = '오늘 정한 끝까지 함께 걸으셨어요?';
        body = `<div class="choices">${ui.choice('네, 끝까지 함께 걸었어요')}${ui.choice('중간에 마쳤어요')}${ui.choice('따로 걸은 구간이 있었어요')}</div>`;
      } else if (step === 2) {
        const why = v === 'q2why';
        q = '말 못 하고 참은 일이 있었나요?';
        body = `<div class="choices" data-q2>${ui.choice('있었어요', '', why, { attrs: 'data-yes' })}${ui.choice('없었어요', '', false, { attrs: 'data-no' })}</div>
          <div data-why style="${why ? '' : 'display:none'}">
            <div class="section-title" style="margin-top:24px">어떤 일이었나요?</div>
            <p class="body-sm sub" style="margin:-6px 4px 12px">해당하는 것을 모두 골라 주세요</p>
            <div class="choices">${ui.choice('말을 못 해서', '', false, { multi: true })}${ui.choice('어디 있는지 몰라서', '', false, { multi: true })}</div>
          </div>`;
      } else {
        q = '오늘 나들이는 어땠어요?';
        body = `<div class="choices">${[[2, '아주 좋았어요'], [1, '좋았어요'], [0, '보통이었어요'], [-1, '조금 아쉬웠어요'], [-2, '아쉬웠어요']].map(([k, t]) => ui.choice(faceRow(k, t))).join('')}</div>`;
      }
      const intro = step === 1
        ? `<div class="card tight row-flex" style="align-items:flex-start"><span class="ibox sm primary">${icon('lock')}</span><p class="body-sm" style="margin:0">답은 서비스를 고치는 데만 쓰고 배우자 · 자녀에게 보이지 않아요. 답하지 않아도 괜찮아요</p></div>`
        : `<p class="legal-line" style="margin:0 4px">${icon('lock')}<span>배우자 · 자녀에게 보이지 않아요</span></p>`;
      const notice = v === 'notice'
        ? `<div class="banner info" style="margin-bottom:12px">${icon('bell')}<div class="b-main"><div class="b-title">저녁 알림에서 열었어요</div><div class="b-text">오늘 나들이, 세 가지만 여쭤봐도 될까요?</div></div></div>`
        : '';
      const next = step === 1 ? '30/q2' : step === 2 ? '30/q3' : '31';
      return `<div class="scr">${ui.topbar({ title: '세 가지 질문', back: false, right: `<span class="label sub num" style="display:flex;align-items:center;padding:0 12px">질문 ${step}/3</span>` })}
        <div class="scr-body">
          <div class="progress" style="height:6px" aria-hidden="true"><i style="width:${(step / 3) * 100}%"></i></div>
          <div class="mt-16">${notice}${intro}</div>
          <div class="mt-16">${ui.headline(q)}</div>
          <div class="mt-16">${body}</div>
        </div>
        ${ui.cta(ui.btn(step === 3 ? '마치기' : '다음', { go: next }) + ui.btn('건너뛰기', { kind: 'ghost', go: '31' }))}
      </div>`;
    },
    mount(root) {
      const why = root.querySelector('[data-why]');
      if (!why) return;
      root.querySelector('[data-yes]').addEventListener('click', () => { why.style.display = ''; });
      root.querySelector('[data-no]').addEventListener('click', () => { why.style.display = 'none'; });
    },
  });

  /* ───────── 31 남기기 완료 ───────── */
  App.define('31', {
    variants: [
      { id: '', label: '후기 · 사진 남김(+40점)' },
      { id: 'reviewonly', label: '후기만 남김(+20점)' },
      { id: 'photoonly', label: '사진만 남김(+20점)' },
      { id: 'nothing', label: '남긴 것 없음(포인트 줄 없음)' },
    ],
    note: '거리 · 걸음 수로 상을 주는 말 0건. 남긴 것이 없으면 포인트 줄은 없음. [메인으로] → 07, [추억 보기] → 32. 아래 단추 둘이 길을 맡아 머리줄에는 [뒤로] · [메인]을 두지 않음.',
    render({ v }) {
      const pts = v === 'nothing' ? 0 : v === 'reviewonly' || v === 'photoonly' ? 20 : 40;
      const what = v === 'reviewonly' ? '후기' : v === 'photoonly' ? '사진' : '후기 · 사진';
      const points = pts ? `
        <div class="card soft row-flex mt-24" style="padding:18px 20px">
          <span class="ibox primary" style="background:var(--surface)">${icon('coin')}</span>
          <div class="flex1"><div class="label sub">받은 포인트 · ${what}</div><div class="title-2 t-primary num">+${pts}점</div></div>
          <button class="link-btn" data-go="33">이력 ${icon('chevron')}</button>
        </div>` : '';
      return `<div class="scr white">${ui.topbar({ title: '', back: false, home: false, white: true })}
        <div class="scr-body">
          ${hero('couple', '4 / 3')}
          <div class="center" style="padding:28px 8px 0">
            <h1 class="title-1" style="margin:0">오늘 이만큼 걸었어요</h1>
            <p class="body sub" style="margin:8px 0 0">${TODAY.course} · ${TODAY.time}</p>
          </div>
          ${points}
        </div>
        ${ui.cta(ui.btn('메인으로', { go: '07' }) + ui.btn('추억 보기', { kind: 'secondary', go: '32' }))}
      </div>`;
    },
  });

  /* ───────── 32 추억 상세 ───────── */
  const stars5 = (n) => `<span style="display:inline-flex;gap:2px;color:var(--rest)" aria-label="별 ${n}개">${Array.from({ length: n }, () => icon('star').replace('<svg', '<svg style="fill:currentColor;width:22px;height:22px"')).join('')}</span>`;
  App.define('32', {
    variants: [
      { id: '', label: '기본(사진 · 서로의 한 줄 · 자녀 응원)' },
      { id: 'nophoto', label: '사진 없음' },
      { id: 'otherone', label: '한 분만 수락한 자녀 · 다른 분 화면' },
      { id: 'withdrawn', label: '탈퇴한 분의 글' },
      { id: 'remind', label: '남기기 다시 알림(C)' },
      { id: 'map', label: '추억 지도 · 한 줄 요약(C)' },
      { id: 'mapgone', label: '경로 보관 기간 지남(C)' },
      { id: 'again', label: '이 길 다시 가기 · 좋았어요(C)' },
      { id: 'liked', label: '이 길 좋았어요 이미 남김(C)' },
    ],
    note: '첫 시범판(v0.9)은 (C)를 뺀 모양: 사진 · 서로의 한 줄 · 자녀 응원 칸. 중간 마침 나들이도 같은 모양. 한 분만 연결을 수락한 자녀의 응원은 수락한 분 화면에만 글, 다른 분 화면에는 개수만. 한 줄 요약은 정해진 틀 문장 · 확보된 값만. 메인 \'지난 나들이\'로 들어오면 그 나들이(11월 30일)를 보여 줌.',
    render({ v, under }) {
      const prev = App.hist[App.hist.length - 1] || '';
      const M = !under && prev.startsWith('07') ? PAST : TODAY;
      const past = M === PAST;
      const remind = v === 'remind';
      const noPhoto = v === 'nophoto' || remind;
      const photos = past ? ['valley', 'couple', 'bench'] : ['couple', 'pine', 'bench'];
      const gallery = noPhoto
        ? `<div style="position:relative">${hero(past ? 'valley' : C.img, '16 / 10')}<span class="badge white" style="position:absolute;left:12px;top:12px">${icon('image')}코스 사진</span></div>`
        : `<div style="position:relative">
            <div data-strip style="display:flex;gap:8px;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;border-radius:var(--radius-lg)" aria-label="두 분 사진 ${photos.length}장, 옆으로 넘겨 보세요">
              ${photos.map((k) => `<div role="img" aria-label="나들이 사진" ${pic(k, 'flex:0 0 100%;aspect-ratio:16 / 10;border-radius:var(--radius-lg);scroll-snap-align:center')}></div>`).join('')}
            </div>
            <span class="badge white num" data-pos style="position:absolute;right:12px;top:12px">1 / ${photos.length}</span>
          </div>
          <div class="dots mt-12" data-dots>${photos.map((_, i) => `<i class="${i ? '' : 'on'}"></i>`).join('')}</div>`;
      const remindCard = remind ? `
        <div class="card soft mt-16">
          <div class="title-3">이날 후기 · 사진을 남겨 볼까요?</div>
          <p class="body-sm sub" style="margin:4px 0 14px">지금 남겨도 같은 나들이에 모여요</p>
          <div class="btn-row">${ui.btn('후기 남기기', { kind: 'secondary', icon: 'edit', go: '28' })}${ui.btn('사진 남기기', { kind: 'secondary', icon: 'camera', go: '29' })}</div>
        </div>` : '';
      const mine = past ? '물소리 들으며 쉬어 가서 좋았어요' : '쉬어 가자고 해 줘서 고마웠어요';
      const theirs = past ? '다음엔 단풍길 가요' : '천천히 걸어 줘서 고마워요';
      const msgs = `
        <div class="section-title">서로에게 쓴 한 줄</div>
        <div class="card stack">
          ${remind ? '' : `<div class="quote primary">${mine}<span class="q-from" style="display:flex;align-items:center;justify-content:space-between;gap:8px"><span>${ME} → ${SP}</span>${stars5(5)}</span></div>`}
          <div class="quote">${theirs}<span class="q-from">${v === 'withdrawn' ? `탈퇴한 분 → ${ME}` : `${SP} → ${ME}`}</span></div>
        </div>`;
      const cheer = `
        <div class="section-title">자녀 응원</div>
        ${v === 'otherone'
          ? `<div class="list">${ui.row({ icon: 'heart', tone: 'rest', title: '응원 1개', sub: '연결을 수락한 분 화면에서 글을 볼 수 있어요' })}</div>`
          : `<div class="card"><div class="quote rest">엄마 아빠 오늘도 천천히, 재밌게!<span class="q-from">딸</span></div></div>`}`;
      const showMap = v === 'map' || v === 'again' || v === 'liked';
      const mapSec = showMap ? `
        <div class="section-title">걸은 길과 쉰 곳</div>
        <div class="map-card">${ui.map({ route: App.routes[M.route], label: '걸은 길 그림 지도', markers: [{ at: 0, type: 'start', label: '출발' }, { at: 0.27, type: 'bench', label: '벤치' }, { at: 0.52, type: 'shade', label: '그늘' }, { at: 0.76, type: 'cafe', label: '찻집' }, { at: 1, type: 'end', label: '도착' }] })}</div>
        <div class="card row-flex mt-12" style="padding:16px 18px"><span class="ibox primary sm">${icon('bench')}</span><p class="body" style="margin:0">이날 두 분은 쉼터 3곳에서 쉬며 ${M.time} 걸었어요</p></div>`
        : v === 'mapgone' ? `
        <div class="section-title">걸은 길과 쉰 곳</div>
        <div class="card row-flex" style="padding:18px"><span class="ibox">${icon('map')}</span><p class="body sub" style="margin:0">경로는 보관 기간이 지나 지워졌어요</p></div>` : '';
      const liked = v === 'liked';
      const likeRow = v === 'again' || liked ? `
        <div class="mt-16">${ui.btn(`이 길 좋았어요 · ${liked ? C.likes + 1 : C.likes}`, { kind: liked ? 'tonal' : 'secondary', icon: 'heart', attrs: `data-like aria-pressed="${liked}"` })}</div>` : '';
      const cta = v === 'again' || liked
        ? ui.cta(ui.btn('이 길 다시 가기', { go: '11', icon: 'walk' }) + ui.btn('비슷한 길 보기', { kind: 'ghost', go: '07' }))
        : '';
      return `<div class="scr">${ui.topbar({ title: `${M.dateShort} 나들이` })}
        <div class="scr-body">
          ${gallery}
          <div class="headline mt-16"><h1>${M.course}</h1><p>${M.date} · ${M.time} · ${M.km}km</p></div>
          ${remindCard}${msgs}${cheer}${mapSec}${likeRow}
        </div>
        ${cta}
      </div>`;
    },
    mount(root, { v }) {
      const strip = root.querySelector('[data-strip]');
      if (strip) {
        const dots = root.querySelectorAll('[data-dots] i');
        const pos = root.querySelector('[data-pos]');
        strip.addEventListener('scroll', () => {
          const i = Math.round(strip.scrollLeft / (strip.clientWidth + 8));
          dots.forEach((d, j) => d.classList.toggle('on', i === j));
          pos.textContent = `${i + 1} / ${dots.length}`;
        });
      }
      const like = root.querySelector('[data-like]');
      if (like) {
        let on = v === 'liked';
        like.addEventListener('click', () => {
          if (on) { App.toast('이미 남기셨어요', { icon: 'heart' }); return; }
          on = true;
          like.classList.replace('btn-secondary', 'btn-tonal');
          like.setAttribute('aria-pressed', 'true');
          like.querySelector('span').textContent = `이 길 좋았어요 · ${C.likes + 1}`;
          App.toast('좋았던 길로 남겼어요', { icon: 'heart' });
        });
      }
    },
  });

  /* ───────── 33 포인트 이력 ───────── */
  const HIST = [
    ['12월 9일', '사진 등록', 20], ['12월 9일', '트래킹 후기', 20], ['12월 9일', '자녀 응원 메시지', 10],
    ['11월 30일', '사진 등록', 20], ['11월 30일', '트래킹 후기', 20],
    ['11월 22일', '자녀 응원 메시지', 10], ['11월 22일', '트래킹 후기', 20], ['11월 15일', '사진 등록', 20], ['11월 15일', '트래킹 후기', 20],
  ];
  const REASON_ICON = { '사진 등록': 'camera', '트래킹 후기': 'edit', '자녀 응원 메시지': 'heart' };
  const histRow = ([d, r, p], hidden) => ui.row({ icon: REASON_ICON[r], tone: r === '자녀 응원 메시지' ? 'rest' : 'primary', title: r, sub: d, right: `<span class="t-primary num">+${p}점</span>`, attrs: hidden ? 'data-more-row style="display:none"' : '' }).replace(/^<button/, '<div').replace(/<\/button>$/, '</div>');
  App.define('33', {
    variants: [
      { id: '', label: '기본(최근 5줄 + 더 보기)' },
      { id: 'more', label: '더 보기 누른 뒤' },
      { id: 'empty', label: '이력 0건' },
    ],
    note: '받은 날짜 · 사유 · 점수를 최근 날짜부터. 사유는 자녀 응원 메시지 · 트래킹 후기 · 사진 등록 세 가지만(누가 눌렀는지 · 화장실 · 거리 · 걸음 수 0건). 누적 1,240점은 메인과 같은 예시 값이고 목록은 최근 몇 줄만 보여 줌.',
    render({ v }) {
      const empty = v === 'empty';
      const all = v === 'more';
      const total = `<div class="card">
          <div class="label sub">모은 포인트</div>
          <div class="display t-primary num" style="margin-top:4px">${empty ? 0 : data.points.toLocaleString()}<span class="title-2" style="margin-left:4px">점</span></div>
          <div class="mt-16">${ui.banner({ tone: 'neutral', icon: 'info', text: '포인트는 돈이 아니에요. 바꾸거나 남에게 줄 수 없어요' })}</div>
        </div>`;
      const how = `<div class="section-title">이렇게 쌓여요</div>
        <div class="card">${ui.kv([['트래킹 후기', '20점'], ['사진 등록', '20점'], ['자녀 응원 메시지', '10점']])}<p class="body-sm sub" style="margin:8px 0 0">한 나들이에 사유마다 한 번씩 쌓여요</p></div>`;
      if (empty) {
        return `<div class="scr">${ui.topbar({ title: '포인트 이력' })}
          <div class="scr-body">${total}
            ${ui.result({ icon: 'coin', title: '아직 모은 포인트가 없어요', text: '쉼터에서 쉬면 자녀분 응원이 열려요' })}
            ${how}
          </div></div>`;
      }
      const rows = HIST.map((h, i) => histRow(h, !all && i >= 5)).join('');
      return `<div class="scr">${ui.topbar({ title: '포인트 이력' })}
        <div class="scr-body">${total}
          <div class="section-title">받은 내역</div>
          <div class="list" data-list>${rows}</div>
          ${all ? '' : `<div class="mt-12">${ui.btn('더 보기', { kind: 'secondary', icon: 'chevronDown', attrs: 'data-more' })}</div>`}
          ${how}
        </div></div>`;
    },
    mount(root) {
      const more = root.querySelector('[data-more]');
      if (more) more.addEventListener('click', () => { root.querySelectorAll('[data-more-row]').forEach((r) => (r.style.display = '')); more.parentElement.remove(); });
    },
  });
})();
