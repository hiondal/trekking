/* 보는 틀: 왼쪽 화면 목록 · 오른쪽 설명 · 상태 바꾸기 */
(function () {
  const list = document.getElementById('navList');
  const nav = document.querySelector('.nav');
  list.innerHTML = App.groups.map((g) => {
    const items = App.catalog.filter((c) => c.group === g.id);
    return `<div class="nav-group"><h3><span>${g.name}</span><span class="who">${g.who === 'child' ? '자녀 문자 링크' : '부모님 앱'}</span></h3>${items
      .map((c) => `<button class="nav-item${App.defs[c.id] ? '' : ' todo'}" data-id="${c.id}"><span class="n">${c.id}</span><span>${c.name}</span></button>`)
      .join('')}</div>`;
  }).join('');
  list.addEventListener('click', (e) => {
    const b = e.target.closest('.nav-item');
    if (!b) return;
    App.hist = [];
    location.hash = '#/' + b.dataset.id;
    nav.classList.remove('open');
  });
  document.querySelector('[data-nav-open]').addEventListener('click', () => nav.classList.add('open'));
  document.querySelector('[data-nav-close]').addEventListener('click', () => nav.classList.remove('open'));
  document.getElementById('resetBtn').addEventListener('click', () => App.reset());

  document.addEventListener('app:render', (e) => {
    const { id, v, def, meta } = e.detail;
    list.querySelectorAll('.nav-item').forEach((b) => b.classList.toggle('on', b.dataset.id === id));
    const on = list.querySelector('.nav-item.on');
    if (on) on.scrollIntoView({ block: 'nearest' });
    const group = meta && App.groups.find((g) => g.id === meta.group);
    const device = (def && def.device) || (group && group.who === 'child' ? '자녀 휴대폰 · 문자 링크 화면' : '부모님 휴대폰 · 같이걷길 앱');
    document.getElementById('deviceLabel').textContent = device;
    document.getElementById('infoNum').textContent = id;
    document.getElementById('infoName').textContent = meta ? meta.name : '';
    document.getElementById('infoStories').textContent = meta ? meta.stories : '';
    const vs = (def && def.variants) || [];
    document.getElementById('infoVariants').innerHTML = vs.length
      ? `<div class="variants-title">상태</div><div class="variants">${vs.map((x) => `<a href="#/${id}${x.id ? '/' + x.id : ''}" class="${(x.id || '') === v ? 'on' : ''}">${x.label}</a>`).join('')}</div>`
      : '';
    document.getElementById('infoNote').textContent = (def && def.note) || '';
    document.title = `${id} ${meta ? meta.name : ''} · 같이걷길 v2`;
  });

  if (!location.hash) location.hash = '#/01';
  App.render();
})();
