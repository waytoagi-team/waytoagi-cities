"""城市索引、分期浏览和城市页摘要。只读站内已核实的分期记录。"""
from collections import Counter
from html import escape as esc
import json
from pathlib import Path

import recaps

POINTS = json.loads((Path(__file__).resolve().parent.parent / 'data/city_points.json').read_text())


def label(number):
    return f'第 {number} 期' if str(number).isdigit() else '番外'


def round_id(number, latest):
    return 'local-current' if number == latest else f'city-round-{number}'


def picture(slug, rounds, *, earlier=False):
    """优先使用最近的横幅合影，详情页尽量和本期会场照片错开。"""
    notes = recaps.NOTES.get(slug, {})
    choices = []
    for order, ed in enumerate(reversed(rounds)):
        num = str(ed['no'])
        photos = notes.get(num, {}).get('photos', [])
        for key in photos:
            info = recaps.IMAGES[key]
            # 横图适合宽屏，合影之后优先交流和动手创作。
            rank = {'g': 0, 'c': 1, 'w': 1, 'e': 2, 't': 3}.get(info['kind'], 4)
            rank += 6 * (info['height'] > info['width'])
            rank += 3 * (earlier and order == 0 and len(rounds) > 1)
            choices.append((rank + order // 5, order, key, ed))
    if choices:
        _, _, key, ed = min(choices, key=lambda x: x[:2])
        return ed, key
    return None


def summary(c, rounds, first, days):
    if not rounds:
        return '查看近期活动，登记进群，认识同城伙伴。'
    name = c['name']
    history = recaps.NOTES.get(c['slug'], {})
    last = rounds[-1]
    latest = days(last, name)[0].split('-')
    date = f'{int(latest[0])} 年 {int(latest[1])} 月'
    if len(latest) == 3:
        date += f' {int(latest[2])} 日'
    line = f'{name}从 {first}开始参加全国切磋大会。' if len(rounds) > 1 else ''
    places = history.get(str(last['no']), {}).get('venues', [])
    if len(rounds) == 1:
        line += f'{date}，{name}首次参加全国切磋大会，主题是「{last["theme"]}」。'
    elif len(places) == 1 and len(places[0]) < 32:
        line += f'{date}，大家在{places[0]}参加了「{last["theme"]}」。'
    else:
        line += f'最近一次参加的是 {date}举办的「{last["theme"]}」。'
    venues = Counter(v for ed in rounds for v in set(history.get(str(ed['no']), {}).get('venues', [])))
    if venues:
        place, count = min(venues.items(), key=lambda x: (-x[1], x[0]))
        if count >= 3 and len(place) <= 22 and place not in line:
            line += f'其中有 {count} 期在{place}举办。'
    return esc(line)


def hero(c, rounds, latest, days):
    shot = picture(c['slug'], rounds, earlier=True)
    if not shot:
        return ''
    ed, key = shot
    number, name = ed['no'], c['name']
    if number == latest and not any(recaps.NOTES.get(c['slug'], {}).get(str(ed['no']), {}).get('photos')
                                     for ed in rounds[:-1]):
        return ''
    info = recaps.IMAGES[key]
    event = '广州、佛山联合会场' if name in ('广州', '佛山') and number in (27, 28) else f'{name}场'
    when = '、'.join(day.replace('-', '.') for day in days(ed, name))
    caption = f'{event} · {label(number)} · {when}'
    alt = f'{event} · {label(number)} · {recaps.KINDS[info["kind"]]}'
    src = f'../assets/photos/{key}'
    return f'''<figure class="city-cover report-gallery">
        <a href="{src}.webp" data-zoom aria-label="放大照片，{esc(alt)}">
          <img width="{info["width"]}" height="{info["height"]}" decoding="async" fetchpriority="high"
            src="{src}s.webp" srcset="{src}s.webp {info["thumb_width"]}w, {src}.webp {info["width"]}w"
            sizes="(max-width:760px) 86vw, (max-width:1500px) 52vw, 900px" alt="{esc(alt)}"></a>
        <figcaption><a href="#{round_id(number, latest)}">{esc(caption)} ↘</a></figcaption>
      </figure>'''


def selected_works(c, rounds, latest):
    history = recaps.NOTES.get(c['slug'], {})
    cards = []
    for ed in reversed(rounds):
        number = ed['no']
        for idx, work in enumerate(history.get(str(number), {}).get('works', [])):
            source = ' · '.join(esc(work[k]) for k in ('award', 'author') if work.get(k))
            prefix = f'{source} · ' if source else ''
            anchor = f' id="work-{number}"' if not idx else ''
            cards.append(f'''<li{anchor}><a href="#{round_id(number, latest)}">
              <h3>{esc(work["title"])}</h3><p>{esc(work["description"])}</p>
              <span>{prefix}{label(number)} ↗</span></a></li>''')
    if not cards:
        return ''
    return f'''<section id="local-works" class="made-here">
        <div class="subhead"><h2>{esc(c["name"])}的作品</h2><span class="muted">点作品，回看当期现场</span></div>
        <ul>{"".join(cards)}</ul></section>'''


def card_line(slug):
    recent = list(reversed(recaps.NOTES.get(slug, {}).values()))
    for row in recent:
        titles = [w['title'] for w in row.get('works', []) if len(w['title']) <= 20]
        if titles:
            return '做过' + ''.join(f'《{esc(n)}》' for n in titles[:2])
    place = next((v for row in recent for v in row.get('venues', []) if len(v) <= 24), None)
    return f'曾在{esc(place)}相聚' if place else ''


def nearby(c, cities, count, first, card_image):
    """使用与城市选择器相同的示意坐标推荐邻近城市，不作里程或通行承诺。"""
    slug = c['slug']
    if slug in POINTS:
        home = POINTS[slug]

        def distance(other):
            pt = POINTS[other['slug']]
            return ((pt['x'] - home['x']) * 1.36) ** 2 + (pt['y'] - home['y']) ** 2

        group = sorted((other for other in cities if other['slug'] != slug and other['slug'] in POINTS),
                       key=distance)[:4]
        title = '附近的城市'
    else:
        group = [other for other in cities if other['slug'] != slug and other['slug'] not in POINTS
                 and other['region'] == c['region']][:4]
        title = '更多海外城市' if c['region'].endswith('海外') else '同一区域的城市'
    if not group:
        return ''
    links = []
    for other in group:
        s, name = other['slug'], other['name']
        photo = card_image(other)
        meta = f'{count[name]} 期 · {first(name)}起' if count.get(name) else '查看城市页'
        links.append(f'<li><a href="../{s}/index.html">{photo}<span><b>{esc(name)}</b>'
                     f'<small>{meta}</small></span></a></li>')
    return f'''<section class="other-cities"><div class="subhead"><h2>{title}</h2>
      <a class="text-link" href="../all/index.html">全部城市 →</a></div>
      <ul>{"".join(links)}</ul></section>'''


def strip(rounds, *, local=None, latest=None, event_title=None, photo_hint='有照片'):
    """全国页选期，本地页只链接到实际收录的期次。"""
    lines = {}
    for ed in rounds:
        no = ed['no']
        mark = str(no) if isinstance(no, int) else '+'
        title = esc(event_title(ed) if event_title else label(no) + ' · ' + ed['theme'])
        if local is None:
            cell = (f'<button type="button" data-trip="{no}" aria-pressed="false"'
                    f' title="{title}" aria-label="{title}">{mark}</button>')
        elif local['name'] in ed['cities']:
            pictures = recaps.NOTES.get(local['slug'], {}).get(str(no), {}).get('photos')
            css = ' class="has-scene"' if pictures else ''
            hint = ' · ' + esc(photo_hint) if pictures else ''
            cell = (f'<a href="#{round_id(no, latest)}"{css} title="{title}"'
                    f' aria-label="{title}{hint}">{mark}</a>')
        else:
            cell = f'<span aria-hidden="true">{mark}</span>'
        lines.setdefault(ed['date'][:4], []).append(cell)
    years = ''.join(f'<div><b>{year}</b><div>{"".join(cells)}</div></div>' for year, cells in lines.items())
    return f'<div class="round-strip">{years}</div>'


def trip_data(rounds, by_name):
    """数据仅含城市短地址和已选照片的键。播放期间不创建图片请求。"""
    data = {}
    for ed in rounds:
        k = str(ed['no'])
        slugs = [by_name[c]['slug'] for c in ed['cities']]
        pictures, seen = [], set()
        for slug in slugs:
            keys = recaps.NOTES.get(slug, {}).get(k, {}).get('photos', [])
            if not keys or keys[0] in seen:
                continue
            key = keys[0]
            seen.add(key)
            pictures.append([slug, key])
        pictures.sort(key=lambda item: (recaps.IMAGES[item[1]]['kind'] != 'g',
                                       recaps.IMAGES[item[1]]['height'] > recaps.IMAGES[item[1]]['width']))
        date = ed['date'] + (f'-{ed["day"]:02d}' if ed.get('day') else '')
        data[k] = {'name': label(k) + ' · ' + ed['theme'], 'date': date.replace('-', '.'),
                   'cities': slugs, 'photos': pictures[:6]}
    return data
