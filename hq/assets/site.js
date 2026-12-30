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

/* 城市站通用交互。城市查询只在浏览器内进行。 */
(function () {
  'use strict';
  const $ = (sel, parent = document) => parent.querySelector(sel);
  const $$ = (sel, parent = document) => Array.from(parent.querySelectorAll(sel));
  const nav = $('.nav');
  const tripEntry = $('[data-trip-entry]');
  if (tripEntry) tripEntry.hash = 'city-trail';
  const searchDialog = $('#search-dialog');
  $('[data-search-open]').addEventListener('click', ev => {
    if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
    const hero = $('#hero-q');
    if (hero) {
      ev.preventDefault();
      hero.focus({preventScroll:true});
      const y = hero.getBoundingClientRect().bottom + scrollY;
      // 横屏或软键盘占用空间时，让输入框和候选项一起进入视口。
      const h = window.visualViewport?.height || innerHeight;
      window.scrollTo({top:y <= h - 20 ? 0 : Math.max(0, y - h * .45)});
      return;
    }
    if (typeof searchDialog?.showModal !== 'function') return;
    ev.preventDefault();
    searchDialog.showModal();
    $('input', searchDialog).focus();
  });
  $$('dialog').forEach(dlg => {
    dlg.addEventListener('click', ev => {
      const r = dlg.getBoundingClientRect();
      if (ev.target === dlg && (ev.clientX < r.left || ev.clientX > r.right ||
          ev.clientY < r.top || ev.clientY > r.bottom)) dlg.close();
    });
  });

  const cities = JSON.parse($('[data-city-map]').textContent);
  const normalize = s => String(s || '').normalize('NFKC').toLowerCase()
    .replace(/[\s'’·-]/g, '').replace(/(特别行政区|市)$/, '');
  cities.forEach(c => { c.terms = [c.name, c.slug, ...c.aliases].map(normalize); });
  const byName = new Map(cities.map(c => [c.name, c]));
  const matches = (city, q) => !!city && city.terms.some(s => s.includes(q));
  const selected = (city, q) => city.terms.includes(q);
  const params = new URLSearchParams(location.search);
  // 筛选可复制分享。输入疑似联系方式时只在本页筛选，不带入网址。
  function saveFilter(values) {
    if (!/^https?:$/.test(location.protocol)) return;
    const url = new URL(location.href);
    for (const [key, value] of Object.entries(values)) {
      const text = (value || '').trim().slice(0, 48);
      if (!text || /@|(?:\d[+\s-]*){9}|[?:/]/.test(text)) url.searchParams.delete(key);
      else url.searchParams.set(key,text);
    }
    if (url.href === location.href) return;
    // 部分 WebKit 版本会限制短时间内可改写历史记录的次数。
    try { history.replaceState(history.state,'',url); } catch (_) {}
  }
  const picked = normalize(params.get('city'));
  if (picked && $('[data-join-city]')) {
    const city = cities.find(c => selected(c, picked));
    if (city) {
      const hint = $('[data-join-city]');
      hint.textContent = '申请城市为' + city.name + '，请在表单中选择该城市。';
      hint.hidden = false;
    }
  }

  $$('[data-finder]').forEach(form => {
    const input = $('input', form), host = form.parentElement;
    const list = $('.suggest', host), feedback = $('.search-feedback', host);
    const path = form.dataset.root;
    let options = [], active = -1;
    const go = city => {
      location.href = path + (city.more ? 'all/index.html?q='+encodeURIComponent(city.query) : city.slug+'/index.html');
    };
    function close() {
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      active = -1;
    }
    function showMessage(msg, link) {
      feedback.replaceChildren(document.createTextNode(msg));
      feedback.hidden = !msg;
      if (link) {
        const a = document.createElement('a');
        a.href = path + 'join/index.html#signup';
        a.textContent = '登记我的城市 →';
        feedback.append(' ', a);
      }
    }
    function find(q) {
      const score = c => selected(c,q) ? 0 : c.terms.some(s => s.startsWith(q)) ? 1 : 2;
      return cities.filter(c => matches(c,q)).sort((a,b) => score(a)-score(b));
    }
    function suggest() {
      const q = normalize(input.value);
      close(); showMessage(''); list.replaceChildren();
      if (!q) return;
      const hits = find(q);
      options = hits.slice(0,7);
      if (hits.length > options.length) options.push({more:hits.length, query:input.value});
      if (!options.length) { showMessage('还没找到这座城市。', true); return; }
      options.forEach((city,i) => {
        const item = document.createElement('li'), meta = document.createElement('span');
        item.id = list.id + '-' + i;
        item.setAttribute('role','option');
        item.setAttribute('aria-selected','false');
        item.textContent = city.more ? '查看全部 ' + city.more + ' 座匹配城市' : city.name;
        meta.textContent = city.more ? '→' : city.region + (city.count ? ' · ' + city.count + ' 场' : '');
        item.append(meta);
        item.addEventListener('mousedown', ev => ev.preventDefault());
        item.addEventListener('click', () => go(city));
        list.append(item);
      });
      list.hidden = false; input.setAttribute('aria-expanded','true');
      if (input.id === 'hero-q') {
        const r = form.getBoundingClientRect(), vp = window.visualViewport;
        const above = r.top - (vp?.offsetTop || 0) - nav.offsetHeight - 12;
        const below = (vp?.height || innerHeight) + (vp?.offsetTop || 0) - r.bottom - 12;
        list.classList.toggle('up',below < list.scrollHeight && above > below);
        list.style.maxHeight = Math.min(384,Math.max(100,above,below)) + 'px';
      }
    }
    input.addEventListener('input', ev => { if (!ev.isComposing) suggest(); });
    input.addEventListener('compositionend', suggest);
    input.addEventListener('focus', suggest);
    input.addEventListener('click', () => { if (list.hidden && input.value) suggest(); });
    input.addEventListener('keydown', ev => {
      if (ev.isComposing) return;
      if (ev.key === 'Escape' && (!list.hidden || !feedback.hidden)) {
        ev.preventDefault(); close(); showMessage(''); return;
      }
      if (!['ArrowDown','ArrowUp'].includes(ev.key)) return;
      ev.preventDefault();
      if (list.hidden) suggest();
      if (list.hidden) return;
      active = active < 0 ? (ev.key === 'ArrowDown' ? 0 : options.length - 1)
        : (active + (ev.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length;
      const option = list.children[active];
      Array.from(list.children).forEach(el => el.setAttribute('aria-selected',String(el === option)));
      input.setAttribute('aria-activedescendant',option.id);
      option.scrollIntoView({block:'nearest'});
    });
    form.addEventListener('submit', ev => {
      ev.preventDefault();
      if (active >= 0 && !list.hidden) { go(options[active]); return; }
      const q = normalize(input.value);
      if (!q) { input.focus(); showMessage('请输入城市名或拼音。'); return; }
      const hits = find(q);
      if (hits.length === 1 || (hits.length && selected(hits[0], q))) { go(hits[0]); return; }
      input.focus(); suggest();
      if (hits.length > 1) showMessage('找到多个城市，请选择一座。');
    });
    document.addEventListener('pointerdown', ev => { if (!host.contains(ev.target)) close(); });
    host.addEventListener('focusout', ev => {
      if (ev.relatedTarget && !host.contains(ev.relatedTarget)) close();
    });
    if (searchDialog?.contains(host)) searchDialog.addEventListener('close', () => { close(); showMessage(''); });
  });

  function updateCounts(parent) {
    $$('[data-region-block]',parent).forEach(group => {
      const n = $$('.person:not([hidden]),.city-card:not([hidden])',group).length;
      group.hidden = !n; $('[data-count]',group).textContent = n;
    });
  }
  const directory = $('[data-city-list]');
  if (directory) {
    const q = $('[data-filter-q]'), recent = $('[data-recent-only]'), qr = $('[data-qr-only]');
    const clear = $('[data-clear]'), chips = $$('[data-filter]');
    let region = chips.find(chip => chip.dataset.filter === params.get('region'))?.dataset.filter || '';
    if (recent) recent.checked=params.get('recent')==='1';
    if (qr) qr.checked=params.get('group')==='1';
    $('.filterbar').hidden = false;
    q.value = (params.get('q') || '').slice(0,36);
    function filter() {
      const term = normalize(q.value);
      let n=0;
      $$('.city-card',directory).forEach(card => {
        card.hidden = !matches(byName.get(card.dataset.city),term)
          || !!region && region !== card.dataset.region
          || !!recent?.checked && card.dataset.latest !== '1'
          || !!qr?.checked && card.dataset.group !== '1';
        if (!card.hidden) n++;
      });
      chips.forEach(el => el.setAttribute('aria-pressed',String(el.dataset.filter === region)));
      updateCounts(directory);
      $('[data-found]').textContent = n + ' 座城市';
      $('[data-empty]').hidden = !!n;
      saveFilter({q:q.value,region,recent:recent?.checked?'1':'',group:qr?.checked?'1':''});
      clear.hidden = !region && !term && !recent?.checked && !qr?.checked;
    }
    q.addEventListener('input',filter);
    [recent,qr].forEach(el => el?.addEventListener('change',filter));
    chips.forEach(el => el.addEventListener('click', () => { region=el.dataset.filter; filter(); }));
    clear.addEventListener('click', () => {
      region=''; q.value=''; if (recent) recent.checked=false; if(qr) qr.checked=false;
      filter(); q.focus();
    });
    filter();
  }
  $$('[data-quick]').forEach(input => {
    input.hidden = false;
    const id = input.dataset.quick;
    const parent = $('[data-results="'+id+'"]'), empty = $('[data-no-match="'+id+'"]');
    const filters = $$('[data-roster]',parent), count = $('[data-roster-result]',parent);
    const items = $$('[data-where]',parent).map(item => ({
      item, city:byName.get(item.dataset.where),
      term:normalize(item.dataset.names || $$('.cr-city span,.cr-names',item).map(x=>x.textContent).join(' '))
    }));
    const list = $('.honor',parent);
    const order = list && $('[data-roster-order]');
    const defaultOrder = order?.textContent;
    // 只在切换“本期”时移动原有卡片，输入搜索词只更新显隐。
    const recent = list && items.slice().sort((a,b) => +a.item.dataset.recent - +b.item.dataset.recent);
    let scope='all';
    function select(next) {
      if (list && (scope==='current') !== (next==='current')) {
        list.append(...(next==='current' ? recent : items).map(row => row.item));
        if (order) order.textContent=next==='current'
          ? '本期按活动日期从近到远排列，同场沿用公开署名顺序。' : defaultOrder;
      }
      scope=next;
      apply();
    }
    function apply() {
      let n=0;
      const q=normalize(input.value);
      items.forEach(({item,city,term}) => {
        const skip = (scope==='current' && item.dataset.active!=='1')
          || (scope==='city' && item.dataset.role!=='city');
        item.hidden=skip || (!matches(city,q) && !term.includes(q));
        if (!item.hidden) n++;
      });
      saveFilter(list ? {scope:scope==='all'?'':scope,q:input.value} : {venue:input.value});
      empty.hidden=n>0;
      if (count) count.textContent=n ? '找到 '+n+' 位组织者' : '没有匹配的组织者';
      filters.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.roster===scope)));
    }
    input.closest('.list-tools').hidden=false;
    input.addEventListener('input', apply);
    filters.forEach(b => b.addEventListener('click',()=>select(b.dataset.roster)));
    $('[data-roster-clear]',parent)?.addEventListener('click',()=>{
      input.value=''; select('all'); input.focus();
    });
    input.value = (params.get(list ? 'q' : 'venue') || '').slice(0,48);
    const initial = params.get('scope');
    select(filters.some(b=>b.dataset.roster===initial) ? initial : 'all');
  });

  const archive = $('.archive-tools');
  let resetArchive;
  if (archive) {
    const input = $('#round-q'), reset = $('[data-round-reset]',archive);
    const tabs = $$('[data-year]',archive);
    const rows = $$('details.edition-row').map(el => ({
      el, title:normalize($('summary b',el).textContent),
      intro:normalize($('.archive-intro',el)?.textContent),
      dates:el.dataset.roundDates.split(' '),
      cities:$$('.archive-links > a',el).map(a => byName.get(a.textContent))
    }));
    // 分开解析年月日。1 月只匹配 01，跨日活动按构建时列出的所有日期检索。
    function parseRoundDate(value) {
      const raw=value.normalize('NFKC').trim().replace(/\s+/g,'');
      const parts=raw.match(/^(\d{4})(?:年|[-./])(\d{1,2})(?:月|(?:月|[-./])(\d{1,2})日?)?$/)
        || raw.match(/^(\d{4})(\d{1,2})?(\d{1,2})?$/)
        || raw.match(/^(\d{4})年$/);
      if (!parts) return '';
      return parts.slice(1).filter(Boolean).map(v=>v.padStart(2,'0')).join('-');
    }
    let year = tabs.find(tab => tab.dataset.year === params.get('year'))?.dataset.year || '';
    input.value = (params.get('round') || '').slice(0,48);
    function filter() {
      const q=normalize(input.value);
      let n=0;
      const date=parseRoundDate(input.value);
      const period=q.match(/^第?0*(\d{1,3})期?$/);
      rows.forEach(({el,title,cities,dates,intro}) => {
        const hit = period ? el.id === 'round-'+period[1]
          : q==='1024' || q==='第1024期' ? el.id==='round-28'
          : date ? dates.some(day => day.startsWith(date))
          : title.includes(q) || intro.includes(q) || cities.some(c => matches(c,q));
        el.hidden = (!!year && !dates.some(day=>day.startsWith(year))) || !hit;
        if (!el.hidden) n++;
      });
      tabs.forEach(t => t.setAttribute('aria-pressed',String(t.dataset.year === year)));
      saveFilter({year,round:input.value});
      reset.hidden = !year && !q;
      $('[data-round-count]',archive).textContent = !q && !year ? '' : n ? n + ' 条记录' : '没有匹配的记录';
    }
    tabs.forEach(t => t.addEventListener('click', () => { year=t.dataset.year; filter(); }));
    input.addEventListener('input', filter);
    resetArchive = () => { year=''; input.value=''; filter(); };
    reset.addEventListener('click', () => { resetArchive(); input.focus({preventScroll:true}); });
    archive.hidden = false;
    filter();
  }

  function openRound() {
    if (!location.hash.startsWith('#round-')) return;
    let key;
    try { key = decodeURIComponent(location.hash.slice(1)); } catch (_) { return; }
    const target = document.getElementById(key==='round-1024'?'round-28':key);
    if (target?.matches('details.edition-row')) {
      if (target.hidden) resetArchive();
      target.open = true;
      target.scrollIntoView({behavior:'instant'});
    }
  }
  window.addEventListener('hashchange',openRound);
  openRound();

  // 报名截止日按北京时间（UTC+8）比较，和访问者所在时区无关。
  const chinaToday = () => new Date(Date.now() + 8*60*60*1000).toISOString().slice(0,10);
  const expiring = $$('[data-through], [data-next-until]');
  if (expiring.length) {
    const expire = () => {
      const today = chinaToday();
      expiring.forEach(row => {
        row.hidden = (row.dataset.through || row.dataset.nextUntil) < today;
        const cutoff = $('[data-deadline]', row);
        if (cutoff) cutoff.textContent = Date.now() >= Date.parse(cutoff.dataset.deadline)
          ? '全国投稿已截止' : '全国投稿截止时间';
      });
    };
    expire();
    window.addEventListener('pageshow',expire);
    setInterval(expire,60000);
  }

  // 只使用活动站的公开同城数据。延后场次已有单独入口，不再重复列出。
  const agenda = $('[data-upcoming]');
  if (agenda && window.wta?.events && /^https?:$/.test(location.protocol)) {
    const content = $('[data-agenda]',agenda);
    const shown = new Set($$('[data-through]:not([hidden]) a').map(link => link.href.split('/').pop()));
    let timeout;
    const timer = new Promise((_,reject) => { timeout = setTimeout(() => reject(new Error('timeout')),6500); });
    Promise.race([timer,window.wta.events.list({city:agenda.dataset.upcoming,view:'upcoming',limit:5})])
      .then(rows => {
        const links = rows.filter(x => !shown.has(x.id) && /^https:\/\/events\.waytoagi\.com\/events\//.test(x.url)).slice(0,4);
        if (!links.length) {
          content.textContent = shown.size ? '其他场次以活动平台为准。' : '暂无已发布的近期排期。';
          content.className='muted'; return;
        }
        const list=document.createElement('ol'); list.className='timeline';
        links.forEach(ev => {
          const li=document.createElement('li'), date=document.createElement('span');
          const link=document.createElement('a'), tag=document.createElement('small');
          const end = ev.endDate || ev.date;
          const ongoing = ev.date < chinaToday() && end >= chinaToday();
          date.textContent = ongoing ? '进行中' : ev.date.replaceAll('-','.');
          link.href=ev.url;
          link.target='_blank'; link.rel='noopener'; link.textContent=ev.title;
          tag.textContent = ongoing ? '至 ' + end.replaceAll('-','.') : (ev.online ? '线上 ↗' : '查看活动 ↗');
          li.append(date,link,tag); list.append(li);
        });
        content.replaceChildren(list);
      }).catch(() => { /* 保留静态页的活动平台入口。 */ }).finally(() => clearTimeout(timeout));
  }

  const qrBox = $('#qr-dialog');
  if (qrBox && typeof qrBox.showModal === 'function') {
    $('[data-open="qr-dialog"]').addEventListener('click', ev => {
      ev.preventDefault(); qrBox.showModal();
    });
    const code=$('img',qrBox);
    function broken() { code.hidden=true; $('[role=status]',qrBox).hidden=false; }
    code.addEventListener('error',broken);
    if (code.complete && !code.naturalWidth) broken();
  }

  const strip = $('[data-strip]');
  if (strip) {
    const controls = $$('[data-slide]');
    const update = () => {
      const left=strip.scrollLeft, end=strip.scrollWidth-strip.clientWidth;
      controls.forEach(b => {
        b.hidden = end <= 2;
        b.disabled = b.dataset.slide === '-1' ? left < 2 : left >= end-2;
      });
    };
    controls.forEach(b => b.addEventListener('click', () => {
      const step = strip.children[1] ? strip.children[1].offsetLeft - strip.children[0].offsetLeft : strip.clientWidth;
      strip.scrollBy({left:Number(b.dataset.slide)*step,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
    }));
    strip.addEventListener('scroll',update,{passive:true});
    if (window.ResizeObserver) new ResizeObserver(update).observe(strip);
    else {
      window.addEventListener('resize',update);
      window.addEventListener('load',update);
    }
  }
  const viewer=$('.viewer'), photos=$$('[data-zoom]');
  if (viewer && typeof viewer.showModal === 'function') {
    let current=0, pictures=[];
    function display(i) {
      current=(i+pictures.length)%pictures.length;
      const ref=pictures[current], img=$('img',viewer);
      img.src=ref.href; img.alt=$('img',ref).alt;
      $('[role=status]',viewer).textContent=img.alt+'　'+(current+1)+' / '+pictures.length;
    }
    $$('[data-open-album]').forEach(button=>{
      button.hidden = false;
      button.addEventListener('click',()=>button.closest('.report-gallery').querySelector('[data-zoom]').click());
    });
    photos.forEach(el=>el.addEventListener('click',e=>{
      if (e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      const group=el.closest('.report-gallery');
      pictures=group ? $$('[data-zoom]',group) : photos;
      $$('[data-photo-step]',viewer).forEach(b=>{ b.hidden=pictures.length<2; });
      display(pictures.indexOf(el)); viewer.showModal();
    }));
    $$('[data-photo-step]',viewer).forEach(b=>{
      b.addEventListener('click',()=>display(current+Number(b.dataset.photoStep)));
    });
    if (photos.length > 1) {
      const img = $('img',viewer);
      let start;
      img.addEventListener('touchstart',ev=>{
        start = ev.touches.length === 1 ? ev.touches[0] : null;
      }, {passive:true});
      img.addEventListener('touchcancel',()=>{ start=null; });
      img.addEventListener('touchend',ev=>{
        if (pictures.length < 2 || !start || ev.touches.length || window.visualViewport?.scale > 1) return;
        const end=ev.changedTouches[0], dx=end.clientX-start.clientX, dy=end.clientY-start.clientY;
        start=null;
        if (Math.abs(dx)>42 && Math.abs(dx)>Math.abs(dy)*1.5) display(current+(dx<0?1:-1));
      }, {passive:true});
    }
    viewer.addEventListener('keydown',ev=>{
      if (pictures.length > 1 && (ev.key === 'ArrowRight' || ev.key === 'ArrowLeft')) {
        ev.preventDefault(); display(current+(ev.key==='ArrowRight'?1:-1));
      }
    });
  }
  if ($('.grade-tool')) $('.grade-tool').hidden=false;

  // 活动分级自查
  var out = document.querySelector('[data-grade-out]');
  if (out) {
    var L = {
      A: ['登记即办', '在活动站发布（选择本城）', '无需审批'],
      B: ['报备', '提前报备赞助方、赞助金额和用途、场地安全', '城市运营'],
      C: ['授权', '取得书面授权；涉及商单时约定分成、交付和结算', '总部'],
      D: ['一事一议', '首次或超出系列授权范围时，提前提交合作说明', '总部']
    };
    var order = 'ABCD';
    var boxes = document.querySelectorAll('.grade-tool input[type=checkbox]');
    var render = function () {
      var lv = 'A';
      boxes.forEach(function (b) { if (b.checked && order.indexOf(b.dataset.level) > order.indexOf(lv)) lv = b.dataset.level; });
      var d = L[lv];
      var levels = order.split('').filter(function (x) { return x === 'A' ? false : Array.from(boxes).some(function (b) { return b.checked && b.dataset.level === x; }); });
      if (!levels.length) levels = ['A'];
      var pre = [];
      levels.forEach(function (x) { L[x][1].split('；').forEach(function (t) { if (t && pre.indexOf(t) < 0) pre.push(t); }); });
      var selected = function (value) { return Array.from(boxes).some(function (box) { return box.checked && box.value === value; }); };
      var materials = ['活动链接、签到人数；3 天内交获准使用的照片链接'];
      if (selected('sponsor')) materials.push('取得赞助时，提交对应收支明细');
      if (selected('order')) materials.push('有商业交付时提交验收与甲方反馈；有分成时登记结算');
      if (lv === 'D') materials.push('按书面授权要求复盘');
      if (selected('media')) materials.push('官方媒体稿发布前送审');
      out.innerHTML = '';
      var badge = document.createElement('span'); badge.className = 'lv big ' + lv.toLowerCase(); badge.textContent = lv;
      var h = document.createElement('h3'); h.textContent = lv + ' 级 · ' + d[0];
      var dl = document.createElement('dl');
      [['事前', pre.join('；')], ['谁确认', d[2]]].forEach(function (p) {
        var dt = document.createElement('dt'); dt.textContent = p[0];
        var dd = document.createElement('dd'); dd.textContent = p[1];
        dl.append(dt, dd);
      });
      var t = document.createElement('p'); t.className = 'muted'; t.style.marginTop = '14px'; t.textContent = '事后交付';
      var ul = document.createElement('ul'); ul.className = 'checks'; ul.style.marginTop = '6px';
      materials.forEach(function (x) { var li = document.createElement('li'); li.textContent = x; ul.append(li); });
      out.append(badge, h, dl, t, ul);
    };
    boxes.forEach(function (b) { b.addEventListener('change', render); });
    render();
  }

})();
