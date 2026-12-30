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
