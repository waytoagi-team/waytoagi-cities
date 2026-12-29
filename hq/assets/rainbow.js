/* 首页彩带。正文与导航是 HTML，画布只负责动态装饰。 */
(function () {
  'use strict';
  const canvas = document.querySelector('[data-arch]');
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const rows = JSON.parse(document.getElementById('ribbons').textContent);
  const plates = document.querySelector('.plates');
  const pause = document.querySelector('[data-motion]');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const arch = canvas.parentElement;
  let tracks = [], playing = false, visible = true, paused = motion.matches;
  let request = 0, stamp = 0, elapsed = 0, w, h, ratio;
  const steps = 128;

  // 椭圆弧按弧长采样。字距沿切线缩放，越接近竖线，字号越小。
  function curve(cx, cy, x, y, unit, narrow) {
    const rx = cx - x, ry = cy - y;
    const points = [{x:cx, y, angle:0, distance:0, scale:1}];
    for (let j = 1; j <= steps; j++) {
      const t = j / steps * Math.PI / 2;
      const sin = Math.sin(t), cos = Math.cos(t);
      const px = cx - rx * sin, py = cy - ry * cos;
      const prev = points[j-1];
      const angle = -Math.atan2(ry * sin,rx * cos);
      // 沿法线计算可用厚度。手机窄轨在转角处很快变细，不能按角度线性缩字。
      const thickness = unit * cos * Math.cos(angle) - narrow * sin * Math.sin(angle);
      points.push({x:px, y:py, angle, distance:prev.distance + Math.hypot(px-prev.x,py-prev.y),
        scale:Math.max(.13, Math.min(1, thickness / unit * 1.16))});
    }
    return points;
  }

  function at(points,d) {
    let lo = 0, hi = steps;
    while (hi - lo > 1) {
      const j = (lo + hi) >> 1;
      if (points[j].distance < d) lo = j;
      else hi = j;
    }
    const a = points[lo], b = points[hi];
    const f = Math.min(1, (d - a.distance) / (b.distance - a.distance));
    return {x:a.x + f * (b.x - a.x), y:a.y + f * (b.y - a.y),
      angle:a.angle + f * (b.angle - a.angle), scale:a.scale + f * (b.scale - a.scale)};
  }

  // 字形以固定字号栅格化一次，动画帧只移动、旋转已有字形。
  function typeset(size, family) {
    const density = 2;
    const cache = new Map();
    return letter => {
      if (cache.has(letter)) return cache.get(letter);
      const font = '900 ' + size + 'px ' + family;
      ctx.font = font;
      const advance = ctx.measureText(letter).width;
      const cell = document.createElement('canvas');
      cell.width = Math.ceil((advance + 6) * density);
      cell.height = Math.ceil(size * 1.6 * density);
      const pen = cell.getContext('2d');
      pen.scale(density,density);
      pen.font = font;
      pen.fillStyle = '#000';
      pen.textAlign = 'center';
      // 中文和拉丁字母用同一条基线。
      pen.fillText(letter, cell.width / density / 2, cell.height / density / 2 + size * .36);
      const g = {cell, advance:Math.max(.01,advance), width:cell.width/density, height:cell.height/density, space:letter === ' '};
      cache.set(letter,g);
      return g;
    };
  }

  function layout() {
    const css = getComputedStyle(arch);
    const px = prop => parseFloat(css.getPropertyValue(prop));
    const left = px('--lane-x'), narrow = px('--lane-w');
    w = canvas.clientWidth;
    h = canvas.clientHeight;
    if (!w || !h) return;
    const top = plates.offsetTop, unit = plates.getBoundingClientRect().height / 6;
    // 内弧在标题左缘处必须收进留白内，尤其是窄手机与横屏。
    const cy = h - 1, x0 = px('--x0'), inset = x0 - left - narrow * 6;
    const room = parseFloat(getComputedStyle(document.querySelector('.hero-body')).paddingTop);
    const radius = cy - top - unit * 6;
    const y = Math.min(.85, (room + 2) / radius);
    const limit = Math.sqrt(y * (2 - y));
    const desired = w <= 1000 ? 36 : Math.min(132,w * .094);
    const cx = x0 + Math.min(desired, inset * limit / (1 - limit));
    ratio = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    ctx.setTransform(ratio,0,0,ratio,0,0);
    const glyph = typeset(unit * .50, css.getPropertyValue('--disp'));
    tracks = rows.map((row,i) => {
      const x = left + i * narrow, y = top + i * unit;
      const path = new Path2D();
      path.moveTo(x,h);
      path.ellipse(cx,cy,cx-x,cy-y,0,Math.PI,Math.PI * 1.5);
      path.lineTo(w,y);
      const right = x + narrow, bottom = y + unit;
      path.lineTo(w,bottom);
      path.lineTo(cx,bottom);
      path.ellipse(cx,cy,cx-right,cy-bottom,0,Math.PI*1.5,Math.PI,true);
      path.lineTo(right,h);
      path.closePath();
      const points = curve(cx,cy,x+narrow/2,y+unit/2,unit,narrow);
      const letters = Array.from((row.join('   ✦   ') + '   ✦   '),glyph);
      const length = letters.reduce((n,l) => n + l.advance,0);
      return {i,path,points,letters,length,color:css.getPropertyValue('--c'+i).trim(),
        fade: points[steps].distance * (w <= 1000 ? .23 : .69)};
    });
    render();
    arch.classList.add('painted');
  }

  function print(track) {
    const {points,letters,length,fade,i} = track;
    if (!length) return;
    // 每条带子按独立速度移动；仅绘制弯道和当前可见宽度。
    const offset = elapsed * (23 + i % 3 * 3) % length;
    let start = 0, x = -offset;
    while (x + letters[start].advance <= 0 && start < letters.length - 1) {
      x += letters[start++].advance;
    }
    const origin = points[0];
    const line = origin.y;
    function draw(g,pos) {
      if (g.space) return;
      if (pos >= 0) {
        ctx.drawImage(g.cell,origin.x+pos-g.width/2,line-g.height/2,g.width,g.height);
        return;
      }
      const p = at(points, -pos);
      ctx.save();
      ctx.globalAlpha = Math.max(0, Math.min(1,(fade+pos)/(fade*.35)));
      ctx.translate(p.x,p.y);
      ctx.rotate(p.angle);
      ctx.scale(p.scale,p.scale);
      ctx.drawImage(g.cell,-g.width/2,-g.height/2,g.width,g.height);
      ctx.restore();
    }
    let s = x, j = start;
    while (s < w - origin.x) {
      const g = letters[j];
      draw(g,s+g.advance/2);
      s += g.advance;
      j = (j+1) % letters.length;
    }
    j = start;
    while (x > -fade) {
      j = (j+letters.length-1) % letters.length;
      const g = letters[j];
      const step = g.advance * at(points, Math.max(0,-x+g.advance/2)).scale;
      draw(g,x-step/2);
      x -= step;
    }
  }

  function render() {
    ctx.clearRect(0,0,w,h);
    tracks.forEach(({path,color}) => {
      ctx.fillStyle = ctx.strokeStyle = color;
      ctx.lineWidth = .65;
      ctx.fill(path);
      ctx.stroke(path);
    });
    tracks.forEach(print);
  }

  function frame(t) {
    if (!playing) return;
    if (t - stamp >= 1000 / 30 - 1) {
      if (stamp) elapsed += Math.min(70,t-stamp)/1000;
      stamp = t;
      render();
    }
    request = requestAnimationFrame(frame);
  }
  // 只在首次滚入时展开。暂停、键盘聚焦和系统减少动态效果时始终显示完整标题。
  const root = document.documentElement;
  if (window.IntersectionObserver && !paused) {
    const reveal = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('in');
        reveal.unobserve(entry.target);
      });
    }, {rootMargin:'0px 0px 32px'});
    document.querySelectorAll('.band').forEach(band => {
      if (band.getBoundingClientRect().top <= innerHeight) return;
      band.classList.add('wait');
      reveal.observe(band);
    });
  }
  function update() {
    root.classList.toggle('motion-off',paused);
    pause.setAttribute('aria-pressed',String(paused));
    pause.textContent = paused ? '播放动画' : '暂停动画';
    const next = !paused && visible && !document.hidden;
    if (next === playing) return;
    playing = next;
    cancelAnimationFrame(request);
    stamp = 0;
    if (playing) request = requestAnimationFrame(frame);
  }
  pause.addEventListener('click', () => { paused = !paused; update(); });
  if (motion.addEventListener) motion.addEventListener('change', () => { paused = motion.matches; update(); });
  document.addEventListener('visibilitychange',update);
  if (window.IntersectionObserver) {
    new IntersectionObserver(([entry]) => { visible=entry.isIntersecting; update(); }).observe(canvas);
  }
  if (window.ResizeObserver) new ResizeObserver(layout).observe(canvas);
  else window.addEventListener('resize',layout);
  layout();
  if (document.fonts) document.fonts.ready.then(layout);
  pause.hidden = false;
  update();
})();
