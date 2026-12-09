/* 내 정보 묶음: 34 내 정보 · 35 전화로 요청하기 · 36 탈퇴하기 · 37 배우자 휴대폰 연결 끊기 (데브-프론트) */
(function () {
  const { ui, data } = App;
  const PEOPLE = {
    mom: { call: '엄마', age: '60대 초반', pace: '천천히 쉬엄쉬엄', spouse: '아빠' },
    dad: { call: '아빠', age: '60대 중반', pace: '보통보다 빠르게', spouse: '엄마' },
  };
  const SUPPORT = '1588-0000';
  const KEEP = '위치 기록은 나들이가 끝난 뒤 90일 두어요. 추억 지도로 남기기를 고르면 1년이에요';

  /* ───────── 34 내 정보 ───────── */
  App.define('34', {
    variants: [
      { id: '', label: '기본(엄마 휴대폰)' },
      { id: 'dad', label: '아빠 휴대폰' },
      { id: 'noloc', label: '위치 동의 안 함' },
    ],
    note: '본인 것만 보임(배우자 정보 · 걸음 빠르기는 안 보임). 보유 기간 문구는 약관 · 위치 동의 화면과 같은 글. 위치 동의를 그만둔 뒤에도 코스 보기 · 추억 보기는 그대로.',
    render({ v }) {
      const p = v === 'dad' ? PEOPLE.dad : PEOPLE.mom;
      const agrees = ['개인정보 이용 · 12월 1일', '걸음 빠르기 정보 이용 · 12월 1일'];
      if (v !== 'noloc') agrees.push('위치 이용 · 12월 13일');
      return `<div class="scr">${ui.topbar({ title: '내 정보' })}
        <div class="scr-body">
          <div class="card">
            <div class="row-flex"><span class="ibox primary lg">${icon('user')}</span><h1 class="title-1" style="margin:0">${p.call} · ${p.age}</h1></div>
            <div class="mt-12">${ui.kv([['걸음 빠르기', p.pace], ['이 휴대폰', '연결됨 · 12월 1일부터']])}</div>
          </div>

          <div class="section-title">동의한 것</div>
          <div class="card">
            ${ui.bullets(agrees)}
            ${v === 'noloc' ? `<p class="body-sm sub" style="margin:12px 0 0">위치 이용은 동의하지 않으셨어요. 코스 보기 · 추억 보기는 그대로 쓸 수 있어요</p>` : ''}
            <div class="card flat tight mt-16 row-flex" style="align-items:flex-start">${icon('clock', 't-primary')}<span class="body-sm">${KEEP}</span></div>
          </div>

          <div class="list mt-24">
            ${ui.row({ icon: 'eye', tone: 'primary', title: '자녀에게 보이는 것', go: '10' })}
            ${ui.row({ icon: 'unlink', title: '배우자 휴대폰 연결 끊기', sub: '휴대폰을 잃어버렸을 때', go: '37' })}
            ${ui.row({ icon: 'phone', title: '전화로 요청하기', sub: '내 정보 고치기 · 지우기 · 위치 동의 그만하기', go: '35' })}
          </div>

          <div class="center mt-32">${ui.btn('탈퇴하기', { kind: 'danger-text', block: false, go: '36' })}</div>
        </div></div>`;
    },
  });

  /* ───────── 35 전화로 요청하기(아래 창) ───────── */
  const REQ = [
    ['fix', '내 정보 고치기'],
    ['erase', '내 정보 지우기'],
    ['stop', '내 정보 쓰지 않게 하기', '처리정지'],
    ['trackdel', '내 위치 기록 지우기'],
    ['locstop', '위치 동의 그만하기'],
    ['locrec', '내 위치를 쓰고 준 기록 보기'],
    ['mapoff', '추억 지도 끄기', "'추억 지도로 남기기'를 골랐을 때"],
    ['optoff', '선택 동의 끄기'],
  ];
  App.define('35', {
    variants: [
      { id: '', label: '기본(고르기 전)' },
      { id: 'picked', label: '항목 고름' },
      { id: 'received', label: '전화 건 뒤 요청 받음' },
    ],
    note: '[전화 걸기]를 누르면 휴대폰 기본 전화로 고객 센터에 걸리고, 같은 때 요청이 접수됨. 처리 결과는 알림으로. 위치 동의를 앱 안에서 바로 끄는 단추는 두지 않음(U-5 기본안).',
    render({ v }) {
      if (v === 'received') {
        return ui.sheet('34', `${ui.result({ icon: 'checkCircle', title: '요청을 받았어요', text: '10일 안에 처리해 드려요.<br>처리 결과는 알림으로 알려 드려요' })}
          <div class="card flat tight mt-24 row-flex">${icon('phone', 't-primary')}<span class="body-sm">고객 센터 ${SUPPORT}</span></div>
          <div class="mt-24">${ui.btn('닫기', { go: '34' })}</div>`);
      }
      const picked = v === 'picked' ? 'trackdel' : '';
      return ui.sheet('34', `<h2>무엇을 요청할까요?</h2><p class="sheet-text">하나를 고르고 전화를 걸어 주세요</p>
        <div class="choices">${REQ.map(([k, t, s]) => ui.choice(t, s || '', k === picked, { attrs: `data-req="${k}"` })).join('')}</div>
        <div class="mt-24">${ui.banner({ tone: 'neutral', icon: 'clock', text: '10일 안에 처리해 드려요' })}</div>
        <div class="mt-16 stack">
          ${picked ? '' : `<p class="body-sm sub center" data-req-help style="margin:0">요청할 일을 하나 골라 주세요</p>`}
          ${ui.btn('전화 걸기', { icon: 'phone', disabled: !picked, attrs: 'data-call' })}
          ${ui.btn('닫기', { kind: 'ghost', back: true })}
        </div>`);
    },
    mount(root) {
      const call = root.querySelector('[data-call]');
      if (!call) return;
      root.querySelectorAll('[data-req]').forEach((c) => c.addEventListener('click', () => {
        call.disabled = false;
        const help = root.querySelector('[data-req-help]');
        if (help) help.remove();
      }));
      call.addEventListener('click', () => {
        App.toast(`휴대폰 전화로 ${SUPPORT}에 걸어요`);
        location.hash = '#/35/received';
      });
    },
  });

  /* ───────── 36 탈퇴하기 ───────── */
  App.define('36', {
    variants: [
      { id: '', label: '기본' },
      { id: 'confirm', label: '한 번 더 묻는 확인 창' },
      { id: 'busy', label: '탈퇴하는 중' },
    ],
    note: '채운 단추는 [되돌아가기]. [탈퇴할게요]는 빨강 글자 테두리. 한 번 더 물은 뒤 탈퇴하면 휴대폰 안 위치 대기열 · 받아 둔 길 정보를 지우고 01 앱 소개로.',
    render({ v }) {
      if (v === 'confirm') {
        return ui.dialog('36', `<h2>한 번 더 여쭤봐요. 탈퇴할까요?</h2><p>내 위치 기록과 내 정보가 지워지고, 되살릴 수 없어요</p>
          <div class="stack">${ui.btn('탈퇴하기', { kind: 'danger', attrs: 'data-leave' })}${ui.btn('아니요', { kind: 'secondary', go: '36' })}</div>`);
      }
      if (v === 'busy') {
        return ui.dialog('36', `<div class="center"><span class="ibox lg" style="margin:0 auto 14px">${icon('clock')}</span></div>
          <h2 class="center">탈퇴하는 중이에요</h2><p class="center" style="margin-bottom:4px">잠시만 기다려 주세요</p>`);
      }
      return `<div class="scr">${ui.topbar({ title: '탈퇴하기' })}
        <div class="scr-body">
          ${ui.headline('정말 그만두시겠어요?', '탈퇴하면 아래처럼 돼요')}
          <div class="section-title">남는 것</div>
          <div class="card">${ui.bullets(["함께 쓴 후기 · 사진(쓴 사람은 '탈퇴한 분'으로 보여요)"], 'check')}</div>
          <div class="section-title">지우는 것</div>
          <div class="card">${ui.bullets(['내 위치 기록 · 내 정보', '이 휴대폰에 받아 둔 길 정보'], 'trash', 'x')}</div>
        </div>
        ${ui.cta(ui.btn('되돌아가기', { back: true }) + ui.btn('탈퇴할게요', { kind: 'danger-text', go: '36/confirm', attrs: 'style="box-shadow:inset 0 0 0 1.5px var(--danger)"' }))}
      </div>`;
    },
    mount(root, { v }) {
      const b = root.querySelector('[data-leave]');
      if (!b) return;
      b.addEventListener('click', () => {
        location.hash = '#/36/busy';
        setTimeout(() => { if (location.hash === '#/36/busy') { App.hist = []; location.hash = '#/01'; } }, 900);
      });
    },
  });

  /* ───────── 37 배우자 휴대폰 연결 끊기 ───────── */
  App.define('37', {
    variants: [
      { id: '', label: '기본' },
      { id: 'confirm', label: '확인 창' },
      { id: 'busy', label: '끊는 중' },
      { id: 'done', label: '끊었어요' },
      { id: 'already', label: '이미 끊어 둔 상태' },
    ],
    note: '잃어버린 휴대폰은 1분 안에 쉬엄쉬엄이 보이지 않음. 걷는 중이었다면 그 휴대폰 위치 기록이 멈춤. 새 휴대폰은 자녀가 보낸 시작번호로 다시 연결(02).',
    render({ v }) {
      const sp = data.me.spouse;
      if (v === 'confirm') {
        return ui.dialog('37', `<h2>${sp} 휴대폰 연결을 끊을까요?</h2><p>끊은 뒤에는 새 휴대폰으로 다시 연결해야 해요</p>
          <div class="stack">${ui.btn('연결 끊기', { kind: 'danger', attrs: 'data-cut' })}${ui.btn('아니요', { kind: 'secondary', go: '37' })}</div>`);
      }
      if (v === 'busy') {
        return ui.dialog('37', `<div class="center"><span class="ibox lg" style="margin:0 auto 14px">${icon('clock')}</span></div>
          <h2 class="center">연결을 끊는 중이에요</h2><p class="center" style="margin-bottom:4px">잠시만 기다려 주세요</p>`);
      }
      if (v === 'done' || v === 'already') {
        const done = v === 'done';
        return `<div class="scr">${ui.topbar({ title: '휴대폰 연결 끊기' })}
          <div class="scr-body">
            ${ui.result({ icon: done ? 'checkCircle' : 'unlink', tone: done ? '' : 'warn', title: done ? '끊었어요' : '이미 연결을 끊어 두었어요', text: done ? `1분 안에 ${sp} 휴대폰에서 쉬엄쉬엄이 보이지 않아요` : `${sp} 휴대폰은 지금 연결되어 있지 않아요` })}
            <div class="card mt-24 row-flex" style="align-items:flex-start"><span class="ibox primary sm">${icon('smartphone')}</span><span class="body">새 휴대폰은 자녀분께 시작번호를 다시 받아 연결해요</span></div>
          </div>
          ${ui.cta(ui.btn('메인으로', { go: '07' }) + ui.btn('내 정보로', { kind: 'secondary', go: '34' }))}
        </div>`;
      }
      return `<div class="scr">${ui.topbar({ title: '휴대폰 연결 끊기' })}
        <div class="scr-body">
          ${ui.headline(`${sp} 휴대폰을 잃어버리셨나요?`)}
          <div class="card mt-16">${ui.bullets([
            '끊으면 잃어버린 휴대폰에서 쉬엄쉬엄이 보이지 않아요(1분 안)',
            '걷는 중이었다면 그 휴대폰의 위치 기록도 멈춰요',
            '새 휴대폰은 자녀분께 시작번호를 다시 받아 연결해요',
          ], 'info')}</div>
          <p class="body-sm sub mt-16" style="padding:0 4px">지금 쓰시는 이 휴대폰은 그대로예요</p>
        </div>
        ${ui.cta(ui.btn('연결 끊기', { icon: 'unlink', go: '37/confirm' }))}
      </div>`;
    },
    mount(root) {
      const b = root.querySelector('[data-cut]');
      if (!b) return;
      b.addEventListener('click', () => {
        location.hash = '#/37/busy';
        setTimeout(() => { if (location.hash === '#/37/busy') location.hash = '#/37/done'; }, 900);
      });
    },
  });
})();
