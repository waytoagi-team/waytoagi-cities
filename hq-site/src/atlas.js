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

  function choose(item) {
    if (active === item) return;
    active?.dot?.classList.remove('on');
    active = item;
    item.dot?.classList.add('on');
    select.value = item.slug;
    const go = find('[data-city-go]');
    go.href = item.slug + '/index.html';
    go.setAttribute('aria-label','进入城市页，' + item.name);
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
    hideNear();
    tabs.forEach(t => t.setAttribute('aria-pressed',String(t.dataset.scope === scope)));
    available = items.filter(c => scope==='recent' ? c.info.recent==='1' : scope!=='people' || c.info.people);
    const allowed = new Set(available.map(c => c.slug));
    // iOS 原生选择器可能仍显示隐藏的 option，只放入匹配的城市。
    select.replaceChildren();
    groups.forEach(({group,options}) => {
      group.replaceChildren(...options.filter(o => allowed.has(o.value)));
      if (group.children.length) select.append(group);
    });
    items.forEach(c => { if (c.dot) c.dot.hidden=!allowed.has(c.slug); });
    links.forEach(a => { a.hidden=!allowed.has(a.dataset.extra); });
    find('.map-more').hidden = links.every(a => a.hidden);
    pins = available.filter(c => c.dot);
    const next = available.includes(active) ? active : available[0];
    select.value = next.slug;
    choose(next);
    layout();
  }
  tabs.forEach(t => t.addEventListener('click', () => filter(t.dataset.scope)));
  select.addEventListener('change',() => {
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
    if (ev.pointerType==='mouse' && !locked && near.hidden) hit(ev,false);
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
  if (window.ResizeObserver) new ResizeObserver(layout).observe(plot);
  else {
    layout();
    window.addEventListener('resize',layout);
  }
  if (document.fonts?.status==='loading') document.fonts.ready.then(layout);
})();
