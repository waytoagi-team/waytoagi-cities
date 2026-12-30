/* 各语言页面使用相同的亮色、暗色和键盘操作。 */
(function () {
  'use strict';
  const $ = (sel, parent = document) => parent.querySelector(sel);
  const $$ = sel => Array.from(document.querySelectorAll(sel));
  const root = document.documentElement;
  const lang = root.lang.slice(0,2);
  const preference = $('.language');
  const [day, night, more, less] = {
    zh: ['切到白天','切到夜晚','更多','收起'], en: ['Light mode','Dark mode','More','Close'],
    ja: ['ライトモード','ダークモード','メニュー','閉じる'], ko: ['라이트 모드','다크 모드','더보기','닫기']
  }[lang];
  const button = $('[data-sky-toggle]');
  function refreshSky() {
    const dark = root.dataset.sky === 'night';
    button.setAttribute('aria-label', dark ? day : night);
    button.title = button.getAttribute('aria-label');
    $('meta[name="theme-color"]').content = dark ? '#000000' : '#ffffff';
  }
  button.hidden = false;
  refreshSky();
  button.addEventListener('click', () => {
    root.dataset.sky = root.dataset.sky === 'night' ? 'day' : 'night';
    try { localStorage.setItem('waytoagi-cities-sky', root.dataset.sky); } catch (_) {}
    refreshSky();
  });

  const menu = $('.menu'), nav = $('.nav');
  menu.hidden = false;
  function openMenu(on) {
    if (nav.classList.contains('open') === on) return;
    if (on) preference.open=false;
    nav.classList.toggle('open', on);
    menu.setAttribute('aria-expanded', String(on));
    menu.textContent = on ? less : more;
    menu.setAttribute('aria-label', on ? less : more);
  }
  menu.addEventListener('click', () => openMenu(!nav.classList.contains('open')));
  document.addEventListener('click', ev => {
    if (!menu.contains(ev.target)) openMenu(false);
    if (!preference.contains(ev.target)) preference.open=false;
  });
  // WebKit 点击按钮后可能仍把焦点留在正文。
  document.addEventListener('keydown', ev => {
    if (ev.key === 'Escape' && preference.open) {
      ev.preventDefault(); preference.open=false; $('summary',preference).focus();
    }
    if (ev.key === 'Escape' && nav.classList.contains('open')) {
      ev.preventDefault(); openMenu(false); menu.focus();
    }
  });
  preference.addEventListener('focusout', ev => {
    if (ev.relatedTarget && !preference.contains(ev.relatedTarget)) preference.open=false;
  });
  nav.addEventListener('focusout', ev => {
    if (ev.relatedTarget && !nav.contains(ev.relatedTarget)) openMenu(false);
  });
  menu.addEventListener('keydown', ev => {
    if (ev.key === 'Tab' && !ev.shiftKey && nav.classList.contains('open')) {
      ev.preventDefault(); $('#more-panel a').focus();
    }
  });
  $('#more-panel').addEventListener('keydown', ev => {
    if (ev.key!=='Tab' || !nav.classList.contains('open')) return;
    const links=$$('#more-panel a').filter(a=>a.offsetWidth);
    if (ev.shiftKey && ev.target===links[0]) {
      ev.preventDefault(); openMenu(false); menu.focus();
    } else if (!ev.shiftKey && ev.target===links.at(-1)) {
      ev.preventDefault(); openMenu(false); menu.focus();
    }
  });
  const compact = matchMedia('(max-width: 1000px)');
  if (compact.addEventListener) compact.addEventListener('change', () => openMenu(false));

  const current = () => {
    if (!document.querySelector('.view-home')) return;
    const hash = location.hash;
    const section = hash==='#venues' || hash==='#edition' ? 'edition' :
      hash==='#history' || hash.startsWith('#round-') ? 'history' : '';
    $$('#top-links a').forEach(link=>{
      if (link.dataset.page===section) link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    });
  };
  current();
  window.addEventListener('hashchange',current);
})();

/* 外文目录和中文站共用排序数据，切换筛选不请求网络。 */
(function () {
  'use strict';
  const params = new URLSearchParams(location.search);
  const normalize = s => (s || '').normalize('NFKC').toLowerCase().replace(/[\s'’./\-·]+/g,'');
  for (const box of document.querySelectorAll('[data-search-list]')) {
    const key = box.dataset.searchList;
    const input = box.querySelector('input[type=search]');
    const latest = box.querySelector('[data-latest]');
    const buttons = Array.from(box.querySelectorAll('[data-option]'));
    const list = box.querySelector('[data-items]');
    const rows = Array.from(list.children, el => ({el, match:normalize(el.dataset.terms)}));
    let scope = buttons.find(b=>b.dataset.option===params.get(key))?.dataset.option || '';
    let recent = false;
    input.value = (params.get('q') || '').slice(0,48);
    if (latest) latest.checked=params.get('recent')==='1';
    function apply() {
      const text=normalize(input.value);
      if (recent !== (scope==='current')) {
        recent=!recent;
        const order = recent ? [...rows].sort((a,b)=>Number(a.el.dataset.recent)-Number(b.el.dataset.recent)) : rows;
        list.append(...order.map(row=>row.el));
      }
      let count=0;
      for (const {el,match} of rows) {
        const item=el.dataset;
        const skip=scope==='current' || latest?.checked ? item.active!=='1' : false;
        const wrong=scope && scope!=='current' && (key==='scope' ? item.role : item[key])!==scope;
        const term=key==='year' && /^\d{1,2}$/.test(text) ? el.id==='round-'+Number(text) : match.includes(text);
        el.hidden=skip || !!wrong || !term;
        if (!el.hidden) count++;
      }
      buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.option===scope)));
      box.querySelector('[data-total]').textContent=String(count);
      box.querySelector('[data-none]').hidden=!!count;
      box.querySelector('[data-reset]').hidden=!(scope || text || latest?.checked);
      if (!/^https?:$/.test(location.protocol)) return;
      const url=new URL(location.href);
      const values={q:input.value.trim(),[key]:scope,recent:latest?.checked?'1':''};
      for (const [name,v] of Object.entries(values)) {
        if (!v || /@|(?:\d[+\s-]*){9}|[?:/]/.test(v)) url.searchParams.delete(name);
        else url.searchParams.set(name,v);
      }
      if (url.href !== location.href) {
        try { history.replaceState(history.state,'',url); } catch (_) {}
      }
    }
    for (const b of buttons) b.addEventListener('click',()=>{scope=b.dataset.option;apply();});
    input.addEventListener('input',apply);
    latest?.addEventListener('change',apply);
    box.querySelector('[data-reset]').addEventListener('click',()=>{
      input.value='';scope='';
      if (latest) latest.checked=false;
      apply();input.focus();
    });
    box.querySelector('.intl-tools').hidden=false;
    apply();
  }
  function reveal() {
    let id;
    try { id=decodeURIComponent(location.hash.slice(1)); } catch (_) { return; }
    const el=document.getElementById(id);
    if (el?.matches('details')) {
      if (el.hidden) el.closest('[data-search-list]')?.querySelector('[data-reset]').click();
      el.open=true;
      el.scrollIntoView({block:'start'});
    } else if (el?.matches('input[type=search]')) el.focus();
  }
  const dated = document.querySelectorAll('[data-through]');
  if (dated.length) {
    const expire = () => {
      const today = new Date(Date.now() + 8*3600000).toISOString().slice(0,10);
      for (const row of dated) row.hidden = today > row.dataset.through;
    };
    expire();
    window.addEventListener('pageshow',expire);
    setInterval(expire,60000);
  }
  window.addEventListener('hashchange',reveal);
  reveal();
})();
