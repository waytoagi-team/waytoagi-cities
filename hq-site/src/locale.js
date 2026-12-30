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
