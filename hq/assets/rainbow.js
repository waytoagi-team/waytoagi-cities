/* 首页动态彩带。正文链接与右侧六个入口同时提供键盘、触屏和无脚本路径。 */
(function () {
  'use strict';
  const canvas = document.querySelector('[data-arch]');
  if (!canvas || !canvas.getContext || !window.Path2D) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const rows = JSON.parse(document.getElementById('ribbons').textContent);
  const plates = Array.from(document.querySelectorAll('.plates a'));
  const pause = document.querySelector('[data-motion]');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const arch = canvas.parentElement;
  let tracks = [], playing = false, visible = true, paused = motion.matches;
  let request = 0, stamp = 0, w, h, ratio, cx, top, left, narrow, unit, pxSize;
  let active = -1, hot = null, pointer = null, layoutFrame = 0, hoverFrame = 0;
  const steps = 80;

  // 按彩带弧长记录文字位置，越接近竖线字越小，直道与弯道共用同一段字距。
  function shape(t, y, height) {
    const x = left + t.i*narrow, cy = h - 1;
    const rx = cx - x - narrow/2, ry = cy - y - height/2;
    const path = new Path2D();
    path.moveTo(x,h);
    path.ellipse(cx,cy,cx-x,cy-y,0,Math.PI,Math.PI*1.5);
    path.lineTo(w,y);
    path.lineTo(w,y+height);
    path.ellipse(cx,cy,cx-x-narrow,cy-y-height,0,Math.PI*1.5,Math.PI,true);
    path.lineTo(x+narrow,h);
    path.closePath();

    const points = [{x:cx,y:y+height/2,angle:0,d:0,scale:1}];
    for (let j=1;j<=steps;j++) {
      const a = j/steps*Math.PI/2, sin = Math.sin(a), cos = Math.cos(a);
      const px = cx-rx*sin, py = cy-ry*cos, prev = points[j-1];
      const angle = -Math.atan2(ry*sin,rx*cos);
      const thickness = height*cos*Math.cos(angle) - narrow*sin*Math.sin(angle);
      const scale = Math.max(.13,Math.min(1,thickness/height*1.16));
      const d = prev.d + 2*Math.hypot(px-prev.x,py-prev.y)/(scale+prev.scale);
      points.push({x:px,y:py,angle,d,scale});
    }
    t.path=path;
    t.points=points;
    t.rx=rx;
    t.ry=ry;
    t.scale=height/unit;
    t.y=y;
    t.height=height;
    t.fade=points[w<=1000?21:54].d;
  }

  function bend(t,d) {
    let lo=0, hi=steps;
    while (hi-lo>1) {
      const j=(lo+hi)>>1;
      if (t.points[j].d<d) lo=j;
      else hi=j;
    }
    const a=t.points[lo], b=t.points[hi], k=Math.min(1,(d-a.d)/(b.d-a.d));
    return {x:a.x+k*(b.x-a.x),y:a.y+k*(b.y-a.y),
      angle:a.angle+k*(b.angle-a.angle),scale:a.scale+k*(b.scale-a.scale)};
  }

  // 每个词只量一次。直道整词贴图，弧线上才逐字转动。缓存在重排时释放，限制高分屏占用。
  function typeset(family) {
    const cache = new Map(), widths = new Map();
    const font = '900 '+pxSize+'px '+family;
    const density = 2;
    // 依可见面积限制缓存，最多保留约 16 MiB 像素。长时间播放也不会缓存整份名册。
    const budget = Math.min(4*1024*1024,Math.max(1024*1024,(w+460)*unit*29));
    let pixels=0;
    ctx.font=font;
    function word(text,href) {
      let width=0;
      const letters=Array.from(text, ch=>{
        if (!widths.has(ch)) widths.set(ch,ctx.measureText(ch).width);
        const advance=widths.get(ch);
        const letter={text:ch,x:width+advance/2,width:advance};
        width+=advance;
        return letter;
      });
      return {text,href,width,letters};
    }
    function bitmap(part,color) {
      const key=color+part.text;
      if (cache.has(key)) {
        const cell=cache.get(key);
        cache.delete(key);
        cache.set(key,cell);
        return cell;
      }
      const cell=document.createElement('canvas');
      cell.width=Math.ceil((part.width+6)*density);
      cell.height=Math.ceil(pxSize*1.6*density);
      const pen=cell.getContext('2d');
      pen.scale(density,density);
      pen.fillStyle=color;
      if (part.separator) {
        // 和页眉沿用同一种四角星。直接画轮廓，避免首次绘制时遍历系统字体寻找符号。
        pen.translate(cell.width/density/2,cell.height/density/2);
        pen.scale(pxSize/28,pxSize/28);
        pen.fill(new Path2D('M0 -11Q1.7 -1.7 11 0Q1.7 1.7 0 11Q-1.7 1.7 -11 0Q-1.7 -1.7 0 -11Z'));
      } else {
        pen.font=font;
        pen.textAlign='center';
        const y=cell.height/density/2+pxSize*.36;
        if (part.letters) {
          for (const g of part.letters) pen.fillText(g.text,g.x+3,y);
        } else pen.fillText(part.text,part.width/2+3,y);
      }
      pixels+=cell.width*cell.height;
      while (cache.size && (cache.size>=200 || pixels>budget)) {
        const oldest=cache.keys().next().value, old=cache.get(oldest);
        pixels-=old.width*old.height;
        cache.delete(oldest);
      }
      cache.set(key,cell);
      return cell;
    }
    function draw(part,x,y,s,color) {
      const img=bitmap(part,color);
      const width=img.width/density*s, height=img.height/density*s;
      ctx.drawImage(img,x-(part.width/2+3)*s,y-height/2,width,height);
    }
    return {word,draw};
  }

  function layout(now) {
    layoutFrame=0;
    const css=getComputedStyle(arch);
    const px=prop=>parseFloat(css.getPropertyValue(prop));
    left=px('--lane-x');
    narrow=px('--lane-w');
    w=canvas.clientWidth;
    h=canvas.clientHeight;
    if (!w || !h) return;
    const nav=plates[0].parentElement;
    top=nav.offsetTop;
    unit=nav.getBoundingClientRect().height/6;
    pxSize=unit*.50;
    const x0=px('--x0'), inset=x0-left-narrow*6;
    const room=parseFloat(getComputedStyle(document.querySelector('.hero-body')).paddingTop);
    const y=Math.min(.85,(room+2)/(h-1-top-unit*6));
    const limit=Math.sqrt(y*(2-y));
    const desired=w<=1000?36:Math.min(132,w*.094);
    cx=x0+Math.min(desired,inset*limit/(1-limit));
    ratio=Math.min(2,window.devicePixelRatio||1);
    canvas.width=Math.round(w*ratio);
    canvas.height=Math.round(h*ratio);
    ctx.setTransform(ratio,0,0,ratio,0,0);
    const {word,draw}=typeset(css.getPropertyValue('--disp'));
    const star={text:'',width:pxSize,separator:true};
    active=-1;
    hot=pointer=null;
    canvas.style.cursor='';
    tracks=rows.map((row,i)=>{
      let length=0;
      const words=row.map(([text,href])=>{
        const item=word(text,href);
        item.start=length;
        length+=item.width+2*pxSize;
        return item;
      });
      const t={i,words,length,star,draw,grow:0,offset:0,color:css.getPropertyValue('--c'+i).trim()};
      shape(t,top+i*unit,unit);
      return t;
    });
    render();
    stamp=now; // 同一帧的动画回调不再重绘。
    arch.classList.add('painted');
  }
  function relayout() {
    if (!layoutFrame) layoutFrame=requestAnimationFrame(layout);
  }

  function letter(t,g,x,color) {
    if (g.text===' ' || x < -t.fade || x>w-cx+pxSize) return;
    const line=t.y+t.height/2;
    if (x>=0) {
      t.draw(g,cx+x,line,t.scale,color);
      return;
    }
    const p=bend(t,-x);
    ctx.save();
    ctx.globalAlpha=Math.max(0,Math.min(1,(t.fade+x)/(t.fade*.35)));
    ctx.translate(p.x,p.y);
    ctx.rotate(p.angle);
    t.draw(g,0,0,t.scale*p.scale,color);
    ctx.restore();
  }

  // 反色区域只覆盖当前词，经过弯道时用同一条路径裁切两端。
  function highlight(t,a,b) {
    ctx.fillStyle='#000';
    if (a>=0) {
      ctx.fillRect(cx+a,t.y,b-a,t.height);
      return;
    }
    ctx.save();
    ctx.clip(t.path);
    ctx.strokeStyle='#000';
    ctx.lineWidth=t.height*2;
    ctx.lineJoin='round';
    ctx.beginPath();
    for(let x=Math.max(a,-t.fade);x<Math.min(b,0);x+=6) {
      const p=bend(t,-x);
      ctx.lineTo(p.x,p.y);
    }
    if(b<0) {
      const p=bend(t,-b);
      ctx.lineTo(p.x,p.y);
    } else ctx.lineTo(cx+b,t.y+t.height/2);
    ctx.stroke();
    ctx.restore();
  }

  function print(t) {
    if (!t.length) return;
    const {words,offset,scale,length,fade}=t;
    // 二分到首个可见词，人数和历届记录增加时不遍历整条带子。
    const start=offset-fade/scale;
    const cycle=Math.floor(start/length);
    const local=start-cycle*length;
    let j=0, high=words.length;
    while(high-j>1) {
      const mid=(j+high)>>1;
      if (words[mid].start<=local) j=mid;
      else high=mid;
    }
    let x=(words[j].start+cycle*length-offset)*scale;
    const gap=pxSize*scale;
    while (x<w-cx+gap*.5) {
      const item=words[j], end=x+item.width*scale;
      const selected=hot && hot.track===t && hot.item===item && hot.at>=x-.5*gap && hot.at<=end+.5*gap;
      const color=selected?t.color:'#000';
      if(selected) highlight(t,x-.45*gap,end+.45*gap);
      if(x>=0) {
        t.draw(item,cx+(x+end)/2,t.y+t.height/2,scale,color);
      } else if (end>=-fade) {
        for(const g of item.letters) letter(t,g,x+g.x*scale,color);
      }
      letter(t,t.star,end+gap,'#000');
      x=end+2*gap;
      j=(j+1)%words.length;
    }
  }

  function render() {
    ctx.clearRect(0,0,w,h);
    for (const t of tracks) {
      ctx.fillStyle=ctx.strokeStyle=t.color;
      ctx.lineWidth=.65;
      ctx.fill(t.path);
      ctx.stroke(t.path);
    }
    tracks.forEach(print);
  }

  // 将鼠标投回字带中心线。弯道很细时只有整栏入口，避免误选具体内容。
  function locate(x,y) {
    const t=tracks.find(row=>ctx.isPointInPath(row.path,x*ratio,y*ratio));
    if (!t) return null;
    let at=x-cx;
    if (at<0) {
      const angle=Math.atan2(-at/t.rx,(h-1-y)/t.ry);
      const p=t.points[Math.min(steps,Math.round(angle*steps*2/Math.PI))];
      at=-p.d+((x-p.x)*Math.cos(p.angle)+(y-p.y)*Math.sin(p.angle))/p.scale;
      if (p.scale<.5 || -at>t.fade*.8) return {track:t,at};
    }
    const distance=t.offset+at/t.scale;
    const local=distance-Math.floor(distance/t.length)*t.length;
    const pad=pxSize*.45;
    const item=local>=t.length-pad?t.words[0]
      :t.words.find(v=>local>=v.start-pad && local<=v.start+v.width+pad);
    return {track:t,item,at};
  }

  function hover(hit,index=-1) {
    active=hit?hit.track.i:index;
    hot=hit?.item?hit:null;
    const cursor=hit?'pointer':'';
    if (canvas.style.cursor!==cursor) canvas.style.cursor=cursor;
    if (!playing && visible && !document.hidden) render();
  }
  function readPointer() {
    hoverFrame=0;
    if (!pointer) return;
    hover(locate(pointer.x,pointer.y));
    pointer=null;
  }
  function clear() {
    if (!pointer && active===-1 && !hot) return;
    pointer=null;
    hover(null);
  }
  // 部分 WebKit 版本把一次点按合成为鼠标 click。保留触摸来源，手机只进栏目。
  let lastTouch=-Infinity;
  const markTouch=()=>{ lastTouch=performance.now(); };
  canvas.addEventListener('touchstart',markTouch,{passive:true});
  canvas.addEventListener('pointerdown',ev=>{ if (ev.pointerType==='touch') markTouch(); });
  canvas.addEventListener('pointermove',ev=>{
    if (ev.pointerType!=='mouse' || performance.now()-lastTouch<850) return;
    pointer={x:ev.offsetX,y:ev.offsetY};
    // 播放中由动画帧合并同一帧内的鼠标事件。
    if (!playing && !hoverFrame) hoverFrame=requestAnimationFrame(readPointer);
  });
  canvas.addEventListener('pointerleave',clear);
  canvas.addEventListener('pointercancel',clear);
  plates.forEach((a,i)=>{
    a.addEventListener('pointerenter',ev=>{ if (ev.pointerType==='mouse') hover(null,i); });
    a.addEventListener('pointerleave',clear);
    a.addEventListener('focus',()=>{ if (a.matches(':focus-visible')) hover(null,i); });
    a.addEventListener('blur',clear);
  });
  canvas.addEventListener('click',ev=>{
    const hit=locate(ev.offsetX,ev.offsetY);
    if (!hit) return;
    const touch=ev.pointerType==='touch' || performance.now()-lastTouch<850 ||
      (!ev.pointerType && matchMedia('(hover: none)').matches);
    const href=(!touch && hit.item?.href) || plates[hit.track.i].getAttribute('href');
    clear();
    if (ev.metaKey || ev.ctrlKey || href.startsWith('https://')) {
      window.open(href,'_blank','noopener');
    } else {
      location.assign(href);
    }
  });
  // 滚走、切换标签或打开其他窗口时，释放悬停，防止返回时还停在旧词上。
  window.addEventListener('scroll',()=>{if (active!==-1 || pointer) clear();},{passive:true});
  window.addEventListener('blur',clear);

  function grow(dt) {
    let total=0, changed=false;
    for (const t of tracks) {
      const target=+(t.i===active);
      if (target!==t.grow) {
        t.grow+=Math.sign(target-t.grow)*Math.min(Math.abs(target-t.grow),dt*5.5);
        changed=true;
      }
      total+=1+.62*t.grow;
    }
    if (!changed) return;
    let y=top;
    for (const t of tracks) {
      const height=unit*6*(1+.62*t.grow)/total;
      // 围绕鼠标所在的字放大，点击目标不会滑走。
      const pivot=hot?.track===t?hot.at:Math.max(0,hot?.at||0);
      t.offset+=pivot*(1/t.scale-unit/height);
      shape(t,y,height);
      y+=height;
    }
  }

  function frame(t) {
    if (!playing) return;
    if (t-stamp>=1000/30-1) {
      const dt=stamp?Math.min(70,t-stamp)/1000:0;
      stamp=t;
      readPointer();
      grow(dt);
      for (const row of tracks) {
        if (row.i!==active && row.length) {
          row.offset=(row.offset+dt*(23+row.i%3*3))%row.length;
        }
      }
      render();
    }
    request=requestAnimationFrame(frame);
  }
  // 只在首次滚入时展开。暂停、键盘聚焦和系统减少动态效果时始终显示完整标题。
  const root = document.documentElement;
  if (window.IntersectionObserver && !paused) {
    const reveal = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        const band=entry.target;
        if (!entry.isIntersecting && entry.boundingClientRect.top>0) {
          band.classList.add('wait');
          return;
        }
        band.classList.add('in');
        reveal.unobserve(band);
      });
    }, {rootMargin:'0px 0px 32px'});
    document.querySelectorAll('.band').forEach(band=>reveal.observe(band));
  }
  function update() {
    root.classList.toggle('motion-off',paused);
    pause.setAttribute('aria-pressed',String(paused));
    pause.textContent = paused ? '播放动画' : '暂停动画';
    const next = !paused && visible && !document.hidden;
    if (!next && playing) {
      canvas.style.cursor='';
      active=-1;
      pointer=hot=null;
      grow(1);
      if (visible && !document.hidden) render();
    }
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
  if (window.ResizeObserver) {
    new ResizeObserver(()=>{
      if (w!==canvas.clientWidth || h!==canvas.clientHeight) relayout();
    }).observe(canvas);
  } else window.addEventListener('resize',relayout);
  relayout();
  if (document.fonts?.status==='loading') document.fonts.ready.then(relayout);
  pause.hidden = false;
  update();
})();
