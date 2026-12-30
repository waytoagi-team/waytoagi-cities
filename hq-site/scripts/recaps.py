"""城市回顾与图片索引。只将有对应活动、通过公开检查的内容写进页面。"""
import hashlib
from html import escape as esc
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
RECAPS = json.loads((ROOT / 'data/city_recaps.json').read_text('utf-8'))
NOTES = RECAPS['cities']
ALBUM = json.loads((ROOT / 'data/city_photos.json').read_text('utf-8'))
IMAGES = ALBUM['files']
KINDS = {'g': '现场合影', 'c': '围坐交流', 'e': '会场全景', 'w': '动手创作',
         'b': '现场展位', 't': '台上分享', 'v': '作品展示'}


def validate(cities, editions, current):
    booked = {str(ed['no']): set(ed.get('cities') or []) for ed in editions}
    known = {c['slug']: c['name'] for c in cities}
    used = set()
    for slug, rounds in NOTES.items():
        for number, row in rounds.items():
            if known.get(slug) not in booked.get(number, set()):
                raise SystemExit(f'该期没有对应城市：{slug} / {number}')
            if re.search(r'1[3-9]\d{9}|https?://|微信号|二维码|[0-9]+\s*岁|@', json.dumps(row, ensure_ascii=False)):
                raise SystemExit(f'回顾中含未核实的联系方式、年龄或链接：{slug} / {number}')
            if any(not work.get('title') or not work.get('description') for work in row.get('works', [])):
                raise SystemExit(f'作品缺标题或简介：{slug} / {number}')
            for key in row.get('photos', []):
                if key not in IMAGES or not re.fullmatch(r'[a-z][a-z0-9-]*/[a-z0-9-]+', key):
                    raise SystemExit(f'未收录现场图片：{key}')
                used.add(key)
    if set(IMAGES) != used:
        raise SystemExit('现场图片索引与参与记录不一致')
    for pic in (current or {}).get('photos', []):
        if not pic.get('caption', '').strip() or pic['photo'] not in entry(pic['city'], current['no'], cities).get('photos', []):
            raise SystemExit(f'首页照片须来自当期本城回顾：{pic["city"]}')
    checked = set()
    for key, photo in IMAGES.items():
        if photo['kind'] not in KINDS:
            raise SystemExit(f'现场照片缺少分类：{key}')
        for prefix, suffix, w, h in [('', '', 1280, 1280), ('thumb_', 's', 640, 420)]:
            name = key + suffix + '.webp'
            checked.add(name)
            f = ROOT / 'assets/photos' / name
            if not (0 < photo[prefix + 'width'] <= w and 0 < photo[prefix + 'height'] <= h
                    and f.stat().st_size <= 1024 * 1024
                    and hashlib.sha256(f.read_bytes()).hexdigest() == photo[prefix + 'sha256']):
                raise SystemExit(f'现场图与已核实版本不一致：{name}')
    if checked != {p.relative_to(ROOT / 'assets/photos').as_posix()
                   for p in (ROOT / 'assets/photos').rglob('*') if p.is_file() and not p.name.startswith('.')}:
        raise SystemExit('图片目录中有未登记文件')


def entry(name, number, cities):
    slug = next((c['slug'] for c in cities if c['name'] == name), None)
    return NOTES.get(slug, {}).get(str(number), {})


def image(key, alt, root, *, card=False):
    meta = IMAGES[key]
    src = root + 'assets/photos/' + key
    description = esc(alt)
    img = (f'<img loading="lazy" decoding="async" src="{src}s.webp" width="{meta["thumb_width"]}"'
           f' height="{meta["thumb_height"]}" alt="{description}">')
    if card:
        return img
    return (f'<a class="photo" href="{src}.webp" data-zoom aria-label="放大照片，{description}">'
            f'{img}</a>')


def gallery(city, no, row, *, lead=False):
    keys = row.get('photos', [])
    if not keys:
        return ''
    label = f'第 {no} 期' if str(no).isdigit() else '番外'
    items = []
    for key in keys:
        kind = KINDS[IMAGES[key]['kind']]
        where = '广州、佛山联合会场' if city in ['广州', '佛山'] and str(no) in ['27', '28'] else city
        items.append(image(key, f'{where} · {label} · {kind}', '../'))
    if lead:
        action = (f'<button type="button" class="text-link" data-open-album hidden>看本场 {len(keys)} 张照片 →</button>'
                  if len(keys) > 1 else '')
        return f'<div class="report-gallery lead-photo">{items[0]}{action}<div hidden>{"".join(items[1:])}</div></div>'
    return '<div class="report-gallery">' + ''.join(items) + '</div>'


def writeup(row, *, places=True, hosts=()):
    parts = []
    if places and row.get('venues'):
        parts.append(f'<p class="where">{esc("、".join(row["venues"]))}</p>')
    if hosts:
        parts.append(f'<p class="where">组织者　{esc("、".join(hosts))}</p>')
    parts.extend(f'<p>{esc(s)}</p>' for s in row.get('moments', []))
    items = []
    for w in row.get('works', []):
        credit = ' · '.join(esc(w[k]) for k in ('author', 'award') if w.get(k))
        by = f'<span>{credit}</span>' if credit else ''
        items.append(f'<li><b>{esc(w["title"])}</b>{by}<p>{esc(w["description"])}</p></li>')
    if items:
        works = f'<ul class="local-works">{"".join(items)}</ul>'
        parts.append(f'<details class="work-notes"><summary>看 {len(items)} 件作品</summary>{works}</details>'
                     if len(items) > 1 else works)
    return '<div class="report-text">' + ''.join(parts) + '</div>' if parts else ''
