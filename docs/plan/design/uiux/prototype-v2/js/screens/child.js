/* 자녀 문자 링크 화면 묶음: 40 ~ 50 (앱 설치 없이 문자 속 주소로 여는 휴대폰 웹 화면)
   흐름 A 대리가입: 40 → 41(아래 창) → 42 → 43 → 44 → 45
   흐름 H 연결 · 응원: 45 → 46 → 47 → 45, 49 → 45, 48 → 새 링크 문자, 45 → 50(확인 창)
   지킬 것: 연결된 뒤 화면(45 ~ 50)에 부모님 위치 · 누가 쉬자고 했는지 · 화장실 · 걸음 빠르기를 보이지 않음 */
(function () {
  const { ui } = App;

  /* ───────── 예시 값(v1 uiux 10.1과 같은 번호) ───────── */
  const P = {
    mom: { call: '엄마', phone: '010-2345-1234' },
    dad: { call: '아빠', phone: '010-2345-5678' },
    me: { name: '이은솔', call: '딸', phone: '010-3456-7890' },
    registered: '010-9999-0000',
  };
  const mask = (p) => '010-****-' + String(p).replace(/\D/g, '').slice(-4);
  const CHEERS = ['천천히, 재밌게 다녀오세요', '쉬어 가면서 걸으세요', '사진 많이 찍어 오세요'];
  const NAMES = ['솔바람 부부', '느린걸음 부부', '둘레길 부부', '햇살산책 부부'];
  const AGES = ['50대 초반', '50대 중반', '50대 후반', '60대 초반', '60대 중반', '60대 후반'];
  const PACES = ['보통보다 빠르게', '보통으로', '천천히 쉬엄쉬엄'];
  const REGIONS = ['서울 북부', '서울 동부', '서울 남부', '경기 북부', '경기 남부', '인천 · 경기 서부'];

  /* ───────── 공통 머리: 웹 머리(쉬엄쉬엄) + [뒤로] · 제목 ───────── */
  const HOME = `<button class="tb-btn" data-go="45" style="min-height:48px">${icon('home')}<span>처음으로</span></button>`;
  const head = (title, o = {}) => {
    const top = `<div class="web-top" style="min-height:56px;padding:4px 8px 4px 16px"><span class="brand-dot">${icon('footprints')}</span><span>쉬엄쉬엄</span><span class="spacer"></span>${o.home ? HOME : ''}</div>`;
    const back = o.back ? `<button class="tb-btn" data-go="${o.back}" aria-label="뒤로">${icon('back')}<span>뒤로</span></button>` : '';
    return top + ui.topbar({ title, white: true, left: back, right: '' });
  };
  const err = (t) => `<div class="f-error" role="alert" style="font:600 18px/1.45 var(--font-sans);color:var(--danger);display:flex;gap:6px;align-items:flex-start">${icon('alert')}<span>${t}</span></div>`;
  const help = (t) => `<div class="f-help">${t}</div>`;
  const phoneField = (id, label, value, o = {}) => `<div class="field${o.cls ? ' ' + o.cls : ''}">
      <label for="${id}">${label}</label>
      <div class="input-box${o.error ? ' error' : ''}"><input id="${id}" type="tel" inputmode="numeric" autocomplete="off" placeholder="010-0000-0000" value="${value || ''}" data-phone${o.error ? ' aria-invalid="true"' : ''}></div>
      ${o.error ? err(o.error) : ''}${o.help ? help(o.help) : ''}
    </div>`;
  const chips = (items, on, o = {}) => `<div class="chips"${o.style ? ` style="${o.style}"` : ''}${o.attrs ? ' ' + o.attrs : ''}>${items.map((t) => `<button class="chip${t === on ? ' on' : ''}" data-chip${o.chipStyle ? ` style="${o.chipStyle}"` : ''}>${t}</button>`).join('')}</div>`;
  const smallBtn = (label, attrs, kind) => `<button class="btn btn-${kind || 'secondary'}" style="min-height:48px;padding:0 16px;font-size:18px" ${attrs || ''}>${label}</button>`;
  /* 번호 칸에 숫자만 받고 010-0000-0000 모양으로 */
  const bindPhones = (root) => root.querySelectorAll('[data-phone]').forEach((inp) => inp.addEventListener('input', () => {
    const d = inp.value.replace(/\D/g, '').slice(0, 11);
    inp.value = d.length > 7 ? `${d.slice(0, 3)}-${d.slice(3, 7)}-${d.slice(7)}` : d.length > 3 ? `${d.slice(0, 3)}-${d.slice(3)}` : d;
  }));
  /* '직접 쓰기' 칩을 누르면 호칭 칸을 보임 */
  const bindCustomCall = (root) => root.querySelectorAll('[data-callgroup]').forEach((g) => g.addEventListener('click', () => setTimeout(() => {
    const on = g.querySelector('.chip.on');
    const f = g.parentElement.querySelector('[data-customcall]');
    if (f) f.style.display = on && on.textContent === '직접 쓰기' ? 'flex' : 'none';
  })));
  const customCall = (id, label) => `<div class="field mt-12" data-customcall style="display:none"><label for="${id}">${label}</label><div class="input-box"><input id="${id}" type="text" maxlength="6" placeholder="예: 어머니"></div></div>`;
  /* 남은 시간 줄임(9:58 → 0:00) */
  const countdown = (root) => {
    const el = root.querySelector('[data-countdown]');
    if (!el) return;
    let s = +el.dataset.countdown;
    const t = setInterval(() => {
      if (!document.contains(el)) return clearInterval(t);
      s = Math.max(0, s - 1);
      el.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
    }, 1000);
  };

  /* ───────── 40 부모님 번호 등록 ───────── */
  App.define('40', {
    variants: [
      { id: '', label: '빈 칸' },
      { id: 'filled', label: '다 넣음' },
      { id: 'invalid', label: '번호 자리 모자람' },
      { id: 'same', label: '두 칸 같은 번호' },
      { id: 'registered', label: '이미 가입된 번호' },
      { id: 'agree', label: '번호 쓰는 곳 보기' },
    ],
    note: '시범 안내 문자 속 주소로 들어오는 첫 화면이라 [뒤로]가 없음. 동의 1칸 + "부모님께 알리고 넣는 정보예요" 1칸을 모두 골라야 [다음]. 이미 가입된 번호는 그 번호만 멈추고 새 번호만 다음으로.',
    render({ v }) {
      if (v === 'agree') {
        return ui.sheet('40', `<h2>내 번호는 이렇게 써요</h2><p class="sheet-text">부모님 번호와 따로, 내 번호를 쓰는 데 동의를 받아요</p>
          ${ui.bullets(['부모님 연결 요청과 응원 안내 문자를 보낼 때만 써요', '광고 문자는 보내지 않아요', '동의한 때를 기록해 둬요. 부모님 동의와는 따로 남아요'])}
          <div class="mt-24">${ui.btn('확인했어요', { go: '40' })}</div>`);
      }
      const filled = v && v !== 'agree';
      const checked = filled;
      const momPhone = v === 'invalid' ? '010-2345-12' : filled ? P.mom.phone : '';
      const dadPhone = v === 'same' ? P.mom.phone : v === 'registered' ? P.registered : filled ? P.dad.phone : '';
      const momErr = v === 'invalid' ? '010으로 시작하는 11자리를 넣어 주세요' : '';
      const dadErr = v === 'same' ? '두 분 번호가 같아요. 다시 확인해 주세요' : v === 'registered' ? '이미 가입되어 있어요' : '';
      const dadHelp = v === 'registered' ? '이 번호는 여기서 멈추고, 엄마 번호만 다음으로 가요' : '';
      const person = (n, idx, call, phone, e, h) => `<div class="card">
          <div class="title-3">${n}</div>
          <div class="f-label mt-12" style="font:600 18px/1.4 var(--font-sans);color:var(--ink-sub)">호칭</div>
          <div class="mt-8">${chips(['엄마', '아빠', '직접 쓰기'], call, { attrs: 'data-callgroup' })}${customCall(`call${idx}`, '호칭 직접 쓰기')}</div>
          ${phoneField(`phone${idx}`, '휴대폰 번호', phone, { error: e, help: h, cls: 'mt-16' })}
        </div>`;
      const blocked = v === 'invalid' || v === 'same';
      const ok = checked && !blocked;
      const note = blocked ? '빨간 칸을 고치면 다음으로 갈 수 있어요' : ok ? '' : '아래 두 칸을 모두 고르면 다음으로 갈 수 있어요';
      return `<div class="scr">${head('부모님 번호 등록')}
        <div class="scr-body">
          ${ui.steps(1, 4)}
          ${ui.headline('부모님 두 분 번호를 넣어 주세요', '두 분이 각자 휴대폰으로 써요')}
          <div class="stack mt-16">
            ${person('첫째 분', 0, '엄마', momPhone, momErr)}
            ${person('둘째 분', 1, '아빠', dadPhone, dadErr, dadHelp)}
            <div class="card">
              <div class="title-3">내 번호</div>
              ${phoneField('phoneMe', '내 휴대폰 번호', filled ? P.me.phone : '', { help: '부모님 연결 요청과 응원 안내 문자에만 써요', cls: 'mt-12' })}
            </div>
          </div>
          <div class="section-title">넣기 전에 확인해 주세요</div>
          <div class="choices" data-agrees>
            ${ui.choice('내 휴대폰 번호를 모으고 쓰는 데 동의해요', '꼭 골라야 해요', checked, { multi: true })}
            ${ui.choice('부모님께 알리고 넣는 정보예요', '부모님께 미리 말씀드렸어요', checked, { multi: true })}
          </div>
          <button class="link-btn mt-8" data-go="40/agree">내 번호를 어디에 쓰는지 보기 ${icon('chevron')}</button>
        </div>
        ${ui.cta(ui.btn('다음', { go: '41', disabled: !ok, attrs: 'data-next' }), note ? `<span data-next-note>${note}</span>` : '<span data-next-note></span>')}
      </div>`;
    },
    mount(root, { v }) {
      bindPhones(root);
      bindCustomCall(root);
      if (v === 'invalid' || v === 'same' || v === 'agree') return;
      const group = root.querySelector('[data-agrees]');
      const next = root.querySelector('[data-next]');
      const note = root.querySelector('[data-next-note]');
      group.addEventListener('click', () => setTimeout(() => {
        const all = [...group.querySelectorAll('[data-choice]')].every((c) => c.classList.contains('on'));
        next.disabled = !all;
        note.textContent = all ? '' : '아래 두 칸을 모두 고르면 다음으로 갈 수 있어요';
        note.parentElement.style.display = all ? 'none' : '';
      }));
      if (!note.textContent) note.parentElement.style.display = 'none';
    },
  });

  /* ───────── 41 번호 다시 확인(40 위 아래 창) ───────── */
  App.define('41', {
    variants: [
      { id: '', label: '엄마 번호' },
      { id: 'second', label: '아빠 번호' },
    ],
    note: '번호마다 한 번씩(엄마 → 아빠). [맞아요]를 받은 번호만 42로 감. [아니에요, 고칠게요]는 40으로.',
    render({ v }) {
      const p = v === 'second' ? P.dad : P.mom;
      return ui.sheet('40', `<div class="row-flex" style="justify-content:space-between"><span class="label sub">번호 다시 확인</span>${ui.badge(`${v === 'second' ? 2 : 1} / 2`, 'primary')}</div>
        <h2 class="mt-12">${p.call} 번호가 맞나요?</h2>
        <div class="display center" style="margin:20px 0 24px;font-size:36px" aria-label="${p.call} 번호 ${mask(p.phone).replace(/\*/g, '별표')}">${mask(p.phone)}</div>
        <p class="sheet-text center">맞으면 이 번호로 확인 문자를 보내요</p>
        <div class="stack">${ui.btn('맞아요', { go: v === 'second' ? '42' : '41/second' })}${ui.btn('아니에요, 고칠게요', { kind: 'secondary', go: '40/filled' })}</div>`, { underV: 'filled' });
    },
  });

  /* ───────── 42 문자 확인번호 넣기 ───────── */
  const CODE = '715204';
  App.define('42', {
    variants: [
      { id: '', label: '빈 칸' },
      { id: 'wrong', label: '1번 틀림' },
      { id: 'locked', label: '3번 틀림 · 10분 기다림' },
      { id: 'one', label: '엄마만 확인' },
      { id: 'full', label: '다시 보내기 다 씀' },
      { id: 'done', label: '두 분 확인 완료' },
    ],
    note: "부모님이 읽어 준 숫자 6자리를 자녀가 넣음(칸을 누르면 견본 번호가 들어감). '본인확인 완료' 대신 '문자 수신 확인 완료'. 한 분만 완료면 [다음]을 쓸 수 없음. 다시 보내기는 하루 3번.",
    render({ v }) {
      const st = {
        '': ['empty', 'empty'], wrong: ['wrong', 'empty'], locked: ['locked', 'empty'],
        one: ['done', 'empty'], full: ['done', 'full'], done: ['done', 'done'],
      }[v] || ['empty', 'empty'];
      const tapTo = (i) => (i === 0 ? (st[1] === 'done' ? '42/done' : '42/one') : st[0] === 'done' ? '42/done' : '');
      const block = (p, s, i) => {
        let box;
        if (s === 'done') box = ui.otp(CODE);
        else if (s === 'locked') box = ui.otp('', { error: true });
        else if (s === 'wrong') box = `<button style="display:block;width:100%" data-go="${tapTo(i)}" aria-label="${p.call} 확인번호 다시 넣기">${ui.otp('715209', { error: true })}</button>`;
        else if (tapTo(i)) box = `<button style="display:block;width:100%" data-go="${tapTo(i)}" aria-label="${p.call} 확인번호 6자리 넣기">${ui.otp('')}</button>`;
        else box = ui.otp('');
        let line = '';
        if (s === 'done') line = `<div class="row-flex mt-12 t-primary" style="font:700 20px/1.4 var(--font-sans);gap:8px">${icon('checkCircle')}<span>문자 수신 확인 완료</span></div>`;
        if (s === 'wrong') line = `<div class="mt-12">${err('번호가 달라요. 2번 더 넣을 수 있어요')}</div>`;
        if (s === 'locked') line = `<div class="mt-12">${err('3번 틀렸어요. 10분 뒤에 다시 넣을 수 있어요')}</div><div class="body-sm sub mt-8" style="padding-left:30px"><span class="num" data-countdown="598">9:58</span> 남음</div>`;
        const resend = s === 'done' ? ''
          : s === 'full' ? `<div class="mt-12">${smallBtn('다시 보내기', 'disabled')}<p class="body-sm sub" style="margin:8px 0 0">오늘은 더 보낼 수 없어요. 내일 다시 해 주세요</p></div>`
            : `<div class="row-flex mt-12">${smallBtn('다시 보내기', `data-toast="${p.call} 휴대폰으로 확인 문자를 다시 보냈어요"${s === 'locked' ? ' disabled' : ''}`)}<span class="body-sm sub">오늘 2번 남음</span></div>`;
        return `<div class="card">
          <div class="row-flex" style="justify-content:space-between;margin-bottom:12px"><span class="title-3">${p.call}</span><span class="body-sm sub num">${mask(p.phone)}</span></div>
          ${box}${line}${resend}
        </div>`;
      };
      const ready = v === 'done';
      const note = ready ? '' : st[0] === 'done' ? '아빠 번호를 아직 확인하지 못했어요' : '두 분 모두 확인되면 다음으로 갈 수 있어요';
      return `<div class="scr">${head('확인번호 넣기', { back: '40/filled' })}
        <div class="scr-body">
          ${ui.steps(2, 4)}
          ${ui.headline('부모님 휴대폰에 온 숫자 6자리를 받아서 넣어 주세요', '부모님께 전화로 여쭤보고 넣으면 돼요')}
          <div class="stack mt-16">${block(P.mom, st[0], 0)}${block(P.dad, st[1], 1)}</div>
          <p class="body-sm muted mt-16" style="padding:0 4px">문자를 받을 수 있는 번호인지만 확인해요</p>
        </div>
        ${ui.cta(ui.btn('다음', { go: '43', disabled: !ready }), note)}
      </div>`;
    },
    mount(root) { countdown(root); },
  });

  /* ───────── 43 두 분 정보 준비 ───────── */
  App.define('43', {
    variants: [
      { id: '', label: '기본(이름만 추천)' },
      { id: 'filled', label: '다 고름' },
      { id: 'missing', label: '빠진 곳 있음' },
      { id: 'badname', label: '맞지 않는 이름' },
    ],
    note: "걸음 빠르기는 '보통보다 빠르게 · 보통으로 · 천천히 쉬엄쉬엄' 생활 표현만(상 · 중 · 하 글자 없음). 병 · 아픈 곳 · 몸 상태 칸 없음. 지역은 고르지 않아도 됨. 7일 안에 부모님이 시작하지 않으면 저절로 지워짐.",
    render({ v }) {
      const filled = v === 'filled' || v === 'badname' || v === 'missing';
      const name = v === 'badname' ? '솔바람♥부부네집' : NAMES[0];
      const member = (p, i) => {
        const age = filled ? (i === 0 ? '50대 후반' : '60대 초반') : '';
        const pace = filled && !(v === 'missing' && i === 1) ? (i === 0 ? PACES[2] : PACES[1]) : '';
        return `<div class="card" data-member>
          <div class="title-2">${p.call}</div>
          <div class="label sub mt-16">나이대</div>
          <div class="mt-8">${chips(AGES, age, { style: 'display:grid;grid-template-columns:repeat(3,1fr)', chipStyle: 'padding:0 4px;justify-content:center' })}</div>
          <div class="label sub mt-24">걸음 빠르기</div>
          <div class="choices mt-8">${PACES.map((t) => ui.choice(t, '', t === pace)).join('')}</div>
          ${v === 'missing' && i === 1 ? `<div class="mt-8">${err('아빠 걸음 빠르기를 골라 주세요')}</div>` : ''}
        </div>`;
      };
      return `<div class="scr">${head('두 분 정보 준비', { back: '42/done' })}
        <div class="scr-body">
          ${ui.steps(3, 4)}
          ${ui.headline('부모님이 다시 넣지 않게 미리 준비해 드려요', '부모님이 앱을 처음 여실 때 그대로 보여요')}
          <div class="card mt-16">
            <div class="field">
              <label for="couple">부부 이름</label>
              <div class="input-box${v === 'badname' ? ' error' : ''}"><input id="couple" type="text" maxlength="12" value="${name}" data-couple${v === 'badname' ? ' aria-invalid="true"' : ''}></div>
              ${v === 'badname' ? err('한글 · 영어 · 숫자로 10자까지 쓸 수 있어요') : help('10자 이하 · 한글 · 영어 · 숫자')}
            </div>
            <div class="mt-12">${smallBtn(`${icon('refresh')}<span>다른 이름 추천</span>`, 'data-rename', 'tonal')}</div>
          </div>
          <div class="stack mt-12">${member(P.mom, 0)}${member(P.dad, 1)}</div>
          <div class="section-title">추천 지역 <span class="body-sm sub" style="font-weight:400">고르지 않아도 돼요</span></div>
          ${chips(REGIONS, filled ? '서울 북부' : '')}
          <div class="banner neutral mt-24">${icon('clock')}<div class="b-main">부모님이 7일 안에 시작하지 않으시면 넣은 정보는 저절로 지워져요</div></div>
        </div>
        ${ui.cta(v === 'filled' ? ui.btn('준비 끝', { go: '44' }) : ui.btn('준비 끝', { attrs: 'data-done' }))}
      </div>`;
    },
    mount(root, { v }) {
      if (v === 'missing') { const e = root.querySelector('.f-error'); if (e) e.scrollIntoView({ block: 'center' }); }
      let k = 0;
      const inp = root.querySelector('[data-couple]');
      /* 준비 끝: 이름 규칙 · 두 분 나이대 · 걸음 빠르기를 모두 골랐는지 봄 */
      const done = root.querySelector('[data-done]');
      if (done) done.addEventListener('click', () => {
        const name = inp.value.trim();
        const nameOk = /^[가-힣A-Za-z0-9 ]+$/.test(name) && name.replace(/ /g, '').length <= 10 && name.length > 0;
        const cards = [...root.querySelectorAll('[data-member]')];
        const allPicked = cards.every((c) => c.querySelector('.chip.on') && c.querySelector('.choice.on'));
        if (nameOk && allPicked) return App.go('44');
        if (!nameOk) return App.toast('부부 이름은 한글 · 영어 · 숫자로 10자까지 쓸 수 있어요', { icon: 'alert' });
        if (v !== 'missing') return App.go('43/missing');
        App.toast('빠진 곳을 골라 주세요', { icon: 'alert' });
      });
      root.querySelector('[data-rename]').addEventListener('click', () => { k = (k + 1) % NAMES.length; inp.value = NAMES[k]; });
    },
  });

  /* ───────── 44 시작 문자 결과 ───────── */
  App.define('44', {
    variants: [
      { id: '', label: '엄마 보냄 · 아빠 받지 못함' },
      { id: 'allok', label: '두 분 모두 보냄' },
      { id: 'allfail', label: '문자 보내는 곳 멈춤' },
    ],
    note: "실패를 '발송 완료'로 보이지 않음. [다시 보내기]하면 새 시작번호가 가고 앞 번호는 쓸 수 없음. 대리가입 끝 화면이라 [뒤로] 없음.",
    render({ v }) {
      const ok = v === 'allok' ? [true, true] : v === 'allfail' ? [false, false] : [true, false];
      const row = (p, good, i) => `<div class="row" data-res="${i}" style="flex-wrap:wrap">
          <span class="row-main"><span class="row-title" style="display:block">${p.call}</span><span class="row-sub num" style="display:block">${mask(p.phone)}</span></span>
          <span class="row-right" data-state>${good ? ui.badge('발송 완료', 'primary', 'check') : ui.badge('받지 못한 번호', 'danger', 'alert')}</span>
          ${good ? '' : `<div style="width:100%;padding-top:10px">${smallBtn(`${icon('refresh')}<span>다시 보내기</span>`, `data-resend="${i}"`)}</div>`}
        </div>`;
      const any = ok.some(Boolean);
      return `<div class="scr">${head('시작 문자 결과')}
        <div class="scr-body">
          ${ui.steps(4, 4)}
          ${ui.headline(any ? '부모님께 시작 문자를 보냈어요' : '시작 문자가 아직 가지 않았어요', any ? '두 분 각자 휴대폰으로 갔어요' : '잠시 뒤에 다시 보내 주세요')}
          ${v === 'allfail' ? `<div class="mt-16">${ui.banner({ tone: 'warn', icon: 'alert', text: '문자 보내는 곳이 잠시 멈췄어요. 다시 보내기를 눌러 주세요' })}</div>` : ''}
          <div class="list mt-16">${row(P.mom, ok[0], 0)}${row(P.dad, ok[1], 1)}</div>
          <p class="body-sm sub mt-8" style="padding:0 4px">다시 보내면 새 시작번호가 가고, 앞 번호는 쓸 수 없어요</p>
          <div class="card soft mt-24">
            <div class="row-flex" style="align-items:flex-start"><span class="ibox primary" style="background:var(--surface)">${icon('smartphone')}</span><div class="flex1"><div class="title-3">이제 부모님 차례예요</div><p class="card-text">문자 속 링크로 앱을 깔고 시작하시면 돼요</p></div></div>
            <div class="row-flex mt-16" style="align-items:flex-start"><span class="ibox primary" style="background:var(--surface)">${icon('heart')}</span><div class="flex1"><div class="title-3">응원을 보내려면</div><p class="card-text">부모님께 연결 요청을 해 주세요. 안내 문자를 따로 보내 드려요</p></div></div>
          </div>
        </div>
        ${ui.cta(ui.btn('연결 요청하러 가기', { go: '45/first' }))}
      </div>`;
    },
    mount(root, { v }) {
      root.querySelectorAll('[data-resend]').forEach((b) => b.addEventListener('click', () => {
        const r = b.closest('[data-res]');
        if (v === 'allfail') { App.toast('아직 보내지 못했어요. 잠시 뒤에 다시 눌러 주세요', { icon: 'alert' }); return; }
        r.querySelector('[data-state]').innerHTML = ui.badge('발송 완료', 'primary', 'check');
        b.parentElement.remove();
        App.toast('새 시작번호를 보냈어요');
      }));
    },
  });

  /* ───────── 45 부모님 연결 요청(자녀 [처음으로]) ───────── */
  App.define('45', {
    variants: [
      { id: '', label: '엄마 연결됨 · 아빠 아직' },
      { id: 'first', label: '처음(요청 전)' },
      { id: 'declined', label: '아빠 연결되지 않았어요' },
      { id: 'both', label: '두 분 모두 연결됨' },
    ],
    note: "부모님별 상태 3가지: '연결됨' · '연결되지 않았어요'(다시 요청 가능) · '아직 고르지 않으셨어요'. 연결 전에는 응원 · 부모님 정보에 들어갈 수 없음. 같은 분께 두 번 요청하면 한 건으로 모임.",
    render({ v }) {
      const state = {
        '': { mom: 'on', dad: 'wait' }, first: { mom: 'new', dad: 'new' },
        declined: { mom: 'on', dad: 'no' }, both: { mom: 'on', dad: 'on' },
      }[v] || { mom: 'on', dad: 'wait' };
      const parent = (p, s) => {
        if (s === 'on') return `<div class="choice" style="cursor:default"><span class="dot-ok">${icon('check')}</span><span class="c-main">${p.call}<span class="c-sub">연결됨</span></span></div>`;
        const sub = s === 'wait' ? '요청을 보냈어요 · 아직 고르지 않으셨어요' : s === 'no' ? '연결되지 않았어요 · 다시 요청할 수 있어요' : '아직 요청 전이에요';
        return ui.choice(p.call, sub, s === 'new' || s === 'no', { multi: true, attrs: `data-parent="${p.call}"` });
      };
      const anyOn = Object.values(state).includes('on');
      const canAsk = Object.values(state).some((s) => s !== 'on');
      const primary = canAsk ? ui.btn('연결 요청 보내기', { attrs: 'data-ask' }) : ui.btn('응원 보내기', { go: '46/both', icon: 'heart' });
      const second = canAsk && anyOn ? ui.btn('응원 보내기', { kind: 'secondary', go: v === 'both' ? '46/both' : '46', icon: 'heart' }) : '';
      return `<div class="scr">${head('부모님 연결 요청', { back: '44' })}
        <div class="scr-body">
          ${ui.headline('부모님과 연결하면 나들이 응원을 보낼 수 있어요', '부모님이 앱에서 각자 고르세요')}
          <div class="section-title">연결할 부모님</div>
          <div class="choices">${parent(P.mom, state.mom)}${parent(P.dad, state.dad)}</div>
          ${canAsk ? '' : `<p class="body-sm sub mt-8" style="padding:0 4px">두 분 모두 연결됐어요</p>`}
          ${canAsk ? `<div class="section-title">나를 알려 드려요</div>
          <div class="card">
            <div class="field"><label for="myName">내 이름</label><div class="input-box"><input id="myName" type="text" value="${P.me.name}"></div></div>
            <div class="label sub mt-16">호칭</div>
            <div class="mt-8">${chips(['딸', '아들', '직접 쓰기'], P.me.call, { attrs: 'data-callgroup' })}${customCall('myCall', '호칭 직접 쓰기')}</div>
          </div>
          <p class="body-sm muted mt-12" style="padding:0 4px">같은 분께 다시 보내도 요청은 하나로 모여요</p>` : ''}
          ${anyOn ? `<div class="list mt-24">${ui.row({ icon: 'unlink', title: '부모님 휴대폰 연결 끊기', sub: '휴대폰을 잃어버리셨을 때', go: '50' })}</div>` : ''}
        </div>
        ${ui.cta(primary + second)}
      </div>`;
    },
    mount(root) {
      bindCustomCall(root);
      const ask = root.querySelector('[data-ask]');
      if (!ask) return;
      ask.addEventListener('click', () => {
        const picked = [...root.querySelectorAll('[data-parent].on')].map((c) => c.dataset.parent);
        if (!picked.length) { App.toast('요청할 분을 골라 주세요', { icon: 'info' }); return; }
        App.toast(`${picked.join(' · ')}께 요청을 보냈어요. 고르시면 문자로 알려 드려요`);
      });
    },
  });

  /* ───────── 46 응원 보내기 ───────── */
  App.define('46', {
    variants: [
      { id: '', label: '엄마만 연결(2개 남음)' },
      { id: 'both', label: '두 분 모두 연결' },
      { id: 'write', label: '직접 한 줄 쓰기' },
      { id: 'full', label: '응원 가득 참' },
      { id: 'none', label: '연결된 분 없음' },
    ],
    note: '연결을 수락한 분께만 보냄. 부모님이 보이는 항목을 모두 꺼도 응원 보내기는 됨. 돈 · 선물 칸 없음. 부모님이 어디 계신지 · 쉬는 중인지 · 걸음은 이 화면에 없음.',
    render({ v }) {
      if (v === 'none') {
        return `<div class="scr white">${head('응원 보내기', { back: '45', home: true })}
          <div class="scr-body">${ui.result({ icon: 'users', title: '아직 연결된 부모님이 없어요', text: '부모님이 연결 요청을 고르시면 응원을 보낼 수 있어요' })}</div>
          ${ui.cta(ui.btn('연결 요청하러 가기', { go: '45/first' }))}</div>`;
      }
      const both = v === 'both';
      const full = v === 'full';
      const write = v === 'write';
      const left = full ? 0 : 2;
      const to = both
        ? `<div class="choices">${ui.choice(P.mom.call, '연결됨', true, { multi: true })}${ui.choice(P.dad.call, '연결됨', true, { multi: true })}</div>`
        : `<div class="list">
            <div class="row"><span class="dot-ok">${icon('check')}</span><span class="row-main"><span class="row-title" style="display:block">${P.mom.call}</span><span class="row-sub" style="display:block">보낼 수 있어요</span></span></div>
            <div class="row"><span class="dot-no">${icon('clock')}</span><span class="row-main"><span class="row-title" style="display:block">${P.dad.call}</span><span class="row-sub" style="display:block">아직 연결 전이에요</span></span><span class="row-right"><button class="link-btn" data-go="45">연결 요청하기</button></span></div>
          </div>`;
      const typed = '엄마 아빠, 쉬엄쉬엄 즐겁게 다녀오세요';
      const pick = full ? '' : write ? '__write' : CHEERS[0];
      return `<div class="scr">${head('응원 보내기', { back: '45', home: true })}
        <div class="scr-body">
          ${ui.headline('다음 나들이에서 쉴 때 열려요', '보낸 응원은 그때 부모님 휴대폰에 떠요')}
          <div class="section-title">받는 분</div>
          ${to}
          <div class="section-title">응원 고르기</div>
          <div class="choices" data-cheers>
            ${CHEERS.map((t) => ui.choice(t, '', t === pick)).join('')}
            ${ui.choice('직접 한 줄 쓰기', '', write, { attrs: 'data-write' })}
          </div>
          <div class="field mt-12" data-writebox style="display:${write ? 'flex' : 'none'}">
            <label for="cheerLine">내가 쓰는 한 줄</label>
            <div class="input-box"><textarea id="cheerLine" maxlength="40" placeholder="예: 천천히 다녀오세요" data-line>${write ? typed : ''}</textarea></div>
            <div class="f-help" style="text-align:right"><span class="num" data-count>${write ? typed.length : 0}</span> / 40자</div>
          </div>
          <div class="card flat mt-24">${ui.kv([['보내는 사람', P.me.call], ['남은 응원', full ? '0개' : `${left}개`]])}</div>
          ${full ? `<div class="mt-12">${ui.banner({ tone: 'warn', icon: 'info', text: '다음 나들이에 열릴 응원이 가득 찼어요. 나들이가 끝나면 다시 보낼 수 있어요' })}</div>`
            : `<p class="body-sm sub mt-8" style="padding:0 4px">이번 나들이에 열릴 응원 ${left}개 더 보낼 수 있어요</p>`}
        </div>
        ${ui.cta(ui.btn('보내기', { go: '47', icon: 'send', disabled: full }))}
      </div>`;
    },
    mount(root) {
      const box = root.querySelector('[data-writebox]');
      const group = root.querySelector('[data-cheers]');
      if (!box || !group) return;
      group.addEventListener('click', () => setTimeout(() => {
        const on = group.querySelector('[data-write]').classList.contains('on');
        box.style.display = on ? 'flex' : 'none';
      }));
      const line = root.querySelector('[data-line]');
      const count = root.querySelector('[data-count]');
      line.addEventListener('input', () => { count.textContent = line.value.length; });
    },
  });

  /* ───────── 47 응원 저장 완료 ───────── */
  App.define('47', {
    variants: [{ id: '', label: '기본' }],
    note: '완료 화면이라 [뒤로] 없음. [처음으로]는 45. 응원은 다음 나들이의 쉼 때 부모님 휴대폰에서 열림.',
    render() {
      return `<div class="scr white">${head('응원 저장 완료', { home: true })}
        <div class="scr-body">
          <div class="photo mt-8" role="img" aria-label="숲길 벤치" style="aspect-ratio:4/3;background-image:url('${App.img('bench')}')"></div>
          <div class="result" style="padding-top:24px">
            <div class="r-icon" style="width:64px;height:64px;border-radius:22px;margin-bottom:16px">${icon('heart')}</div>
            <h1>응원을 담았어요</h1>
            <p>다음 나들이에서 쉴 때 열려요</p>
          </div>
          <div class="card flat mt-24">${ui.kv([['받는 분', P.mom.call], ['보낸 사람', P.me.call], ['남은 응원', '1개']])}</div>
        </div>
        ${ui.cta(ui.btn('응원 하나 더 보내기', { go: '46' }))}
      </div>`;
    },
  });

  /* ───────── 48 링크 만료 ───────── */
  App.define('48', {
    variants: [
      { id: '', label: '기본' },
      { id: 'sent', label: '새 링크 보냄' },
    ],
    note: '링크는 72시간만 열림. 부모님 이름 · 상태 등 아무 정보도 보이지 않음. 이동 단추 없이 [새 링크를 문자로 받기]만.',
    render({ v }) {
      if (v === 'sent') {
        return `<div class="scr white">${head('링크 기한 지남')}
          <div class="scr-body">${ui.result({ icon: 'message', title: '새 링크를 문자로 보냈어요', text: '문자 속 새 링크를 눌러 주세요' })}</div>
          ${ui.cta(ui.btn('문자가 오지 않았어요', { kind: 'secondary', toast: '새 링크를 한 번 더 보냈어요' }))}</div>`;
      }
      return `<div class="scr white">${head('링크 기한 지남')}
        <div class="scr-body">${ui.result({ icon: 'clock', tone: 'warn', title: '링크 기한(72시간)이 지났어요', text: '새 링크를 문자로 보내 드릴게요' })}</div>
        ${ui.cta(ui.btn('새 링크를 문자로 받기', { go: '48/sent' }))}
      </div>`;
    },
  });

  /* ───────── 49 내 번호 확인 ───────── */
  App.define('49', {
    variants: [
      { id: '', label: '번호 넣기 전' },
      { id: 'sent', label: '확인번호 받음' },
      { id: 'wrong', label: '1번 틀림' },
      { id: 'locked', label: '3번 틀림 · 10분 기다림' },
      { id: 'mismatch', label: '처음 번호와 다름' },
    ],
    note: '처음 연 휴대폰과 다른 휴대폰에서 링크를 열면 자녀 번호를 확인함. 확인되면 원래 가려던 화면(45 또는 46)으로. 이동 단추 없음.',
    render({ v }) {
      const sent = v && v !== 'mismatch';
      const phone = v === 'mismatch' ? '010-5555-1212' : v ? P.me.phone : '';
      let otp;
      if (!sent) otp = `<div style="opacity:.5">${ui.otp('')}</div>${help('확인번호를 받으면 넣을 수 있어요')}`;
      else if (v === 'wrong') otp = `<button style="display:block;width:100%" data-go="49/sent" aria-label="확인번호 다시 넣기">${ui.otp('715209', { error: true })}</button>${err('번호가 달라요. 2번 더 넣을 수 있어요')}`;
      else if (v === 'locked') otp = `${ui.otp('', { error: true })}${err('3번 틀렸어요. 10분 뒤에 다시 넣을 수 있어요')}<div class="body-sm sub" style="padding-left:30px"><span class="num" data-countdown="598">9:58</span> 남음</div>`;
      else otp = ui.otp(CODE);
      return `<div class="scr">${head('내 번호 확인')}
        <div class="scr-body">
          ${ui.headline('처음 연 휴대폰과 달라요', '내 휴대폰 번호를 확인할게요')}
          <div class="card mt-16">
            ${phoneField('myPhone', '내 휴대폰 번호', phone, { error: v === 'mismatch' ? '처음 링크를 받은 번호와 달라요. 그 번호를 넣어 주세요' : '' })}
            <div class="mt-12">${sent ? smallBtn('확인번호 다시 받기', `data-toast="확인번호를 문자로 다시 보냈어요"${v === 'locked' ? ' disabled' : ''}`) : smallBtn('확인번호 받기', v === 'mismatch' ? 'disabled' : 'data-go="49/sent" data-toast="확인번호를 문자로 보냈어요"')}</div>
          </div>
          <div class="card mt-12">
            <div class="field"><span class="f-label">확인번호 6자리</span>${otp}</div>
          </div>
          <p class="body-sm muted mt-16" style="padding:0 4px">확인되면 보려던 화면으로 바로 가요</p>
        </div>
        ${ui.cta(ui.btn('확인', { go: '45', disabled: !(v === 'sent') }))}
      </div>`;
    },
    mount(root) { bindPhones(root); countdown(root); },
  });

  /* ───────── 50 부모님 휴대폰 연결 끊기 ───────── */
  App.define('50', {
    variants: [
      { id: '', label: '엄마 연결됨 · 아빠 연결 전' },
      { id: 'both', label: '두 분 모두 연결됨' },
      { id: 'confirm', label: '확인 창' },
      { id: 'done', label: '끊은 뒤' },
      { id: 'none', label: '끊을 연결 없음' },
    ],
    note: '연결을 수락받은 부모님 휴대폰만 끊을 수 있음. 확인 창을 거쳐 1분 안에 끊김. 새 휴대폰은 앱에서 시작번호로 다시 연결.',
    render({ v }) {
      if (v === 'confirm') {
        return ui.dialog('50', `<h2>엄마 휴대폰 연결을 끊을까요?</h2><p>1분 안에 그 휴대폰에서 쉬엄쉬엄이 보이지 않아요</p>
          <div class="stack">${ui.btn('연결 끊기', { kind: 'danger', go: '50/done' })}${ui.btn('그만두기', { kind: 'secondary', go: '50' })}</div>`);
      }
      if (v === 'done' || v === 'none') {
        const done = v === 'done';
        return `<div class="scr white">${head('휴대폰 연결 끊기', { back: '45', home: true })}
          <div class="scr-body">${ui.result(done
            ? { icon: 'checkCircle', title: '엄마 휴대폰 연결을 끊었어요', text: '새 휴대폰은 앱을 깔고 시작번호로 다시 연결하시면 돼요' }
            : { icon: 'unlink', tone: 'warn', title: '끊을 수 있는 연결이 없어요', text: '연결을 수락하신 부모님 휴대폰만 끊을 수 있어요' })}</div>
          ${ui.cta(ui.btn('처음으로', { go: '45', kind: done ? 'primary' : 'secondary' }))}</div>`;
      }
      const both = v === 'both';
      return `<div class="scr">${head('휴대폰 연결 끊기', { back: '45', home: true })}
        <div class="scr-body">
          ${ui.headline('어느 분 휴대폰을 끊을까요?', '잃어버린 휴대폰을 골라 주세요')}
          <div class="choices mt-16">
            ${ui.choice(`${P.mom.call}(연결됨)`, '', true)}
            ${both ? ui.choice(`${P.dad.call}(연결됨)`, '', false) : `<div class="choice" style="cursor:default;color:var(--ink-sub)"><span class="ibox sm">${icon('lock')}</span><span class="c-main" style="font-weight:500">${P.dad.call}는 연결 전이라 끊을 수 없어요</span></div>`}
          </div>
          <div class="banner info mt-24">${icon('info')}<div class="b-main">끊으면 잃어버린 휴대폰에서 쉬엄쉬엄이 보이지 않아요. 새 휴대폰은 시작번호로 다시 연결해요</div></div>
        </div>
        ${ui.cta(ui.btn('연결 끊기', { kind: 'danger', go: '50/confirm', icon: 'unlink' }))}
      </div>`;
    },
  });
})();
