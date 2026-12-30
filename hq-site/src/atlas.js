/* 点位是城市选择器的可视化。选择器同时支持键盘、触屏和没有点位的城市。 */
(function () {
  'use strict';
  const box = document.querySelector('[data-atlas]');
  if (!box) return;
  const find = s => box.querySelector(s);
  const select = find('[data-pick-city]'), plot = find('.dots'), near = find('.near');
  const tabs = Array.from(box.querySelectorAll('[data-scope]'));
  const links = Array.from(box.querySelectorAll('[data-extra]'));
  const coords = JSON.parse(find('#city-points').textContent);
  const groups = Array.from(select.children, group => ({group, options:Array.from(group.children)}));
  const items = Array.from(select.options, option => {
    const slug = option.value, name = option.text, point = coords[slug], info = option.dataset;
    const count = Number(info.count);
    const item = {option, slug, name, point, count, info};
    if (point) {
      const dot = document.createElement('span'), label = document.createElement('i');
      label.textContent = name;
      dot.className = 'pin';
      dot.dataset.pin = slug;
      dot.style.left = point.x + '%';
      dot.style.top = point.y + '%';
      dot.style.setProperty('--r', Math.min(20,5+Math.sqrt(count)*3) + 'px');
      dot.append(label);
      plot.append(dot);
      Object.assign(item, {dot,label});
    }
    return item;
  }).sort((a,b) => b.count - a.count);
  let available, active, pins, locked=false;
  const editions = JSON.parse(find('#trip-data').textContent);
  // 期号以按钮的顺序为准，数字键和番外在对象内的顺序不同。
  const steps = Array.from(box.querySelectorAll('[data-trip]'));
  const cityBySlug = new Map(items.map(c => [c.slug, c]));
  const play = find('[data-trip-play]'), title = find('[data-trip-title]');
  const hint = title.textContent, review = find('[data-trip-review]');
  const message = find('.map-note'), defaultNote = message.textContent;
  const detail = find('[data-trip-detail]'), list = find('[data-trip-links]');
  const gallery = find('.trip-album'), track = find('.trip-images');
  const slides = Array.from(box.querySelectorAll('[data-trip-slide]'));
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  let selected = '', timer = null;
  function cityUrl(slug) {
    const url = slug + '/index.html';
    if (!selected) return url;
    return url + (selected === box.dataset.current ? '#local-current' : '#city-round-' + encodeURIComponent(selected));
  }

  function choose(item) {
    if (active === item) return;
    active?.dot?.classList.remove('on');
    active = item;
    item.dot?.classList.add('on');
    select.value = item.slug;
    const go = find('[data-city-go]');
    go.href = cityUrl(item.slug);
    const action = selected ? '看本城回顾' : '进入城市页';
    go.textContent = action + ' →';
    go.setAttribute('aria-label', action + '，' + item.name);
    find('[data-stat]').textContent = item.count
      ? '办过 ' + item.count + ' 场，' + item.info.first + '开始' : '暂无切磋大会记录';
    find('[data-hosts]').textContent = item.info.people
      ? '组织者 ' + item.info.people : '暂未公示城市组织者';
  }

  // 按实际可用宽度排版，优先展示常办城市，避免在窄屏上重叠或把地名推到屏幕外。
  function layout() {
    const width=plot.clientWidth, height=plot.clientHeight, compact=width<680;
    const used=[];
    // 集中测量，避免每个地名显示或隐藏时都强制浏览器重新排版。
    for (const item of pins) {
      item.dir=compact ? item.point.compact : item.point.wide;
      item.label.hidden=!item.dir && available.length === items.length;
    }
    for (const item of pins) {
      item.x=width*item.point.x/100;
      item.y=height*item.point.y/100;
      item.r=item.dot.offsetWidth/2;
      item.w=item.label.offsetWidth;
      item.h=item.label.offsetHeight;
    }
    for (const {x,y,w,h,r,label,dir} of pins) {
      if (label.hidden) continue;
      const d=Math.min(r,9)+4;
      const positions={
        l:[x-d-w,y-h/2], r:[x+d,y-h/2], t:[x-w/2,y-d-h], b:[x-w/2,y+d]
      };
      let placed=false;
      for (const key of new Set([dir,'r','l','t','b'])) {
        if (!key) continue;
        const [left,top]=positions[key], right=left+w, bottom=top+h;
        if (left<0 || right>width || top<0 || bottom>height) continue;
        if (used.some(b => left<b.right+3 && right>b.left-3 && top<b.bottom+2 && bottom>b.top-2)) continue;
        if (pins.some(p => p.x>left-4 && p.x<right+4 && p.y>top-4 && p.y<bottom+4)) continue;
        label.style.left=(left-x)+'px';
        label.style.top=(top-y)+'px';
        used.push({left,top,right,bottom});
        placed=true;
        break;
      }
      label.hidden=!placed;
    }
  }
  function hideNear() { near.hidden=true; }
  function filter(scope) {
    locked=false;
    hideNear();
    tabs.forEach(t => t.setAttribute('aria-pressed',String(t.dataset.scope === scope)));
    const participants = selected && new Set(editions[selected].cities);
    available = participants ? items.filter(c => participants.has(c.slug)) :
      items.filter(c => scope==='recent' ? c.info.recent==='1' : scope!=='people' || c.info.people);
    const allowed = new Set(available.map(c => c.slug));
    // iOS 原生选择器可能仍显示隐藏的 option，只放入匹配的城市。
    select.replaceChildren();
    groups.forEach(({group,options}) => {
      group.replaceChildren(...options.filter(o => allowed.has(o.value)));
      if (group.children.length) select.append(group);
    });
    items.forEach(c => { if (c.dot) c.dot.hidden=!allowed.has(c.slug); });
    links.forEach(a => {
      a.hidden=!allowed.has(a.dataset.extra);
      a.href=cityUrl(a.dataset.extra);
    });
    find('.map-more').hidden = links.every(a => a.hidden);
    pins = available.filter(c => c.dot);
    const next = available.includes(active) ? active : available[0];
    active?.dot?.classList.remove('on');
    active=null;
    select.value = next.slug;
    choose(next);
    layout();
  }
  // 只在用户停下后加载当前期的缩略图。回放不预取下一期，也不下载原图。
  function slideState() {
    if (gallery.hidden) return;
    const end = track.scrollWidth - track.clientWidth;
    slides[0].parentElement.hidden = end < 2;
    slides[0].disabled = track.scrollLeft < 2;
    slides[1].disabled = track.scrollLeft > end - 2;
  }
  slides.forEach(b => b.addEventListener('click', () => {
    track.scrollBy({left: Number(b.dataset.tripSlide)*track.clientWidth, behavior: reduce.matches ? 'instant' : 'smooth'});
  }));
  track.addEventListener('scroll',slideState,{passive:true});
  if (window.ResizeObserver) new ResizeObserver(slideState).observe(track);
  function linkFor(slug) {
    const a = document.createElement('a');
    a.href=cityUrl(slug);
    a.textContent=cityBySlug.get(slug).name;
    return a;
  }
  function renderDetail() {
    const ed = editions[selected];
    detail.hidden = !ed;
    gallery.hidden = !ed?.photos.length;
    list.replaceChildren();
    track.replaceChildren();
    if (!ed) return;
    list.append(...ed.cities.map(linkFor));
    for (const [slug,key] of ed.photos) {
      const link = linkFor(slug), image = document.createElement('img');
      image.alt='';
      image.loading='lazy';
      image.decoding='async';
      image.src='assets/photos/'+key+'s.webp';
      link.prepend(image);
      track.append(link);
    }
    track.scrollLeft=0;
    slideState();
  }
  function valid(value) {
    return steps.some(b => b.dataset.trip===value);
  }
  function savePeriod() {
    const url = new URL(location.href);
    if (selected) url.searchParams.set('period',selected);
    else url.searchParams.delete('period');
    if (selected) url.hash = 'city-trail';
    if (!['https:', 'http:'].includes(location.protocol)) return;
    if (url.href!==location.href) history.replaceState(history.state,'',url);
  }
  function stop(show=true) {
    if (timer===null) return;
    clearTimeout(timer);
    timer=null;
    box.classList.remove('playing');
    title.setAttribute('aria-live','polite');
    if (show) {
      renderDetail();
      savePeriod();
    }
    syncPlay();
  }
  function syncPlay() {
    const last = selected === steps[steps.length-1].dataset.trip;
    play.textContent = timer!==null ? '暂停回放' : !selected ? '从第一期播放' : last ? '从头播放' : '继续播放';
  }
  function selectPeriod(number, scope='all', playing=false) {
    selected=number;
    const ed=editions[selected];
    const status=ed ? ed.date+' · '+ed.name+' · '+ed.cities.length+' 城' : hint;
    title.setAttribute('aria-live',playing ? 'off' : 'polite');
    title.textContent=status;
    message.textContent=ed ? '点选城市，回看当期现场。圆点大小表示累计参加期数。' : defaultNote;
    review.hidden=!ed;
    review.href=ed ? '#round-'+encodeURIComponent(selected) : '#history';
    steps.forEach(b => b.setAttribute('aria-pressed',String(b.dataset.trip===selected)));
    box.classList.toggle('by-period',!!ed);
    filter(ed ? 'period' : scope);
    if (!playing) renderDetail();
    syncPlay();
  }
  function goTo(number, scope) {
    stop(false);
    selectPeriod(number,scope);
    savePeriod();
  }
  tabs.forEach(t => t.addEventListener('click', () => goTo('',t.dataset.scope)));
  steps.forEach(b => b.addEventListener('click', () => goTo(b.dataset.trip)));
  play.addEventListener('click', () => {
    if (timer!==null) return stop();
    // 手机屏幕较小时让期号、标题和点位同时可见。
    if (matchMedia('(max-width:760px)').matches) box.scrollIntoView({behavior:'instant'});
    const i=steps.findIndex(b => b.dataset.trip===selected);
    let index=(i+1)%steps.length;
    detail.hidden=true;
    box.classList.add('playing');
    function tick() {
      const last=index===steps.length-1;
      timer=last ? null : setTimeout(tick,1250);
      selectPeriod(steps[index++].dataset.trip,'all',!last);
      if (last) {
        box.classList.remove('playing');
        savePeriod();
      }
    }
    tick();
  });
  document.addEventListener('visibilitychange',() => { if (document.hidden) stop(); });
  window.addEventListener('pagehide',()=>stop());
  document.addEventListener('keydown',e => { if (e.key==='Escape') stop(); });
  document.addEventListener('pointerdown',e => {
    if (timer!==null && e.target!==play && !e.target.closest('[data-trip],[data-scope]')) stop();
  }, {passive:true});
  if (window.IntersectionObserver) {
    new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) stop();
    }).observe(box);
  }
  reduce.addEventListener?.('change',e=>{ if (e.matches) stop(); });
  window.addEventListener('popstate',() => {
    stop(false);
    const value=new URL(location.href).searchParams.get('period');
    if (value!==selected && (value || selected)) selectPeriod(valid(value) ? value : '');
  });
  select.addEventListener('change',() => {
    stop();
    hideNear();
    choose(available.find(c => c.slug===select.value));
  });

  function hit(ev, click) {
    const bounds=plot.getBoundingClientRect();
    const x=ev.clientX-bounds.left, y=ev.clientY-bounds.top;
    const byLabel=ev.target.closest('.pin i');
    const distance=c => Math.hypot(c.x-x,c.y-y);
    const candidates=pins.filter(c => c.label===byLabel || distance(c)<=Math.max(c.r,click?17:9));
    candidates.sort((a,b) => distance(a)-distance(b));
    const item=candidates.find(c => c.label===byLabel) || candidates[0];
    plot.classList.toggle('over',!!item);
    if (click) hideNear();
    if (!item) return;
    choose(item);
    if (!click) return;
    locked=true;
    // 密集点位给出相邻城市按钮，手指点偏时也能直接换到目标城市。
    const close = candidates.filter(c => distance(c) <= distance(item) + 12);
    if (close.length<2 || byLabel) return;
    near.replaceChildren();
    for (const c of close) {
      const b=document.createElement('button');
      b.type='button';
      b.textContent=c.name;
      b.setAttribute('aria-pressed',String(c===item));
      b.addEventListener('click',() => { choose(c); hideNear(); });
      near.append(b);
    }
    near.classList.toggle('above',y>bounds.height/2);
    near.hidden=false;
  }
  plot.addEventListener('pointermove',ev => {
    if (timer===null && ev.pointerType==='mouse' && !locked && near.hidden) hit(ev,false);
  });
  plot.addEventListener('pointerleave',() => { locked=false; });
  plot.addEventListener('click',ev => hit(ev,true));
  document.addEventListener('pointerdown',ev => { if (!near.contains(ev.target)) hideNear(); });
  document.addEventListener('keydown',ev => {
    if (!near.hidden && ev.key==='Escape') { hideNear(); select.focus({preventScroll:true}); }
  });
  box.hidden=false;
  choose(items.find(c => c.slug===select.value) || items[0]);
  // 初始 HTML 已包含全部选项。首次测量交由 ResizeObserver，避免启动时重复排版。
  available=items;
  pins=items.filter(c=>c.dot);
  const initial = new URL(location.href).searchParams.get('period');
  if (valid(initial)) selectPeriod(initial);
  if (location.hash==='#city-trail') box.scrollIntoView({behavior:'instant'});
  if (window.ResizeObserver) new ResizeObserver(layout).observe(plot);
  else {
    layout();
    window.addEventListener('resize',layout);
  }
  if (document.fonts?.status==='loading') document.fonts.ready.then(layout);
})();
