/* 처음 한 번 · 연결 요청 묶음: 01 앱 소개 · 02 휴대폰 연결 · 03 개인정보 동의 · 04 내 정보 확인 ·
   05 간편 핀 만들기 · 06 간편 핀 입력 · 09 자녀 연결 요청 · 10 자녀에게 보이는 것
   흐름: 01 → 02 → 03 → 04 → 05 → 07(메인), 다음 실행 06 → 07, 09 수락 → 10 → 07 / 09 거절 → 07 + "거절했어요"
   01 ~ 06 머리줄에는 [메인] 없음(아직 메인에 갈 수 없음) */
(function () {
  const { ui, data } = App;
  const ME = data.me;
  const CHILD = '딸(이은솔)';
  const TEST_CODE = '482913'; // 시험용 시작번호(문자 자동 채움 값)

  /* ───────── 이 묶음 도우미 ───────── */
  /* [뒤로]: 앞 화면 기록이 있으면 그대로 뒤로, 없으면(목록에서 바로 열면) 흐름상 앞 화면으로 */
  const backBtn = (prev) => App.hist.length
    ? `<button class="tb-btn" data-back aria-label="뒤로">${icon('back')}<span>뒤로</span></button>`
    : `<button class="tb-btn" data-go="${prev}" aria-label="뒤로">${icon('back')}<span>뒤로</span></button>`;
  const bar = (title, prev, o = {}) => ui.topbar({ title, home: false, left: prev ? backBtn(prev) : '', white: o.white });
  const errLine = (t, o = {}) => `<p class="f-error" data-err ${o.hidden ? 'hidden' : ''} role="alert" style="margin:0;display:${o.hidden ? 'none' : 'flex'};gap:6px;align-items:flex-start;font:600 18px/1.45 var(--font-sans);color:var(--danger)">${icon('alert')}<span>${t}</span></p>`;
  /* 바꾼 상태를 기록 없이 다시 그림(같은 화면 안 상태 바꾸기) */
  const swap = (hash) => { App._skipPush = true; location.hash = '#/' + hash; };
  /* 메인으로 들어가며 잠깐 알림 */
  const toMain = (msg) => { App.hist = []; location.hash = '#/07'; if (msg) setTimeout(() => App.toast(msg), 60); };

  /* ───────── 01 앱 소개 ───────── */
  const SLIDES = [
    { img: 'bench', title: '쉼터가 길에<br>미리 들어 있어요', text: '누구도 먼저 쉬자고<br>말하지 않아도 돼요' },
    { img: 'couple', title: '두 분이 각자 휴대폰으로<br>같은 길을 걸어요', text: '쉴 곳 알림도 두 분께<br>똑같이 떠요' },
    { img: 'hands', title: '함께 걸은 날이<br>추억으로 남아요', text: '걸은 길 · 사진 · 한 줄 이야기를<br>둘이 같이 봐요' },
  ];
  App.define('01', {
    variants: [
      { id: '', label: '1장 쉼터' },
      { id: '2', label: '2장 같은 길' },
      { id: '3', label: '3장 추억' },
    ],
    note: '처음 한 번만 보임(다음 실행부터 안 보임). [건너뛰기]는 어느 장에서든 02로. 의료 안내 한 줄은 3장 모두 고정. 그림을 옆으로 밀어도 넘어감.',
    render({ v }) {
      const i = v === '3' ? 2 : v === '2' ? 1 : 0;
      const s = SLIDES[i];
      const skip = `<button class="tb-btn" data-go="02" data-intro-done style="color:var(--ink-sub)"><span>건너뛰기</span></button>`;
      const left = i > 0 ? `<button class="tb-btn" data-go="01${i === 1 ? '' : '/2'}" aria-label="앞 장">${icon('back')}<span>앞 장</span></button>` : '';
      const next = i < 2 ? ui.btn('다음', { go: `01/${i + 2}` }) : ui.btn('시작하기', { go: '02', attrs: 'data-intro-done' });
      return `<div class="scr white">
        ${ui.topbar({ white: true, left, right: skip })}
        <div class="scr-body" style="display:flex;flex-direction:column">
          <div class="intro-img" data-swipe role="img" aria-label="소개 그림 ${i + 1}" style="background-image:url('${App.img(s.img)}');margin:4px 0 0;border-radius:var(--radius-lg);aspect-ratio:1 / 0.86;flex:none;touch-action:pan-y"></div>
          <div class="center" style="padding:28px 4px 0">
            <h1 class="title-1" style="margin:0">${s.title}</h1>
            <p class="body sub" style="margin:10px 0 0">${s.text}</p>
          </div>
          <div class="spacer" style="min-height:20px"></div>
          <div class="dots" aria-label="3장 중 ${i + 1}장째">${[0, 1, 2].map((k) => `<i class="${k === i ? 'on' : ''}"></i>`).join('')}</div>
        </div>
        ${ui.cta(`<div style="padding:4px 0 6px">${ui.legal()}</div>${next}`)}
      </div>`;
    },
    mount(root, { v }) {
      root.querySelectorAll('[data-intro-done]').forEach((b) => b.addEventListener('click', () => { App.state.introSeen = true; App.save(); }));
      const img = root.querySelector('[data-swipe]');
      let x0 = null;
      img.addEventListener('pointerdown', (e) => { x0 = e.clientX; });
      img.addEventListener('pointerup', (e) => {
        if (x0 == null) return;
        const dx = e.clientX - x0; x0 = null;
        const i = v === '3' ? 2 : v === '2' ? 1 : 0;
        if (dx < -40) App.go(i < 2 ? `01/${i + 2}` : '02');
        else if (dx > 40 && i > 0) App.go(i === 1 ? '01' : '01/2');
      });
    },
  });

  /* ───────── 02 휴대폰 연결 ───────── */
  App.define('02', {
    variants: [
      { id: '', label: '기본(빈 칸)' },
      { id: 'autofill', label: '문자 숫자 자동 채움' },
      { id: 'wrong', label: '틀림(4번 더)' },
      { id: 'locked', label: '5번 틀림 · 10분 잠김' },
      { id: 'expired', label: '만료 · 이미 사용' },
      { id: 'cut', label: '끊긴 휴대폰' },
      { id: 'resend', label: '다시 받고 싶어요(아래 창)' },
    ],
    note: `시험용 시작번호 ${TEST_CODE}. 기본 상태에서 잠시 뒤 문자 숫자가 저절로 채워짐. 다른 번호를 넣으면 '틀림', 5번째에 10분 잠김. 연결되면 03으로, 앞에 연결된 휴대폰은 끊김.`,
    render({ v }) {
      if (v === 'resend') {
        return ui.sheet('02', `<h2>시작번호를 다시 받고 싶어요</h2>
          <p class="sheet-text">시작번호는 자녀분이 다시 보내 줄 수 있어요. 자녀분께 '쉬엄쉬엄 시작번호를 다시 보내 줘'라고 말해 주세요</p>
          ${ui.legal('시작번호는 정해진 기간이 지나거나 한 번 쓰면 다시 쓸 수 없어요')}
          <div class="mt-24 stack">${ui.btn('전화로 문의하기', { kind: 'secondary', icon: 'phone', toast: '고객 센터로 전화를 걸어요' })}${ui.btn('닫기', { kind: 'ghost', go: '02' })}</div>`);
      }
      const locked = v === 'locked';
      const expired = v === 'expired';
      const val = v === 'autofill' ? TEST_CODE : v === 'wrong' ? '482931' : '';
      let top = '';
      if (locked) top = ui.banner({ tone: 'warn', icon: 'clock', title: '10분 동안 쉬어 가요', text: '오후 3:20에 다시 넣을 수 있어요' });
      if (expired) top = `<div class="banner warn" role="alert">${icon('alert')}<div class="b-main"><div class="b-title">자녀분께 시작번호를 다시 받아 주세요</div><div class="b-text">시작번호는 정해진 기간이 지나거나 한 번 쓰면 다시 쓸 수 없어요</div></div></div>`;
      if (v === 'cut') top = ui.banner({ tone: 'info', icon: 'unlink', title: '이 휴대폰은 연결이 끊겼어요', text: '새 시작번호로 다시 연결해 주세요' });
      const help = v === 'wrong'
        ? errLine('문자에 적힌 번호를 다시 확인해 주세요. 4번 더 넣을 수 있어요')
        : locked
          ? `<p class="f-help" style="display:flex;gap:6px;align-items:center">${icon('lock')}<span>지금은 넣을 수 없어요</span></p>`
          : expired ? ''
          : v === 'autofill'
            ? `<p class="f-help t-primary" style="display:flex;gap:6px;align-items:center;font-weight:600">${icon('checkCircle')}<span>문자에서 시작번호를 채웠어요</span></p>`
            : `<p class="f-help" data-help>문자가 오면 저절로 채워져요</p>${errLine('', { hidden: true })}`;
      const cta = expired
        ? ui.cta(ui.btn('전화로 문의하기', { icon: 'phone', toast: '고객 센터로 전화를 걸어요' }) + ui.btn('처음 화면으로', { kind: 'ghost', go: '01' }))
        : ui.cta(ui.btn('연결하기', { attrs: 'data-connect', disabled: locked }) + `<button class="link-btn" data-go="02/resend" style="align-self:center;color:var(--ink-sub)">시작번호를 다시 받고 싶어요</button>`);
      return `<div class="scr">
        ${bar('휴대폰 연결', '01')}
        <div class="scr-body">
          ${ui.headline('자녀분이 보낸 문자 속<br>시작번호를 넣어 주세요')}
          ${top ? `<div class="mt-16">${top}</div>` : ''}
          <div class="stack-lg mt-24">
            <div class="field"><label for="phoneNo">내 휴대폰 번호</label>
              <div class="input-box">${icon('smartphone')}<input id="phoneNo" type="tel" inputmode="numeric" autocomplete="tel" value="010-1234-5678" ${locked || expired ? 'disabled' : ''}></div>
            </div>
            <div class="field"><label for="startCode">시작번호 6자리</label>
              <div data-otp style="position:relative;${locked || expired ? 'opacity:.45' : ''}">
                ${locked || expired ? ui.otp('').replace('class="on"', 'class=""') : ui.otp(val, { error: v === 'wrong' })}
                <input id="startCode" data-code type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" value="${val}" aria-label="시작번호 6자리"
                  style="position:absolute;inset:0;width:100%;height:100%;opacity:0;font-size:24px;border:0" ${locked || expired ? 'disabled' : ''}>
              </div>
              ${help}
            </div>
          </div>
        </div>
        ${cta}
      </div>`;
    },
    mount(root, { v }) {
      const input = root.querySelector('[data-code]');
      const btn = root.querySelector('[data-connect]');
      if (!input || !btn) return;
      const wrap = root.querySelector('[data-otp]');
      const draw = (err) => {
        const val = input.value.replace(/\D/g, '').slice(0, 6);
        input.value = val;
        wrap.querySelector('.otp').outerHTML = ui.otp(val, { error: err });
      };
      const err = root.querySelector('[data-err]');
      const showErr = (t) => { if (err) { err.querySelector('span').textContent = t; err.style.display = 'flex'; } };
      input.addEventListener('input', () => { draw(false); if (err) err.style.display = 'none'; });
      let tries = v === 'wrong' ? 1 : 0;
      btn.addEventListener('click', () => {
        const val = input.value;
        if (val.length < 6) { showErr('시작번호 6자리를 모두 넣어 주세요'); input.focus(); return; }
        if (val === TEST_CODE) { App.go('03'); return; }
        tries += 1;
        if (tries >= 5) { swap('02/locked'); return; }
        if (v === '' || v === 'cut') { draw(true); showErr(`문자에 적힌 번호를 다시 확인해 주세요. ${5 - tries}번 더 넣을 수 있어요`); }
        else { draw(true); const e = root.querySelector('[data-err] span'); if (e) e.textContent = `문자에 적힌 번호를 다시 확인해 주세요. ${5 - tries}번 더 넣을 수 있어요`; }
      });
      /* 문자 자동 채움 흉내: 기본 상태에서 잠시 뒤 숫자가 하나씩 채워짐 */
      if (v === '') {
        const t = setTimeout(() => {
          if (!document.body.contains(input) || input.value) return;
          let k = 0;
          const iv = setInterval(() => {
            if (!document.body.contains(input)) { clearInterval(iv); return; }
            input.value = TEST_CODE.slice(0, ++k); draw(false);
            if (k >= 6) {
              clearInterval(iv);
              const h = root.querySelector('[data-help]');
              if (h) { h.innerHTML = `${icon('checkCircle')}<span>문자에서 시작번호를 채웠어요</span>`; h.style.cssText = 'display:flex;gap:6px;align-items:center;font-weight:600;color:var(--primary)'; }
            }
          }, 90);
        }, 1600);
        window.addEventListener('hashchange', () => clearTimeout(t), { once: true });
      }
    },
  });

  /* ───────── 03 개인정보 동의 ───────── */
  const consentCard = (on, o = {}) => `
    <div class="card" style="padding:8px;${o.error ? 'box-shadow:inset 0 0 0 2.5px var(--danger)' : ''}">
      <button class="choice${on ? ' on' : ''}" data-consent aria-pressed="${on ? 'true' : 'false'}" style="box-shadow:none;background:transparent">
        <span class="check">${icon('check')}</span>
        <span class="c-main">${o.title}<span class="c-sub">${o.sub}</span></span>
      </button>
      ${o.more || ''}
    </div>`;
  const toggleConsent = (root) => {
    const c = root.querySelector('[data-consent]');
    c.addEventListener('click', () => {
      const on = !c.classList.contains('on');
      c.classList.toggle('on', on); c.setAttribute('aria-pressed', on ? 'true' : 'false');
      if (on) { const e = root.querySelector('[data-err]'); if (e) e.style.display = 'none'; c.closest('.card').style.boxShadow = ''; }
    });
    return c;
  };
  App.define('03', {
    variants: [
      { id: '', label: '기본(체크 안 함)' },
      { id: 'checked', label: '체크함' },
      { id: 'detail', label: '[자세히] 펼침' },
      { id: 'need', label: '체크 없이 누름' },
      { id: 'decline', label: '동의하지 않을게요(확인 창)' },
    ],
    note: '위치 동의는 여기서 받지 않음(함께 걷기 시작 직전 18). 동의하지 않으면 자녀가 넣은 임시 정보를 바로 지우고, 자녀에게는 "아직 시작하지 않으셨어요"만 감. 뒤로 가도 휴대폰 연결은 남음.',
    render({ v }) {
      if (v === 'decline') {
        return ui.dialog('03', `<h2>자녀분이 넣은 정보는<br>바로 지워요</h2>
          <p>동의하지 않으면 쉬엄쉬엄을 쓸 수 없어서 처음 화면으로 돌아가요. 자녀분께는 '아직 시작하지 않으셨어요'만 알려요</p>
          <div class="stack">${ui.btn('지우고 처음으로', { kind: 'danger', attrs: 'data-wipe' })}${ui.btn('다시 생각해 볼게요', { kind: 'ghost', go: '03' })}</div>`);
      }
      const on = v === 'checked';
      const more = `<details ${v === 'detail' ? 'open' : ''} style="padding:0 18px 8px 60px">
          <summary class="link-btn" style="list-style:none;cursor:pointer;color:var(--ink-sub)">자세히 ${icon('chevronDown')}</summary>
          <div class="mt-8">${ui.kv([['쓰는 곳', '두 분 걸음에 맞는 길 고르기 · 자녀분과 연결'], ['넣어 둔 정보', '이름 · 휴대폰 번호 · 연령대 · 걸음 빠르기'], ['보관', '탈퇴할 때까지']])}</div>
        </details>`;
      return `<div class="scr">
        ${bar('개인정보 동의', '02')}
        <div class="scr-body">
          ${ui.steps(1, 2)}
          <div class="mt-16">${ui.headline('쉬엄쉬엄을 쓰려면<br>이것만 동의해 주세요')}</div>
          <div class="mt-24">${consentCard(on, { title: '개인정보 이용에 동의해요(꼭)', sub: '이름 · 휴대폰 번호 · 연령대 · 걸음 빠르기 · 보관: 탈퇴할 때까지', more, error: v === 'need' })}</div>
          <div class="mt-12">${errLine('쉬엄쉬엄을 쓰려면 꼭 필요해요. 두 분께 맞는 길을 고르는 데만 써요', { hidden: v !== 'need' })}</div>
          <div class="card flat tight row-flex mt-16" style="align-items:flex-start"><span class="ibox sm primary">${icon('pin')}</span><p class="body-sm sub" style="margin:8px 0 0">위치 동의는 걷기를 시작할 때 따로 여쭤봐요</p></div>
        </div>
        ${ui.cta(ui.btn('동의하고 다음', { attrs: 'data-next' }) + ui.btn('동의하지 않을게요', { kind: 'ghost', go: '03/decline' }))}
      </div>`;
    },
    mount(root, { v }) {
      const wipe = root.querySelector('[data-wipe]');
      if (wipe) {
        wipe.addEventListener('click', () => {
          App.state.introSeen = false; App.save();
          App.hist = []; location.hash = '#/01';
          setTimeout(() => App.toast('넣어 둔 정보를 지웠어요'), 60);
        });
        return;
      }
      const c = toggleConsent(root);
      root.querySelector('[data-next]').addEventListener('click', () => {
        if (c.classList.contains('on')) { App.go('04'); return; }
        root.querySelector('[data-err]').style.display = 'flex';
        c.closest('.card').style.boxShadow = 'inset 0 0 0 2.5px var(--danger)';
      });
    },
  });

  /* ───────── 04 내 정보 확인 ───────── */
  const PACES = [['보통보다 빠르게', '오르막도 쉬지 않고 가는 편'], ['보통으로', '한 시간쯤 걸으면 한 번 쉬는 편'], ['천천히 쉬엄쉬엄', '자주 쉬며 천천히 가는 편']];
  const AGES = ['50대 초반', '50대 후반', '60대 초반', '60대 후반'];
  App.define('04', {
    variants: [
      { id: '', label: '기본(그림대로)' },
      { id: 'edit', label: '고칠게요(고칠 것만)' },
      { id: 'nameerr', label: '부부 이름 규칙 안내' },
      { id: 'need', label: '체크 없이 [맞아요]' },
    ],
    note: '걸음 빠르기 동의는 개인정보 동의와 따로 받음(꼭). 배우자의 걸음 빠르기 · 나이대는 보이지 않고 고칠 수 없음. 병 · 아픈 곳을 적는 칸 없음. \'상 · 중 · 하\' 글자 쓰지 않음.',
    render({ v }) {
      if (v === 'edit' || v === 'nameerr') {
        const nameErr = v === 'nameerr';
        return `<div class="scr">
          ${bar('내 정보 고치기', '04')}
          <div class="scr-body">
            ${ui.steps(2, 2)}
            <div class="mt-16">${ui.headline('고칠 것만 바꿔 주세요', '바꾸지 않은 것은 그대로 둬요')}</div>
            <div class="stack-lg mt-24">
              <div class="field"><label for="coupleName">부부 이름</label>
                <div class="input-box${nameErr ? ' error' : ''}"><input id="coupleName" data-name type="text" value="${nameErr ? '솔바람과 산들바람 부부' : ME.couple}" maxlength="20"></div>
                ${nameErr ? errLine('부부 이름은 10자 이하로 적어 주세요') : ''}
                <p class="f-help">10자 이하, 한글 · 영어 · 숫자로 적어 주세요</p>
              </div>
              <div class="field"><span class="f-label">나이대</span>
                <div class="chips">${AGES.map((a) => `<button class="chip${a === '60대 초반' ? ' on' : ''}" data-chip>${a}</button>`).join('')}</div>
              </div>
              <div class="field"><span class="f-label">걸음 빠르기</span>
                <div class="choices">${PACES.map(([t, s]) => ui.choice(t, s, t === '천천히 쉬엄쉬엄')).join('')}</div>
              </div>
            </div>
          </div>
          ${ui.cta(ui.btn('고친 대로 저장', { attrs: 'data-save' }) + ui.btn('그대로 둘게요', { kind: 'ghost', go: '04' }))}
        </div>`;
      }
      const need = v === 'need';
      return `<div class="scr">
        ${bar('내 정보 확인', '03')}
        <div class="scr-body">
          ${ui.steps(2, 2)}
          <div class="mt-16">${ui.headline('자녀분이 이렇게 준비했어요<br>맞나요?')}</div>
          <div class="card mt-24" style="padding:8px 20px">${ui.kv([['부부 이름', ME.couple], ['나이대', '60대 초반'], ['걸음 빠르기', '천천히 쉬엄쉬엄']])}</div>
          <p class="body-sm muted" style="margin:10px 4px 0">${ME.spouse} 정보는 ${ME.spouse} 휴대폰에서 따로 확인해요</p>
          <div class="mt-24">${consentCard(false, { title: '걸음 빠르기 정보로 길을 고르는 데 동의해요(꼭)', sub: '두 분 걸음에 맞춘 길을 고를 때만 써요', error: need })}</div>
          <div class="mt-12">${errLine('두 분 걸음에 맞춘 길을 고르려면 꼭 필요해요', { hidden: !need })}</div>
        </div>
        ${ui.cta(ui.btn('맞아요', { attrs: 'data-next' }) + ui.btn('고칠게요', { kind: 'secondary', go: '04/edit' }))}
      </div>`;
    },
    mount(root, { v }) {
      const save = root.querySelector('[data-save]');
      if (save) {
        const name = root.querySelector('[data-name]');
        save.addEventListener('click', () => {
          const n = name.value.trim();
          if (!n || n.length > 10 || !/^[가-힣a-zA-Z0-9 ]+$/.test(n)) { swap('04/nameerr'); return; }
          App.go('04'); setTimeout(() => App.toast('고친 대로 저장했어요'), 60);
        });
        return;
      }
      const c = toggleConsent(root);
      root.querySelector('[data-next]').addEventListener('click', () => {
        if (c.classList.contains('on')) { App.go('05'); return; }
        root.querySelector('[data-err]').style.display = 'flex';
        c.closest('.card').style.boxShadow = 'inset 0 0 0 2.5px var(--danger)';
      });
    },
  });

  /* ───────── 05 · 06 간편 핀 공통 ───────── */
  const isWeak = (p) => /^(\d)\1{5}$/.test(p) || '0123456789'.includes(p) || '9876543210'.includes(p);
  const pinMsg = (t, tone) => `<p class="body center" data-msg role="status" style="margin:4px 0 0;min-height:31px;font-weight:600;color:var(${tone === 'error' ? '--danger' : '--ink-sub'})">${t || ''}</p>`;
  /* 글자판을 누르면 점이 차오름. onFull(pin)은 6자리 찼을 때 */
  const bindKeypad = (root, start, onFull) => {
    let pin = start || '';
    const dots = root.querySelector('[data-dots]');
    const draw = (err) => { dots.innerHTML = ui.pinDots(pin.length, { error: err }); };
    const api = { set(p, err) { pin = p; draw(err); }, get: () => pin, msg(t, tone) { const m = root.querySelector('[data-msg]'); m.textContent = t; m.style.color = `var(${tone === 'error' ? '--danger' : '--ink-sub'})`; } };
    let busy = false;
    const press = (k) => {
      if (busy) return;
      if (k === 'del') pin = pin.slice(0, -1);
      else if (k === 'clear') pin = '';
      else if (/^\d$/.test(k) && pin.length < 6) pin += k;
      draw(false);
      if (pin.length === 6) { busy = true; setTimeout(() => { busy = false; onFull(pin, api); }, 220); }
    };
    root.querySelectorAll('[data-key]').forEach((b) => b.addEventListener('click', () => press(b.dataset.key)));
    const onKey = (e) => {
      if (!document.body.contains(dots)) { document.removeEventListener('keydown', onKey); return; }
      if (/^\d$/.test(e.key)) press(e.key); else if (e.key === 'Backspace') press('del');
    };
    document.addEventListener('keydown', onKey);
    return api;
  };

  /* ───────── 05 간편 핀 만들기 ───────── */
  App.define('05', {
    variants: [
      { id: '', label: '기본(빈 자리)' },
      { id: 'typing', label: '3자리 넣는 중' },
      { id: 'again', label: '한 번 더 넣기' },
      { id: 'mismatch', label: '두 번 넣은 숫자가 달라요' },
      { id: 'weak', label: '쉬운 숫자(다른 숫자 권유)' },
    ],
    note: '6자리를 두 번 넣어 같으면 \'첫 로그인 완료\' → 07 메인. 같은 숫자 6개 · 이어진 숫자(123456 등)는 다른 숫자를 권함(가정 uiux 12.3). 컴퓨터 숫자 키도 됨.',
    render({ v }) {
      const again = v === 'again';
      const msg = again ? pinMsg('')
        : v === 'mismatch' ? pinMsg('두 번 넣은 숫자가 달라요. 처음부터 다시 넣어 주세요', 'error')
          : v === 'weak' ? pinMsg('쉬운 숫자예요. 다른 숫자를 골라 주세요', 'error') : pinMsg('');
      return `<div class="scr white">
        ${bar('간편 핀 만들기', '04', { white: true })}
        <div class="scr-body" style="display:flex;flex-direction:column">
          <div class="center">${ui.badge('거의 다 됐어요', 'primary', 'sparkle')}</div>
          <div class="center mt-16" data-head>${again
            ? `<h1 class="title-1" style="margin:0">같은 숫자를<br>한 번 더 넣어 주세요</h1>`
            : `<h1 class="title-1" style="margin:0">다음부터 쓸 숫자 6자리를<br>정해 주세요</h1>`}</div>
          <div data-dots>${ui.pinDots(v === 'typing' ? 3 : 0, { error: v === 'mismatch' })}</div>
          ${msg}
          <div class="spacer"></div>
          <p class="body-sm muted center" style="margin:8px 0 0">다음에 앱을 열 때 이 숫자만 넣으면 돼요</p>
        </div>
        ${ui.keypad()}
      </div>`;
    },
    mount(root, { v }) {
      let first = v === 'again' ? '246810' : null;
      const head = root.querySelector('[data-head]');
      bindKeypad(root, v === 'typing' ? '135' : '', (pin, k) => {
        if (!first) {
          if (isWeak(pin)) { k.set(''); k.msg('쉬운 숫자예요. 다른 숫자를 골라 주세요', 'error'); return; }
          first = pin; k.set('');
          head.innerHTML = '<h1 class="title-1" style="margin:0">같은 숫자를<br>한 번 더 넣어 주세요</h1>';
          k.msg('');
          return;
        }
        if (pin === first) {
          App.state.pinSet = true; App.state.pin = pin; App.state.introSeen = true; App.save();
          toMain('준비가 끝났어요. 두 분 길을 골라 드릴게요');
          return;
        }
        first = null; k.set(pin, true);
        k.msg('두 번 넣은 숫자가 달라요. 처음부터 다시 넣어 주세요', 'error');
        head.innerHTML = '<h1 class="title-1" style="margin:0">다음부터 쓸 숫자 6자리를<br>정해 주세요</h1>';
        setTimeout(() => k.set(''), 700);
      });
    },
  });

  /* ───────── 06 간편 핀 입력 ───────── */
  const LOCKS = { locked: ['10분', '오후 3:20'], locked10: ['30분', '오후 3:40'], locked15: ['1시간', '오후 4:10'] };
  App.define('06', {
    variants: [
      { id: '', label: '기본(빈 자리)' },
      { id: 'typing', label: '3자리 넣는 중' },
      { id: 'wrong', label: '1번 틀림(4번 더)' },
      { id: 'locked', label: '5번 틀림 · 10분 잠김' },
      { id: 'locked10', label: '누적 10번 · 30분 잠김' },
      { id: 'locked15', label: '누적 15번 · 1시간 잠김' },
    ],
    note: '다음 실행부터 보이는 화면. 05에서 정한 숫자가 맞는 숫자(정한 적 없으면 쉬운 숫자 빼고 아무 6자리). 핀 다시 정하기는 스토리에 없어 안내 글만 둠. 10 · 15번 잠김 길이(30분 · 1시간)는 가정.',
    render({ v }) {
      const lock = LOCKS[v];
      const msg = v === 'wrong' ? pinMsg('숫자가 맞지 않아요. 4번 더 넣을 수 있어요', 'error') : pinMsg('');
      return `<div class="scr white">
        ${ui.topbar({ white: true, left: '', right: '', title: '쉬엄쉬엄' })}
        <div class="scr-body" style="display:flex;flex-direction:column">
          <div class="center"><span class="badge primary">${icon('user')}${ME.couple} · ${ME.nick}</span></div>
          <h1 class="title-1 center" style="margin:16px 0 0">숫자 6자리를<br>넣어 주세요</h1>
          ${lock
            ? `<div style="opacity:.4" data-dots>${ui.pinDots(0)}</div><div class="mt-8">${ui.banner({ tone: 'warn', icon: 'clock', title: `${lock[0]} 뒤에 다시 넣을 수 있어요`, text: `${lock[1]}부터 넣을 수 있어요` })}</div>`
            : `<div data-dots>${ui.pinDots(v === 'typing' ? 3 : 0, { error: v === 'wrong' })}</div>${msg}`}
          <div class="spacer"></div>
          <p class="body-sm sub center" style="margin:12px 0 0">숫자를 잊으셨으면 자녀분께 새 시작번호를<br>받아 다시 연결해 주세요</p>
        </div>
        ${lock ? ui.keypad().replace('class="keypad"', 'class="keypad" style="opacity:.4;pointer-events:none" aria-disabled="true"') : ui.keypad()}
      </div>`;
    },
    mount(root, { v }) {
      if (LOCKS[v]) { root.querySelectorAll('[data-key]').forEach((b) => { b.disabled = true; }); return; }
      let tries = v === 'wrong' ? 1 : 0;
      bindKeypad(root, v === 'typing' ? '135' : '', (pin, k) => {
        const ok = App.state.pin ? pin === App.state.pin : !isWeak(pin);
        if (ok) { toMain(); return; }
        tries += 1;
        if (tries >= 5) { swap('06/locked'); return; }
        k.set(pin, true);
        k.msg(`숫자가 맞지 않아요. ${5 - tries}번 더 넣을 수 있어요`, 'error');
        setTimeout(() => k.set(''), 700);
      });
    },
  });

  /* ───────── 09 자녀 연결 요청 ───────── */
  App.define('09', {
    variants: [{ id: '', label: '기본' }],
    note: '엄마 · 아빠가 각자 정함(한 분이 수락해도 배우자는 연결되지 않음). 수락 → 10(모두 꺼진 채). 거절 → 확인 창 없이 07 + "거절했어요", 자녀에게는 \'연결되지 않았어요\'만 감.',
    render() {
      return `<div class="scr white">
        ${ui.topbar({ title: '자녀 연결 요청', white: true })}
        <div class="scr-body">
          <div>${ui.headline(`${CHILD}이<br>연결을 요청했어요`, '12월 8일 저녁 7:12에 요청했어요')}</div>
          <div class="card flat mt-24">
            <div class="label" style="margin-bottom:12px">수락하면 자녀가 할 수 있는 것</div>
            ${ui.bullets(['응원 한 줄 보내기', '두 분이 켜 둔 것만 보기'])}
          </div>
          <div class="card flat mt-12">
            <div class="label" style="margin-bottom:12px">수락해도 보이지 않는 것</div>
            ${ui.bullets(['지금 어디 있는지', '누가 먼저 쉬자고 했는지'], 'eyeOff', 'x')}
          </div>
          <p class="body-sm muted" style="margin:16px 4px 0">이 요청은 ${ME.nick} 휴대폰에서만 정해요. ${ME.spouse}는 ${ME.spouse} 휴대폰에서 따로 정해요</p>
        </div>
        ${ui.cta(ui.btn('수락하기', { go: '10', attrs: 'data-accept' }) + ui.btn('거절하기', { kind: 'ghost', attrs: 'data-decline' }))}
      </div>`;
    },
    mount(root) {
      root.querySelector('[data-accept]').addEventListener('click', () => {
        App.state.childAccepted = true; App.state.share = { cheer: false, done: false, rests: false }; App.save();
      });
      root.querySelector('[data-decline]').addEventListener('click', () => {
        App.state.childAccepted = false; App.save();
        toMain('거절했어요');
      });
    },
  });

  /* ───────── 10 자녀에게 보이는 것 ───────── */
  const SHARE = [
    ['cheer', '응원 받기', '딸이 보낸 응원 한 줄을 받아요'],
    ['done', '나들이를 마쳤는지', '마친 날에만 알려요'],
    ['rests', '끝난 뒤 쉰 횟수', '나들이가 끝난 뒤에만 보여요'],
  ];
  App.define('10', {
    variants: [
      { id: '', label: '기본(모두 꺼짐)' },
      { id: 'cheer', label: '응원 받기만 켬' },
      { id: 'allon', label: '셋 다 켬' },
    ],
    note: '처음에는 모두 꺼짐. 바꾸면 바로 저장되고 "저장했어요". 34 내 정보에서도 들어옴. 아래 넷은 어떤 경우에도 자녀에게 보이지 않음.',
    render({ v }) {
      const saved = App.state.share || {};
      const isOn = (k) => (v === 'allon' ? true : v === 'cheer' ? k === 'cheer' : v === '' && !App.hist.length ? false : !!saved[k]);
      return `<div class="scr">
        ${ui.topbar({ title: '자녀에게 보이는 것' })}
        <div class="scr-body">
          ${ui.headline(`${CHILD}에게 보일 것을<br>골라 주세요`, '켠 것만 보여요. 바꾸면 바로 저장돼요')}
          <div class="list mt-16">${SHARE.map(([k, t, s]) => ui.switchRow(t, s, isOn(k), `data-share="${k}" data-toast="저장했어요"`)).join('')}</div>
          <div class="card flat mt-16"><div class="label" style="margin-bottom:12px">늘 보이지 않아요</div>${ui.bullets(['지금 위치와 걸은 길', '누가 쉬자고 했는지', '화장실을 찾았는지', '걸음 빠르기'], 'eyeOff', 'x')}</div>
        </div>
        ${ui.cta(ui.btn('다 됐어요', { attrs: 'data-done' }))}
      </div>`;
    },
    mount(root) {
      root.querySelectorAll('[data-share]').forEach((b) => b.addEventListener('click', () => {
        setTimeout(() => {
          App.state.share = Object.assign({}, App.state.share, { [b.dataset.share]: b.getAttribute('aria-checked') === 'true' });
          App.save();
        }, 0);
      }));
      root.querySelector('[data-done]').addEventListener('click', () => toMain());
    },
  });
})();
