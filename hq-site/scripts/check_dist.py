"""离线检查总部站：页面、锚点、本地素材、站点地图及主站读取的公开 HTML。"""
from collections import Counter
import chrome
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
DIST = REPO / 'hq'
bad = []


def data(name):
    return json.loads((ROOT / 'data' / (name + '.json')).read_text(encoding='utf-8'))


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.ids = Counter()
        self.refs = []
        self.aria = []
        self.nav = None
        self.primary = []
        self.shortcuts = set()
        self.maps = []
        self.choices = []
        self.atlas_links = set()
        self.people = []
        self.rank = []
        self.wall = []
        self.wall_counts = []
        self.details = Counter()
        self.profile = self.in_log = None
        self.ribbons = None
        self.reading_ribbons = False
        self.mapping = False
        self.canonical = ''
        self.h1 = 0
        self.cards = {}
        self.lang = ''
        self.localized_people = []
        self.language_links = set()
        self.classes = Counter()
        self.images = 0
        self.feed((DIST / path).read_text(encoding='utf-8'))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'html':
            self.lang = attrs.get('lang')
        if tag == 'li' and 'data-id' in attrs:
            self.localized_people.append((attrs['data-id'], int(attrs['data-count']), int(attrs['data-recent'])))
        if tag == 'link' and attrs.get('rel') == 'alternate':
            self.language_links.add((attrs.get('hreflang'), attrs.get('href')))
        names = (attrs.get('class') or '').split()
        self.classes.update(names)
        if 'id' in attrs:
            self.ids[attrs['id']] += 1
        for key in ('href', 'src', 'poster'):
            if attrs.get(key):
                self.refs.append(attrs[key])
        for key in ('aria-controls', 'aria-labelledby', 'aria-describedby', 'for'):
            self.aria.extend((attrs.get(key) or '').split())
        if tag == 'nav':
            self.nav = attrs.get('id')
        if tag == 'option' and 'data-recent' in attrs:
            self.choices.append((attrs.get('value'), attrs.get('data-recent'), bool(attrs.get('data-people'))))
        if tag == 'article' and 'person' in names:
            self.people.append((attrs['data-where'], attrs['data-person'], attrs['data-role'], attrs['id']))
            self.profile = attrs['id']
            self.rank.append((int(attrs['data-count']), int(attrs['data-last']), int(attrs['data-recent'])))
        if tag == 'details' and 'host-log' in names:
            self.in_log = self.profile
        if tag == 'a':
            if self.nav == 'top-links':
                self.primary.append((attrs.get('data-page'), attrs.get('href')))
            if self.nav == 'quick-nav':
                self.shortcuts.add(attrs.get('href'))
            if self.in_log:
                self.details[self.in_log] += 1
            if 'data-wall-id' in attrs:
                self.wall_counts.append(int(attrs['data-count']))
                self.wall.append(attrs['data-wall-id'])
            if 'data-extra' in attrs:
                self.atlas_links.add(attrs['data-extra'])
            if not attrs.get('href'):
                bad.append(f'{self.path} 空链接')
            if 'city-card' in names:
                self.cards[attrs.get('data-city')] = (attrs.get('data-region'), attrs.get('href'))
        if tag == 'img':
            self.images += 1
            if 'alt' not in attrs:
                bad.append(f'{self.path} 缺少图片说明')
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical = attrs.get('href')
        if tag == 'script' and 'data-city-map' in attrs:
            self.mapping = True
            self.maps.append('')
        if tag == 'script' and attrs.get('id') == 'ribbons':
            self.reading_ribbons = True
            self.ribbons = ''
        if tag == 'h1':
            self.h1 += 1

    def handle_endtag(self, tag):
        if tag == 'nav':
            self.nav = None
        if tag == 'article':
            self.profile = None
        if tag == 'details':
            self.in_log = None
        if tag == 'script':
            self.mapping = self.reading_ribbons = False

    def handle_data(self, text):
        if self.mapping:
            self.maps[-1] += text
        if self.reading_ribbons:
            self.ribbons += text


def check_link(source, ref):
    url = urlsplit(ref)
    if url.scheme in ('https', 'mailto', 'data'):
        return
    if url.scheme or url.netloc or ref.startswith('/'):
        bad.append(f'{source} 不允许的协议或绝对路径 {ref}')
        return
    path = unquote(url.path)
    file = DIST / source
    target = (file.parent / path).resolve() if path else file.resolve()
    if not target.is_relative_to(DIST):
        bad.append(f'{source} 跳出 hq 目录 {ref}')
        return
    rel = target.relative_to(DIST)
    if rel.parts and rel.parts[0] == 'kit':
        # 整站构建时复制 kit。
        target = REPO / rel
    if not target.is_file():
        bad.append(f'{source} 文件不存在 {ref}')
    elif url.fragment and (rel not in pages or unquote(url.fragment) not in pages[rel].ids):
        bad.append(f'{source} 锚点不存在 {ref}')


cities = data('cities')['cities']
editions = data('editions')
current = data('current_edition') if (ROOT / 'data/current_edition.json').exists() else {}
base = data('site')['base_url'].rstrip('/')
expected = {Path(folder) / 'index.html' for folder in ['', 'all', 'rules', 'join', 'organizers',
                                                       *(c['slug'] for c in cities)]}
languages = set(chrome.LANGS) - {'zh'}
expected.update(Path(lang) / slug / 'index.html' for lang in languages for slug in chrome.TRANSLATED)
pages = {f.relative_to(DIST): Page(f.relative_to(DIST)) for f in DIST.rglob('*.html')}
if expected != set(pages):
    sys.exit(f'城市与页面不一致，缺失或多余的路径有 {sorted(expected.symmetric_difference(pages))}')
expected_map = {(c['name'], c['slug'], c['region']) for c in cities}
urls = set()
for path, page in pages.items():
    lang = path.parts[0] if path.parts[0] in languages else 'zh'
    rel = Path(*path.parts[1:]) if lang != 'zh' else path
    if page.lang != ('zh-CN' if lang == 'zh' else lang):
        bad.append(f'{path} 页面语言不一致')
    translated_page = rel.as_posix().removesuffix('index.html')
    if translated_page in chrome.TRANSLATED:
        translations = {(k, base + '/' + ('' if k == 'zh' else k + '/') + translated_page) for k in chrome.LANGS}
        if page.language_links != translations:
            bad.append(f'{path} 多语种页面关联不完整')
    prefix = '' if rel == Path('index.html') else '../'
    home = prefix + 'index.html' if prefix else ''
    tabs = [('all', prefix + 'all/index.html'), ('people', prefix + 'organizers/index.html'),
            ('edition', home + ('#edition' if current else '#history'))]
    if current:
        tabs.append(('history', home + '#history'))
    tabs.extend([('rules', prefix + 'rules/index.html'), ('join', prefix + 'join/index.html')])
    if page.primary != tabs:
        bad.append(f'{path} 常用导航有遗漏或指向错误')
    shortcuts = {prefix + 'join/index.html#' + key for key in ('organizer', 'signup', 'report', 'result')}
    shortcuts.add(home + '#history')
    if not shortcuts <= page.shortcuts:
        bad.append(f'{path} 快捷入口不完整')
    for ref in page.refs:
        check_link(path, ref)
    for key, count in page.ids.items():
        if not key or count != 1:
            bad.append(f'{path} 空或重复的 id {key!r}')
    for ref in page.aria:
        if ref not in page.ids:
            bad.append(f'{path} 无法关联的控件或标题 {ref!r}')
    if page.h1 != 1 or page.canonical != base + '/' + path.as_posix().removesuffix('index.html'):
        bad.append(f'{path} 标题或规范地址有误')
    urls.add(page.canonical)
    if lang != 'zh':
        if rel == Path('all/index.html'):
            for city in cities:
                slug = city['slug'] + '/'
                route = ('../' if slug in chrome.TRANSLATED else '../../') + slug + 'index.html'
                if page.cards.get(city['name']) != (city['region'], route):
                    bad.append(f'{path} 缺少对应城市页面 {slug}')
        if rel == Path('organizers/index.html'):
            cn = pages[rel]
            if page.localized_people != [(v[3], r[0], r[2]) for v, r in zip(cn.people, cn.rank)]:
                bad.append(f'{path} 组织者或排序与中文版不一致')
        if rel == Path('index.html') and any(f'round-{row["no"]}' not in page.ids for row in data('editions')):
            bad.append(f'{path} 历届回顾有缺漏')
        continue
    if len(page.maps) != 1:
        bad.append(f'{path} data-city-map 应恰好出现一次')
    else:
        directory = json.loads(page.maps[0])
        actual = {(c['name'], c['slug'], c['region']) for c in directory}
        if expected_map != actual or len(directory) != len(cities):
            bad.append(f'{path} 搜索数据与城市名册不一致')

for f in DIST.rglob('*.css'):
    for ref in re.findall(r'url\(\s*[\'"]?([^\'")]+)', f.read_text(encoding='utf-8')):
        check_link(f.relative_to(DIST), ref)
sitemap = ET.parse(DIST / 'sitemap.xml')
locations = [node.text for node in sitemap.findall('.//{*}loc')]
if set(locations) != urls or len(locations) != len(pages):
    bad.append('站点地图和页面规范地址不一致')

home = pages[Path('index.html')]
directory = pages[Path('all/index.html')]
people = pages[Path('organizers/index.html')]
expected_cards = {c['name']: (c['region'], f'../{c["slug"]}/index.html') for c in cities}
if directory.cards != expected_cards or directory.classes['city-card'] != len(cities):
    bad.append('全部城市列表与城市配置不一致')
if home.classes['edition-row'] != len(editions):
    bad.append('首页的历届记录数量不一致')
for ed in editions:
    if 'round-' + str(ed['no']) not in home.ids:
        bad.append(f'历届缺少第 {ed["no"]} 期入口')
ribbons = json.loads(home.ribbons or '[]')
if len(ribbons) != 6 or not all(ribbons):
    bad.append('首页彩带应有 6 个非空栏目')
else:
    for lane in ribbons:
        for label, href in lane:
            if not label.strip() or not href:
                bad.append('彩带文字或链接为空')
            check_link(Path('index.html'), href)
    if [href.partition('#')[2] for _, href in ribbons[1]] != home.wall:
        bad.append('伙伴彩带和首页组织者顺序不一致')
    if [href for _, href in ribbons[2]] != ['#round-' + str(ed['no']) for ed in reversed(editions)]:
        bad.append('历届彩带和活动存档不一致')
venues = current.get('venues', [])
recent = {v['city'] for v in venues}
if sorted(home.choices) != sorted((c['slug'], str(int(c['name'] in recent)), bool(c['organizers'])) for c in cities):
    bad.append('选城列表、本期城市或组织者筛选与城市资料不一致')
if set(data('city_points')) != {c['slug'] for c in cities} - home.atlas_links:
    bad.append('城市点位和文字入口未覆盖全部城市')
if (home.classes['cr'] != len(venues) or home.classes['cr-city'] != len(venues)
        or home.classes['cr-names'] != sum(bool(v['organizers']) for v in venues)):
    bad.append('会场或署名数量不一致')
if people.classes['region'] or people.classes['honor'] != 1:
    bad.append('全国组织者应在同一份名单中展示')
if home.wall != [row[3] for row in people.people]:
    bad.append('首页与全国名单的组织者或顺序不一致')
rank = [(count, day) for count, day, _ in people.rank]
if rank != sorted(rank, reverse=True) or [n for n, _ in rank] != home.wall_counts:
    bad.append('全国名单和首页须按举办场次、最近日期降序排列')
if sorted(row[2] for row in people.rank) != list(range(len(rank))):
    bad.append('本期展示顺序重复或缺失')
permanent = sum(len(c['organizers']) for c in cities)
today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
held = [v for v in venues if (v.get('date') or current['date']) <= today]
if sum(row[2] == 'city' for row in people.people) != permanent:
    bad.append('城市组织者人数不一致')
if any(row[0] not in {c['name'] for c in cities} for row in people.people):
    bad.append('全国名单中有未知城市')
for city in cities:
    city_page = pages[Path(city['slug']) / 'index.html']
    name = city['name']
    listed = [row for row in people.people if row[0] == name]
    if city_page.people != listed:
        bad.append(f'{name} 组织者与全国名单的顺序或身份不一致')
    for profile, row in zip(city_page.people, city_page.rank):
        if profile not in people.people:
            continue
        if row[0] != city_page.details[profile[3]] or row[:2] != rank[people.people.index(profile)]:
            bad.append(f'{name} {profile[1]} 的场次与举办明细不一致')
    roster = city['organizers']
    known = {alias.casefold() for o in roster for alias in [o['name'], *o.get('aliases', [])]}
    current_only = {n.casefold() for v in held if v['city'] == name for n in v['organizers']
                    if n not in {ref['name'] for ref in v.get('also_credit', [])}} - known
    want = Counter((o['name'].casefold(), 'city') for o in roster)
    want.update((n, 'venue') for n in current_only)
    if Counter((n.casefold(), role) for _, n, role, _ in listed) != want:
        bad.append(f'{name} 城市组织者或本期会场署名不一致')
    if bool(city.get('group_qr')) != ('qr-dialog' in city_page.ids):
        bad.append(f'{city["name"]} 群码状态不一致')

if bad:
    print('\n'.join(bad[:30]))
    sys.exit(1)
# 复用 Build check 已运行的离线检查，不另开工作流。
for suite in ('test_organizers.py', 'test_city_guide.py'):
    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts' / suite)], check=True)
print(f'检查通过：{len(pages)} 页、{sum(len(p.refs) for p in pages.values())} 处引用、'
      f'{len(cities)} 城、{permanent} 位城市组织者、{len(people.people)-permanent} 位仅本期署名、{len(venues)} 个当期会场。')
