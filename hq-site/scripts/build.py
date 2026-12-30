"""WaytoAGI 城市站：从 data/ 生成静态站点到 hq/。

    python3 scripts/build.py

无第三方依赖。所有页面使用相对路径，可部署在任意域名或子路径下。
"""
import hashlib
import recaps
import city_guide
import chrome
import locales
import sys
import html
import json
import re
import shutil
from urllib.parse import quote, urlsplit
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
DIST = ROOT.parent / 'hq'  # 生成结果提交到仓库根目录 hq/，由 scripts/build.mjs 复制到网站根目录
LOGO_FILE = 'logo/waytoagi-horizontal-en-light.svg'
DARK_LOGO = 'logo/waytoagi-horizontal-en-dark.svg'
DARK_SOURCE = 'originals/灰底白字1.svg'
LOGO_SOURCE = 'originals/灰底黑色2.svg'  # waytoagi-team/waytoagi-logo-skill

site = json.loads((DATA / 'site.json').read_text())
legacy = json.loads((DATA / 'legacy.json').read_text())
cfg = json.loads((DATA / 'cities.json').read_text())
CITIES = cfg['cities']
BY_NAME = {c['name']: c for c in CITIES}
EDITIONS = json.loads((DATA / 'editions.json').read_text())
EVENTS = json.loads((DATA / 'events.json').read_text())['events']
for _ev in EVENTS:
    for _k in ('city', 'date', 'title', 'host', 'kind', 'checkins', 'url'):
        if _ev.get(_k) in (None, ''):
            raise SystemExit(f'events.json 缺少 {_k}：{_ev}')
    if _ev['city'] not in BY_NAME:
        raise SystemExit(f'events.json 城市不在 cities.json：{_ev["city"]}')
    if _ev['kind'] not in ('组织者', '合作社区'):
        raise SystemExit(f'events.json kind 只能是 组织者 或 合作社区：{_ev}')

def require(condition, message):
    if not condition:
        raise SystemExit(message)


def date_of(raw):
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise SystemExit(f'日期格式有误：{raw!r}')


def check_url(url):
    require(isinstance(url, str) and not re.search(r'[\\\s<>"\x00-\x1f]', url), '链接包含无效字符')
    link = urlsplit(url)
    require(link.scheme == 'https' and link.hostname and link.username is None, f'链接须使用 HTTPS：{url!r}')


for link in [site['base_url'], *site['links'].values(), *site['forms'].values()]:
    if link:
        check_url(link)
for event in EVENTS:
    date_of(event['date'])
    check_url(event['url'])
    require(isinstance(event['checkins'], int) and event['checkins'] >= 0, '活动签到人数须为非负整数')
    if 'organizers' in event:
        names = event['organizers']
        require(isinstance(names, list) and names and len(set(names)) == len(names)
                and all(isinstance(n, str) and n.strip() == n and n for n in names), '活动署名列表有误')


def edition_date(ed):
    return f'{ed["date"]}-{ed["day"]:02d}' if ed.get('day') else ed['date']


def validate_city_dates(ed):
    """只有缺少逐场归档的往期，才按城市补单独确认的会场日期。"""
    dates = ed.get('city_dates', {})
    require(isinstance(dates, dict), '历史会场日期应按城市提供')
    if not dates and 'default_dates' not in ed:
        return
    require(ed.get('day') and not ed.get('archive') and ed.get('coverage') != 'recorded',
            '有逐场记录的活动请在会场上填写日期')
    require(set(dates).issubset(ed.get('cities', [])), '历史会场日期必须对应当期收录的城市')
    for days in [*dates.values(), ed.get('default_dates', [edition_date(ed)])]:
        require(isinstance(days, list) and days and all(date_of(d).isoformat() == d for d in days)
                and days == sorted(set(days)), '会场日期须按时间先后填写，格式 YYYY-MM-DD，不得重复')
    for d in ed.get('default_dates', []):
        require(d[:7] == ed['date'] and ed['day'] <= int(d[8:]) <= ed.get('end_day', ed['day']),
                '默认日期必须在本期活动时间内')


def stamp(ed, *, full=False):
    start = edition_date(ed).replace('-', '.')
    return start + (f'–{ed["end_day"]:02d}' if full and ed.get('end_day') else '')


# 每期各城市只计一次。本地番外有独立回顾，不重复计作一次全国联动。
NATIONAL = [ed for ed in EDITIONS if not ed.get('local')]
COUNT, FIRST, ARCHIVES = {}, {}, {}
require(len(CITIES) == len(BY_NAME), '同一城市只配置一次')
require(len({ed['no'] for ed in EDITIONS}) == len(EDITIONS), '期号重复')
require([edition_date(ed) for ed in EDITIONS] == sorted(edition_date(ed) for ed in EDITIONS),
        '请按发生日期从早到晚排列历届活动')
for ed in EDITIONS:
    cities = ed.get('cities') or []
    require(re.fullmatch(r'\d{4}-\d{2}', ed['date']), '历届日期须为 YYYY-MM')
    start = date_of(f'{ed["date"]}-{ed.get("day", 1):02d}')
    if ed.get('end_day'):
        end = date_of(f'{ed["date"]}-{ed["end_day"]:02d}')
        require(start < end and ed.get('day'), '结束日应晚于开始日')
    require(isinstance(ed['no'], int) or re.fullmatch(r'[\w-]+', ed['no']), '期号不能作为锚点')
    for name, hosts in ed.get('organizers', {}).items():
        require(name in cities and isinstance(hosts, list) and len(hosts) == len(set(hosts)) > 0
                and all(isinstance(n, str) and n.strip() == n and n and not re.search(r'[\r\n@]|1[3-9]\d{9}', n)
                        for n in hosts), f'往期个人场次缺少本城依据或重复：{ed["no"]} {name}')
    validate_city_dates(ed)
    require(len(set(cities)) == len(cities), f'同一期重复记城：{ed["no"]}')
    for city in cities:
        require(city in BY_NAME, f'历届收录的城市缺少城市页：{city}')
        if ed.get('local'):
            continue
        COUNT[city] = COUNT.get(city, 0) + 1
    if ed.get('coverage') == 'recorded':
        require(len(cities) == ed['n'] <= ed['venues_count'], f'城市或会场数有误：{ed["no"]}')
        date_of(ed['as_of'])
    for field in ('gallery', 'recap', 'article'):
        if ed.get(field):
            check_url(ed[field])
    if ed.get('archive'):
        key = ed['archive']
        require(re.fullmatch(r'\d{4}-\d{2}', key), '往期署名文件名须为 YYYY-MM')
        arc = json.loads((DATA / 'archive' / (key + '.json')).read_text())
        require(arc['no'] == ed['no'] and arc['theme'] == ed['theme'] and
                arc['date'] == edition_date(ed) and all(v['city'] in cities for v in arc['venues']),
                f'往期署名未对齐：{key}')
        ARCHIVES[ed['no']] = arc

_cur_file = DATA / 'current_edition.json'
CUR = json.loads(_cur_file.read_text()) if _cur_file.exists() else None
CUR_LABEL = f'第 {CUR["no"]} 期' if CUR else ''
if CUR:
    current_day = date_of(CUR['date'])
    latest = EDITIONS[-1]
    require(isinstance(CUR['no'], int) and CUR['theme'].strip() and
            (CUR['no'], CUR['theme'], CUR['date'], CUR['gallery'], CUR.get('recap')) ==
            (latest['no'], latest['theme'], edition_date(latest), latest['gallery'], latest.get('recap')),
            '本期和历届最后一项的期号、日期、主题或链接不一致')
    require(date_of(CUR['updated']) >= current_day and CUR['updated'] == latest['as_of'],
            '本期更新日与历届统计日期不一致')
    venues = CUR['venues']
    if CUR.get('registration'):
        reg = CUR['registration']
        require(0 < reg['cities'] <= reg['venues'], '开放报名的城市场次有误')
    keys = {(v['city'], v['venue'].strip()) for v in venues}
    require(len(venues) == len(keys) == latest['venues_count'] and
            {v['city'] for v in venues} == set(latest['cities']), '会场重复或本期与历届收录范围不一致')
    require(len({v['url'] for v in venues}) == len(venues), '本期活动页重复')
    require(len({v['url'] for v in CUR.get('additional', [])}) == len(CUR.get('additional', [])),
            '另排活动页重复')
    for v in venues:
        check_url(v['url'])
        names = v['organizers']
        require(isinstance(names, list) and (names or v.get('evidence')) and
                all(isinstance(n, str) and n.strip() == n and n and not re.search(r'[\r\n@]|1[3-9]\d{9}', n)
                    for n in names) and len(names) == len(set(names)), f'{v["city"]} 缺少现场依据或署名有误')
        if sum(w['city'] == v['city'] for w in venues) > 1:
            require(v['venue'].strip(), '同城多会场须注明会场')
    for extra in CUR.get('additional', []):
        require(extra['city'] in BY_NAME and date_of(extra['date']) > current_day and
                extra['url'] not in {v['url'] for v in venues}, '另排场次不可混入已举办会场')
        check_url(extra['url'])
        if extra.get('deadline'):
            cutoff = datetime.fromisoformat(extra['deadline'])
            require(cutoff.tzinfo is not None and cutoff.utcoffset() == timedelta(hours=8), '截稿时间须使用北京时间')
    if CUR.get('collection'):
        check_url(CUR['collection'])
if site.get('next_edition'):
    check_url(site['next_edition']['url'])
    if site['next_edition'].get('registration'):
        check_url(site['next_edition']['registration'])
    date_of(site['next_edition']['date'])


def recorded_venues(ed):
    source = CUR if CUR and ed['no'] == CUR.get('no') else ARCHIVES.get(ed['no'])
    return (source or {}).get('venues', [])


def city_dates(ed, city):
    """同城多场不增加全国期数。不同日期分别展示，缺省取全国日期。"""
    dates = {v.get('date') or edition_date(ed) for v in recorded_venues(ed) if v['city'] == city}
    if dates:
        return sorted(dates)
    return ed.get('city_dates', {}).get(city) or ed.get('default_dates') or [edition_date(ed)]


def city_date_labels(ed, city):
    """同一次跨日活动只写一个日期范围，不合并有单独会场记录的场次。"""
    dates = city_dates(ed, city)
    if (len(dates) == 2 and not recorded_venues(ed) and ed.get('end_day')
            and ed['end_day'] == ed['day'] + 1 and dates[0] == edition_date(ed)
            and dates[1] == f'{ed["date"]}-{ed["end_day"]:02d}'):
        return [f'{dates[0]}–{ed["end_day"]:02d}']
    return dates


for _ed in NATIONAL:
    for _city in _ed.get('cities') or []:
        _first = city_dates(_ed, _city)[0]
        FIRST[_city] = min(FIRST.get(_city, _first), _first)


def cur_venues(city):
    return [v for v in CUR['venues'] if v['city'] == city] if CUR else []


def validate_credits(venue):
    """跨城贡献必须在该场有原始署名，并明确对应到另一座城市的既有人物。"""
    linked = set()
    for ref in venue.get('also_credit', []):
        city, name = ref.get('city'), ref.get('name')
        require(city != venue['city'] and name in venue['organizers'] and name not in linked and
                any(p['name'] == name for p in BY_NAME.get(city, {}).get('organizers', [])),
                f'{venue["city"]} 的跨城贡献未关联到唯一的已公示人物或会场署名')
        linked.add(name)


def venue_credit(venue, city, person, names):
    """返回会场署名顺序。跨城只认显式关联，不从姓名推断。"""
    if venue['city'] != city:
        if not any(ref['city'] == city and ref['name'] == person['name'] for ref in venue.get('also_credit', [])):
            return None
        return venue['organizers'].index(person['name'])
    linked = {ref['name'] for ref in venue.get('also_credit', [])}
    return next((i for i, name in enumerate(venue['organizers'])
                 if name not in linked and name.strip().casefold() in names), None)


def in_current(c, o, *, today=None):
    today = today or local_today()
    names = person_names(o)
    return any(venue_credit(v, c['name'], o, names) is not None and date_of(v.get('date') or CUR['date']) <= today
               for v in (CUR or {}).get('venues', []))


Q1024 = {}
for row in legacy['qiecuo1024']:
    for part in row['n'].split('&'):
        Q1024[part] = dict(row, joint=row['n'] if '&' in row['n'] else '')
REGIONS = list(legacy['region'].keys())
SLUG_RE = re.compile(r'[a-z][a-z0-9-]*')
SAFE_FILE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
RESERVED = {'all', 'rules', 'join', 'assets', 'organizers', 'kit', 'privacy', 'cities', 'home', 'ja', 'en', 'ko'}

e = html.escape


def ym(s):
    if not s:
        return ''
    if len(s) == 4:
        return f'{s} 年'
    y, m = s.split('-')[:2]
    return f'{y} 年 {int(m)} 月'


def ed_label(ed):
    no = ed['no']
    return f'第 {no} 期 · {ed["theme"]}' if isinstance(no, int) else f'番外 · {ed["theme"]}'


def editions_of(name):
    return sorted((ed for ed in NATIONAL if name in (ed.get('cities') or [])),
                  key=lambda ed: city_dates(ed, name)[-1])


def form_btn(key, label, cls='btn primary', extra='', hint=False):
    url = site['forms'].get(key, '')
    if url:
        note = '将打开飞书表单' + ('，无需登录' if site.get('forms_public') else '')
        tip = f'<span class="form-hint">{note}</span>' if hint else ''
        return f'<a class="{cls}" href="{e(url)}" target="_blank" rel="noopener" title="{note}"{extra}>{e(label)} <span aria-hidden="true">↗</span></a>{tip}'
    return f'<span class="{cls} is-pending" aria-disabled="true" title="表单开通中">{e(label)}<small>开通中</small></span>'


def as_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')


def outside(url, label, cls='text-link'):
    return (f'<a class="{cls}" href="{e(url)}" target="_blank" rel="noopener">'
            f'{e(label)} <span aria-hidden="true">↗</span></a>')


def logo(r):
    return (f'<a class="logo" target="_blank" rel="noopener" aria-label="WaytoAGI 主站" href="{e(site["links"]["home"])}">'
            f'<img class="day" src="{r}assets/{LOGO_FILE}" alt="WaytoAGI" width="317" height="102">'
            f'<img class="night" src="{r}assets/{DARK_LOGO}" alt="WaytoAGI" width="317" height="102"></a>')


def city_data():
    return [{'name': c['name'], 'slug': c['slug'], 'region': c['region'],
             'aliases': [s for s in [c.get('events_city'), *c.get('search_aliases', [])] if s],
             'count': COUNT.get(c['name'], 0)} for c in ranked_cities()]


def ranked_cities():
    return sorted(CITIES, key=lambda c: (-COUNT.get(c['name'], 0), c['slug']))


def search_box(r, key):
    return f'''<div class="seek">
    <form class="finder" role="search" action="{r}all/index.html" data-finder data-root="{r}">
      <label class="sr" for="{key}-q">输入城市名或拼音</label>
      <input type="search" name="q" id="{key}-q" placeholder="输入城市名或拼音" autocomplete="off"
        enterkeyhint="search" maxlength="36" role="combobox" aria-autocomplete="list" aria-expanded="false"
        aria-haspopup="listbox" aria-controls="{key}-suggest" spellcheck="false">
      <button type="submit">找同城</button>
    </form>
    <ul class="suggest" role="listbox" aria-label="匹配的城市" id="{key}-suggest" hidden></ul>
    <div class="search-feedback" role="status" hidden></div>
  </div>'''


def layout(title, desc, body, depth, active='', canonical=''):
    r = '../' * depth
    home = active == 'home'
    latest = ('' if home else 'index.html') + ('#edition' if CUR else '#history')
    header = [('all/index.html', '全部城市', 'all'), ('organizers/index.html', '组织者', 'people')]
    home_target = '' if home else 'index.html'
    if CUR:
        header.extend([(latest, '切磋大会', 'edition'), (home_target + '#history', '历届回顾', 'history')])
    else:
        header.append((latest, '历届回顾', 'edition'))
    header.extend([('rules/index.html', '城市站规则', 'rules'), ('join/index.html', '加入与报备', 'join')])
    here = ' aria-current="page"'
    def top_link(url, label, key):
        state = here if active == key else ''
        if key == 'all' and active == 'city':
            state = ' aria-current="location"'
        if key == 'rules':
            state += ' aria-label="城市站规则"'
        text = '<span>城市站</span>规则' if key == 'rules' else label
        return f'<a data-page="{key}" href="{r}{url}"{state}>{text}</a>'
    nav = ''.join(top_link(*entry) for entry in header)
    quick = [('join/index.html#signup', '登记进群'), ('join/index.html#organizer', '申请成为组织者'),
             ('join/index.html#report', '活动报备'), ('join/index.html#result', '提交活动成果'),
             (home_target + ('#venues' if CUR else '#cities'), '本期会场' if CUR else '查找同城'),
             (home_target + '#history', '历届回顾'), ('rules/index.html#grade', '活动分级自查')]
    shortcuts = ''.join(f'<a href="{r}{url}">{label}</a>' for url, label in quick)
    shortcuts += outside(site['links']['events'], '活动平台', 'ext')
    shortcuts += outside(site['links']['home'], '返回官网', 'tiny-exit')
    canon = e(site['base_url'].rstrip('/') + '/' + canonical)
    css_assets = ('site', 'rainbow') if home else ('site',)
    css = '\n'.join(f'<link rel="stylesheet" href="{r}assets/{f}.css">' for f in css_assets)
    boot = '\n'.join(f'<script src="assets/{js}.js" defer></script>' for js in ('atlas', 'rainbow')) if home else ''
    search_target = '#hero-q' if home else r + 'all/index.html'
    current = f'<a href="{r}index.html" class="brand-city"{here if home else ""}>城市站</a>'
    labels = {'search': '搜索城市', 'more': '更多', 'nav': '城市站导航', 'return': '返回官网'}
    mast = chrome.navigation(r, 'zh', canonical, logo(r), current, search_target, labels, nav, shortcuts)
    arch = ''
    if not home:
        name = title.partition(' · ')[0].removeprefix('WaytoAGI ')
        if active != 'city':
            name = {'people': '组织者', 'rules': '城市站规则', 'all': '全部城市', 'join': '加入与报备'}[active]
        arch = chrome.breadcrumb(r, 'zh', name, active == 'city')
    directory = as_json(city_data())
    search_panel = "" if home else f'''<dialog class="search-pop" id="search-dialog" aria-labelledby="find-title">
  <form method="dialog"><h2 id="find-title">找同城</h2><button type="submit" class="close" aria-label="关闭搜索">×</button></form>
  {search_box(r, 'global')}
  <a class="text-link" href="{r}all/index.html">浏览全部城市 →</a>
</dialog>'''
    # 主站的公开读取器要求首页恰有一个 data-city-map。
    return f'''<!doctype html>
<html lang="zh-CN" data-sky="day">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canon}">
{locales.alternatives(site["base_url"].rstrip("/"), canonical)}
<meta property="og:url" content="{canon}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta name="theme-color" content="#ffffff">
<script src="{r}assets/sky.js"></script>
{css}
<script src="{r}kit/v1.js" data-chrome="none" defer></script>
<script src="{r}assets/site.js" defer></script>
{boot}
</head>
<body class="view-{active}">
<a href="#main" class="skip">跳到正文</a>
{mast}
<main id="main">{arch}{body}</main>
{chrome.footer(r, 'zh', canonical, logo(r))}
{search_panel}
<script type="application/json" data-city-map>{directory}</script>
</body>
</html>'''


def person_id(c, o):
    if o.get('venue_only'):
        # 临时署名单用本期锚点。补录、调序均不改变其他人的链接。
        ref = hashlib.sha256(o['name'].encode()).hexdigest()[:12]
        return f'host-{CUR["no"]}-{c["slug"]}-{ref}'
    # 既有人物链接沿用数据中的序号，不随展示顺序变化。
    return f'p-{c["slug"]}-{c["organizers"].index(o) + 1}'


def portrait_of(o):
    return o.get('portrait') or o.get('avatar') or ''


def person_names(person):
    """仅按本人署名和经核对的别名匹配。"""
    return {s.strip().casefold() for s in (person['name'], *person.get('aliases', []))}


def local_today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def edition_key(ed):
    # “1024” 是第 28 期旧站的标识。只有明确的这场活动才能对应到旧“特别场”记录。
    return 28 if ed['no'] == '1024' else ed['no']


def activity_log(c, person, *, today=None):
    """排序、卡片计数与可展开的办场明细共用去重后的个人记录。"""
    today = today or local_today()
    names = person_names(person)
    records = {}
    detailed = set()

    def remember(day, pos, key, number, title, href):
        if pos is None or day > today:
            return
        if number is not None:
            detailed.add(number)
        item = (-int(day.strftime('%Y%m%d')), pos, title, href)
        if key not in records or item[:2] < records[key][:2]:
            records[key] = item

    # 同一活动页跨来源只算一次。归档没有独立链接时，用期号和会场区分同城分场。
    def event_key(url, fallback):
        if not url:
            return fallback
        parsed = urlsplit(url)
        return (parsed.hostname, parsed.path.rstrip('/'))

    for ed in [CUR, *ARCHIVES.values()]:
        if not ed:
            continue
        for venue in ed['venues']:
            pos = venue_credit(venue, c['name'], person, names)
            if pos is None:
                continue
            day = date_of(venue.get('date') or ed['date'])
            number = ed.get('no', ed['date'])
            key = event_key(venue.get('url'), ('round', number, venue['city'], venue.get('venue', '')))
            suffix = f' · {venue["city"]}' if venue['city'] != c['name'] else ''
            if venue.get('venue'):
                suffix += f' · {venue["venue"]}'
            title = (ed_label(ed) if 'no' in ed and 'theme' in ed else '切磋大会') + suffix
            remember(day, pos, key, number, title, f'../index.html#round-{number}')
    for event in EVENTS:
        if event['city'] != c['name'] or event['kind'] != '组织者':
            continue
        key = event_key(event.get('url'), ('local', event['date'], event.get('title')))
        hosts = event.get('organizers') or [event['host']]
        pos = next((i for i, host in enumerate(hosts) if host.strip().casefold() in names), None)
        remember(date_of(event['date']), pos, key, event.get('edition'), event.get('title', ''), event.get('url', ''))

    # 早期资料只到期号，不能重复累计明细，也不能从城市参与反推个人举办次数。
    source = person.get('history', {})
    history = set(source.get('editions', []))
    locations = source.get('venue_cities', {})
    for ed in EDITIONS:
        number = edition_key(ed)
        if number in detailed:
            continue
        credited = any(n.casefold() in names for n in ed.get('organizers', {}).get(c['name'], []))
        listed = f'第{number}期' in history
        if number == 28 and '特别场' in history:
            listed |= person.get('record', {}).get('event') == '1024 超能 Coding 周末'
        location = locations.get(str(number), c['name'])
        if location != c['name']:
            require(listed and location in ed.get('cities', []), '跨城历史须有本人记录和本期会场')
        if not (credited or listed):
            continue
        if ed.get('day'):
            # 个人经历按会场开始日记录，多日活动不会按天拆成多场。
            day = date_of(city_dates(ed, location)[0])
            if day > today:
                continue
            stamp = int(day.strftime('%Y%m%d'))
        elif ed['date'] < today.strftime('%Y-%m'):
            stamp = int(ed['date'].replace('-', '').ljust(8, '0'))
        else:
            continue
        title = ed_label(ed) if ed.get('theme') else f'第 {number} 期'
        if location != c['name']:
            title += f' · {location}场'
        records[('history', number)] = (-stamp, 0, title, f'../index.html#round-{number}')
    return sorted(records.values(), key=lambda row: row[:2])


def activity_stats(c, person, *, today=None):
    records = activity_log(c, person, today=today)
    if not records:
        return 0, 0, 0
    last, pos, *_ = records[0]
    return len(records), -last, pos


def activity_links(c, o):
    log = activity_log(c, o)
    if not log:
        return ''
    items = []
    for key, _, title, href in log:
        day = str(-key)
        when = f'{day[:4]}-{day[4:6]}' + (f'-{day[6:]}' if day[6:] != '00' else '')
        items.append(f'<li><a href="{e(href)}"><time datetime="{when}">{when.replace("-", ".")}</time> {e(title)}</a></li>')
    return (f'<details class="host-log"><summary>已办 {len(log)} 场</summary>'
            f'<ol>{"".join(items)}</ol></details>')


def activity_order(c, person, *, today=None, current=False):
    count, day, pos = activity_stats(c, person, today=today)
    # 本期页签保留原来的近期顺序。其余视图先比个人场次，再比最近活动。
    return (0 if current else -count, -day, c['slug'], pos)


def display_roster(c, *, today=None):
    """本期署名只在本期出现。与城市正式名单按本城及已确认的称呼去重。"""
    today = today or local_today()
    rows = list(c['organizers'])
    known = {key for o in rows for key in person_names(o)}
    for venue in cur_venues(c['name']):
        if date_of(venue.get('date') or CUR['date']) > today:
            continue
        linked = {ref['name'] for ref in venue.get('also_credit', [])}
        for name in venue['organizers']:
            key = name.strip().casefold()
            if key in known or name in linked:
                continue
            known.add(key)
            rows.append({'name': name, 'venue_only': True})
    return rows


def all_people(*, today=None, current=False):
    people = [(c, o) for c in CITIES for o in display_roster(c, today=today)]
    return sorted(people, key=lambda pair: activity_order(*pair, today=today, current=current))


def ordered_orgs(c, *, today=None, with_venues=False):
    people = display_roster(c, today=today) if with_venues else c['organizers']
    return sorted(people, key=lambda o: activity_order(c, o, today=today))


def wall_item(c, o):
    count, _, _ = activity_stats(c, o)
    place = e(c['name']) + (f' · {count} 场' if count else '')
    if o.get('venue_only'):
        place += ' · 本期会场'
    pid = person_id(c, o)
    return f'<a href="{c["slug"]}/index.html#{pid}" data-wall-id="{pid}" data-count="{count}"><b>{e(o["name"])}</b><span>{place}</span></a>'


def honor_card(o, c, r, link=False, recent_rank=0):
    pid = person_id(c, o)
    image = portrait_of(o)
    portrait = (f'<img src="{r}assets/people/{e(image)}" alt="{e(o["name"])}的人物形象" width="400" height="500" loading="lazy">'
                if image else f'<span aria-hidden="true">{e(o["name"][:1].upper())}</span>')
    label = e(c['name'])
    title = e(o['name'])
    if link:
        title = f'<a href="{r}{c["slug"]}/index.html#{pid}">{title}</a>'
    tags = [o.get('badge'), *(o.get('honors') or [])]
    current = in_current(c, o)
    guest = bool(o.get('venue_only'))
    role = '本期会场组织者' if guest else '城市组织者'
    count, day, _ = activity_stats(c, o)
    if link and day:
        month = str(day)[:4] + '.' + str(day)[4:6]
        tag = (f'{CUR_LABEL} · {month}' if current and month == CUR['date'][:7].replace('-', '.')
               else f'最近一次 · {month}')
        tags = [tag, *tags]
    elif current:
        tags = [CUR_LABEL if guest else f'{CUR_LABEL}组织者', *tags]
    if link and count:
        tags = [f'已办 {count} 场', *tags]
    extras = ''.join(f'<span>{e(tag)}</span>' for tag in tags if tag)
    log = '' if link else activity_links(c, o)
    info = [o.get('team'), '合作伙伴 · ' + o['partner'] if o.get('partner') else '', o.get('motto')]
    bio = ''.join(f'<p class="muted">{e(x)}</p>' for x in info if x)
    search = ' '.join([o['name'], *o.get('aliases', [])])
    return f'''<article class="person" id="{pid}" data-person="{e(o['name'])}" data-where="{label}"
        data-names="{e(search)}" data-role="{'venue' if guest else 'city'}" data-active="{int(current)}"
        data-count="{count}" data-last="{day}" data-recent="{recent_rank}">
      <div class="face{' portrait' if image else ''}">{portrait}</div>
      <div class="person-body"><p class="muted">{label} · {role}</p><h3>{title}</h3>{bio}<div class="badges">{extras}</div>{log}</div>
    </article>'''


def city_card(c, r):
    name = c['name']
    times = COUNT.get(name, 0)
    meta = f'{times} 场切磋大会 · {ym(FIRST[name])}起' if times else '新城市'
    note = city_guide.card_line(c['slug'])
    note = f'<em>{note}</em>' if note else ''
    tag = '可进群' if c.get('group_qr') else ('有组织者' if c['organizers'] else '')
    badge = f'<small class="city-label">{tag}</small>' if tag else ''
    past = recaps.NOTES.get(c['slug'], {})
    cover = next(((num, row['photos'][0]) for num, row in reversed(past.items()) if row.get('photos')), None)
    image = ''
    if cover:
        label = f'第 {cover[0]} 期' if cover[0].isdigit() else '番外'
        image = recaps.image(cover[1], f'{name} · {label}现场', r, card=True)
    return (f'<a class="city-card" href="{r}{c["slug"]}/index.html" data-city="{e(name)}" data-region="{e(c["region"])}"'
            f' data-latest="{int(bool(cur_venues(name)))}" data-group="{int(bool(c.get("group_qr")))}">'
            f'{image}<div><b>{e(name)}</b>{badge}<span>{meta}</span>{note}</div></a>')


def grade_table():
    return '''<div class="tablebox"><table class="grade">
<thead><tr><th scope="col">级别</th><th scope="col">活动类型</th><th scope="col">事前要求</th><th scope="col">谁确认</th></tr></thead>
<tbody>
<tr><td><span class="lv a">A</span>登记即办</td><td>分享会、共学、Meetup、工作坊等社区活动</td><td>在活动站发布（选择本城）</td><td>无需审批</td></tr>
<tr><td><span class="lv b">B</span>报备</td><td>引入赞助、与企业或园区联名、单场合作社区署名、较大规模活动</td><td>提前报备赞助方、赞助金额和用途、场地安全</td><td>城市运营</td></tr>
<tr><td><span class="lv c">C</span>授权</td><td>总部介绍的商业合作、以 WaytoAGI 名义签约或报价、全国联动分会场</td><td>先获总部书面授权；涉及商单时另定交付、分成与结算</td><td>总部</td></tr>
<tr><td><span class="lv d">D</span>一事一议</td><td>政府、协会、青年组织合作，港澳及境外活动，媒体采访</td><td>首次提交合作说明；同一伙伴的系列活动可由总部书面明确范围和期限，超出范围重新确认</td><td>总部</td></tr>
</tbody></table></div>'''


def city_link(name, r=''):
    return f'<a href="{r}{BY_NAME[name]["slug"]}/index.html">{e(name)}</a>'


def photo_item(pic, r=''):
    n = pic['city']
    image = recaps.image(pic['photo'], f'{n} · {pic["caption"]}', r)
    return f'<figure>{image}<figcaption>{city_link(n, r)}<span>{e(pic["caption"])}</span></figcaption></figure>'


def photo_dialog():
    return '''<dialog class="viewer" aria-label="现场照片">
       <form method="dialog"><button class="close" aria-label="关闭大图" autofocus>×</button></form>
       <img alt=""><p role="status"></p>
       <div><button data-photo-step="-1" aria-label="上一张">←</button><button data-photo-step="1" aria-label="下一张">→</button></div>
    </dialog>'''


def credit(v):
    # 仅公开的当期称呼进入 .cr-names，主站也读取此处。缺失的署名不写占位人名。
    venue = f'<span>{e(v["venue"])}</span>' if v['venue'] else ''
    if v.get('date') and v['date'] != CUR['date']:
        venue += f'<span>{v["date"].replace("-", ".")}</span>'
    people = ''.join(f'<li>{e(n)}</li>' for n in v['organizers'])
    names = (f'<ul class="cr-names">{people}</ul>' if people else
             f'<a class="credit-note text-link" href="{BY_NAME[v["city"]]["slug"]}/index.html#local-current">看现场 →</a>')
    return f'''<li class="cr" data-where="{e(v["city"])}"><p class="cr-city">{city_link(v["city"])}{venue}</p>
      {names}{outside(v['url'], '会场页', 'venue-link')}</li>'''


def band(i, anchor, heading, sub, content, action=''):
    """六条彩带依次转弯成为分区标题。无脚本也能阅读和定位所有内容。"""
    rails = ''.join(f'<i style="--n:{j};--color:var(--c{j})"></i>' for j in range(i))
    return f'''<section class="lane" id="{anchor}" style="--n:{i};--color:var(--c{i})" aria-labelledby="h-{anchor}">
      <div class="rails" aria-hidden="true">{rails}</div>
      <header class="band"><span class="turn" aria-hidden="true"></span>
        <div class="band-title"><h2 id="h-{anchor}">{e(heading)}</h2><span>{e(sub)}</span></div>{action}
      </header>
      <div class="wrap lane-body">{content}</div>
    </section>'''


def month_day(d):
    dt = date_of(d)
    return f'{dt.month} 月 {dt.day} 日'


def extra_event(extra):
    d = date_of(extra['date'])
    deadline = extra.get('deadline')
    message = ''
    if deadline:
        cutoff = datetime.fromisoformat(deadline)
        label = '全国投稿已截止' if cutoff.date() < date_of(recaps.RECAPS['as_of']) else '全国投稿截止时间'
        message = (f'<p><b data-deadline="{e(deadline)}">{label}</b> · {cutoff.year} 年 {cutoff.month} 月 '
                   f'{cutoff.day} 日 {cutoff:%H:%M}（北京时间）</p>')
    return f'''<div class="extra" data-through="{d.isoformat()}">
      <div><h3>{e(extra['city'])}场 · <span>{d.year} 年 {month_day(extra['date'])}</span> <span>{e(extra['time'])}（北京时间）</span></h3>{message}</div>
      {outside(extra['url'], '查看场次')}</div>'''


def edition_sections():
    if not CUR:
        return ''
    vs = CUR['venues']
    ncity = len({v['city'] for v in vs})
    named = sum(bool(v['organizers']) for v in vs)
    people = len({n for v in vs for n in v['organizers']})
    d = date_of(CUR['date'])
    photos = ''.join(photo_item(p) for p in CUR.get('photos', []))
    film = f'''<div class="film" data-strip>{photos}</div>
    <div class="strip-controls"><button type="button" data-slide="-1" aria-label="向前看现场照片" hidden>←</button>
      <button type="button" data-slide="1" aria-label="向后看现场照片" hidden>→</button></div>{photo_dialog()}''' if photos else ''
    summary = f'''<div class="edition-intro" id="ed-title">
      <div><p class="big">{d:%m.%d}</p><p class="muted">{d.year} 年 · {e(CUR_LABEL)} AI 切磋大会</p></div>
      <div><p class="intro-text">{e(CUR.get('intro', ''))}</p>
      <div class="cta-row">{outside(CUR['gallery'], '看本期作品', 'btn')}{outside(CUR['recap'], '全国回顾', 'btn ghost') if CUR.get('recap') else ''}<a class="text-link" href="#venues">本期会场 ↓</a><a class="text-link" href="#history">历届回顾 ↓</a></div></div>
    </div>
    {film}
    {''.join(extra_event(x) for x in CUR.get('additional', []))}'''
    note = f'已收录 {ncity} 城 {len(vs)} 场'
    head = band(5, 'edition', CUR_LABEL, CUR['theme'], summary, f'<a href="#venues">{note} ↓</a>')
    credits = ''.join(credit(v) for v in vs)
    reg = CUR.get('registration')
    scope = f'本期开放报名 {reg["cities"]} 城 {reg["venues"]} 场。' if reg else ''
    following = f'''<div class="list-tools">
        <p>{named} 个会场公布了 {people} 位组织者的名字。<a class="text-link" href="organizers/index.html?scope=current">看本期组织者 →</a></p>
        <label class="sr" for="venue-q">搜索本期城市、会场或组织者</label>
        <input id="venue-q" data-quick="venues" type="search" placeholder="搜城市、会场或组织者" hidden>
      </div>
      <ul class="venue-list" data-results="venues">{credits}</ul>
      <p class="no-match" data-no-match="venues" role="status" hidden>未找到匹配会场。可试试城市名，或<a href="all/index.html">查看全部城市</a>。</p>
      <p class="fine">{scope}截至 {ym(CUR["updated"])} {int(CUR["updated"][-2:])} 日，按有现场资料或签到记录的会场收录。同城多会场分列，城市只计一次。</p>'''
    return head + band(4, 'venues', '本期会场', note, following,
                       outside(CUR['collection'], '活动专题') if CUR.get('collection') else '')


def round_dates(ed):
    """整期搜索涵盖全国活动的每一天及已收录的异期会场，不包含待举办场次。"""
    days = {edition_date(ed)}
    for dates in ed.get('city_dates', {}).values():
        days.update(dates)
    if ed.get('end_day'):
        days.update(f'{ed["date"]}-{day:02d}' for day in range(ed['day'], ed['end_day'] + 1))
    days.update(v['date'] for v in recorded_venues(ed) if v.get('date'))
    return sorted(days)


def archive_list():
    result = []
    years = set()
    for ed in reversed(EDITIONS):
        names = ed.get('cities') or []
        total = f'已收录 {len(names)} 城' if names else '城市待补'
        title = re.sub(r'([A-Z]{2,} [A-Z]{2,})', r'<i>\1</i>', e(ed_label(ed)))
        links = ''.join(city_link(n) for n in names)
        if ed['no'] in ARCHIVES:
            rows = []
            for v in ARCHIVES[ed['no']]['venues']:
                venue = f' · {e(v["venue"])}' if v['venue'] else ''
                if v.get('date') and v['date'] != edition_date(ed):
                    venue += ' · ' + v['date'].replace('-', '.')
                rows.append(f'<li><b>{city_link(v["city"])}{venue}</b><span>{e("、".join(v["organizers"]))}</span></li>')
            links += f'<details class="prev-credits"><summary>查看当期已公开的组织者署名</summary><ul>{"".join(rows)}</ul></details>'
        actions = ''
        if ed.get('gallery'):
            actions += outside(ed['gallery'], '看作品')
        if ed.get('article'):
            actions += outside(ed['article'], '看飞书原文（需登录）')
        if ed.get('recap'):
            actions += outside(ed['recap'], '看回顾')
        if CUR and ed['no'] == CUR['no']:
            actions += '<a class="text-link" href="#venues">本期会场 ↑</a>'
        content = f'<div class="archive-links">{links}</div>' if names else '<p class="muted">本期尚无逐城记录。</p>'
        if actions:
            content = f'<div class="cta-row">{actions}</div>{content}'
        if ed.get('note'):
            content = f'<p class="archive-note muted">{e(ed["note"])}</p>' + content
        if ed.get('intro'):
            content = f'<p class="archive-intro">{e(ed["intro"])}</p>' + content
        days = round_dates(ed)
        years.update(day[:4] for day in days)
        alias = ' id="round-1024"' if ed['no'] == 28 else ''
        result.append(f'''<details class="edition-row" data-round-year="{ed["date"][:4]}" data-round-dates="{" ".join(days)}" id="round-{ed["no"]}"><summary{alias}>
            <span>{stamp(ed, full=True)}</span><b>{title}</b><small>{total}</small></summary>
            <div class="archive-detail">{content}</div></details>''')
    tabs = ''.join(f'<button type="button" class="chip" data-year="{year}" aria-pressed="{str(not year).lower()}">'
                   f'{year or "全部"}</button>' for year in ['', *sorted(years, reverse=True)])
    regular = sum(isinstance(ed['no'], int) for ed in EDITIONS)
    return f'''<div class="archive-top">
        <p>{regular} 期切磋大会 · {len(EDITIONS)-regular} 场番外</p>
        {outside(site['links']['annual'], '2027 全年日历')}
      </div>
      <div class="archive-tools" hidden>
        <div class="chips" role="group" aria-label="筛选年份">{tabs}</div>
        <input type="search" id="round-q" placeholder="搜主题、期号、日期或城市" aria-label="按主题、期号、日期或城市筛选历届切磋" maxlength="48">
        <span role="status" class="muted" data-round-count></span>
        <button type="button" class="text-link" data-round-reset hidden>清空筛选</button>
      </div>
      <p class="archive-info">部分活动原文需登录飞书查看。</p>
      <div class="archive">{"".join(result)}</div>'''


def home_hero():
    d = date_of(CUR['date']) if CUR else None
    if CUR:
        side = f'''<a href="#edition" class="hero-aside"><span>{d.year} 年 {month_day(CUR["date"])} · AI 切磋大会</span>
          <strong>{CUR_LABEL}</strong><b>{e(CUR["theme"])} <span aria-hidden="true">↓</span></b></a>'''
    else:
        side = '<a class="text-link" href="#history">看历届切磋大会 ↓</a>'
    top = ranked_cities()[:12]
    city_lane = [(f'{c["name"]} {COUNT.get(c["name"],0)} 场', f'{c["slug"]}/index.html') for c in top]
    past_lane = [(ed_label(a), f'#round-{a["no"]}') for a in reversed(EDITIONS)]
    lanes = [
        ('join-us', '加入', [('申请成为组织者', 'join/index.html#organizer'), ('登记进群', 'join/index.html#signup'),
                             ('发起同城活动', 'rules/index.html#grade'), ('找到一起玩 AI 的伙伴', 'all/index.html')]),
        ('people', '伙伴', [(c['name'] + ' · ' + o['name'], f'{c["slug"]}/index.html#{person_id(c, o)}')
                           for c, o in all_people()]),
        ('history', '历届', past_lane),
        ('cities', '同城', city_lane),
    ]
    if CUR:
        lanes.extend([
            ('venues', '会场', [(v['city'] + (' · ' + v['venue'] if v['venue'] else ''), v['url'])
                               for v in CUR['venues']]),
            ('edition', '本期', [(CUR['theme'], '#edition'), (CUR_LABEL + ' AI 切磋大会', f'#round-{CUR["no"]}'),
                                (month_day(CUR['date']), '#venues'), ('看本期作品', CUR['gallery'])])
        ])
    else:
        lanes.extend([('cities', '城市', city_lane), ('history', '切磋', past_lane)])

    tabs = ''.join(f'<a style="--c:var(--c{i})" href="#{a}">{label}</a>' for i, (a,label,_) in enumerate(lanes))
    ribbons = as_json([row for _,_,row in lanes])
    return f'''<section class="hero" aria-labelledby="greeting">
      <div class="arch" aria-hidden="true"><div class="arc-fallback"></div><canvas data-arch></canvas>
        <svg class="stars" viewBox="0 0 100 130"><path d="M58 4Q62 34 92 39Q62 44 58 74Q53 44 24 39Q53 34 58 4Z"/><path d="M22 78Q25 94 41 97Q25 100 22 116Q19 100 3 97Q19 94 22 78Z"/></svg>
      </div>
      <script type="application/json" id="ribbons">{ribbons}</script>
      <nav class="plates" aria-label="首页板块">{tabs}</nav>
      <div class="hero-body">
        <div class="say">
          <h1 id="greeting"><span>在你的城市，</span><span>一起玩 AI。</span></h1>
          <p>在线下见面，和同城伙伴一起做 AI 项目。</p>
          {search_box('', 'hero')}
          <div class="cta-row"><a class="btn" href="all/index.html">全部城市</a>
            <a class="btn ghost" href="join/index.html#organizer">成为组织者</a></div>
        </div>
        {side}
      </div>
      <button class="motion" type="button" data-motion aria-pressed="false" hidden>暂停动画</button>
    </section>'''


def city_atlas():
    """站内城市数据是唯一的场次、人员来源。坐标仅用于示意排版。"""
    points = json.loads((DATA / 'city_points.json').read_text())
    require(set(points) <= {c['slug'] for c in CITIES}, '点位表中有未登记的城市')
    for slug, point in points.items():
        require(all(type(point.get(k)) in (float, int) and 0 < point[k] < 100 for k in ('x', 'y'))
                and all(point.get(k) in (None, 'l', 'r', 't', 'b') for k in ('wide', 'compact')),
                f'{slug} 的点位或标注方位不正确')
    cities = ranked_cities()
    first = cities[0]
    choices = []
    extra = []
    for region in REGIONS:
        group = []
        for c in sorted((c for c in cities if c['region'] == region), key=lambda c: c['slug']):
            slug, name = c['slug'], c['name']
            attr = ' selected' if c == first else ''
            if slug not in points:
                extra.append(f'<a href="{slug}/index.html" data-extra="{slug}">{e(name)}</a>')
            names = '、'.join(o['name'] for o in ordered_orgs(c))
            group.append(f'<option value="{slug}" data-count="{COUNT.get(name, 0)}"'
                         f' data-first="{ym(FIRST.get(name))}" data-people="{e(names)}"'
                         f' data-recent="{int(bool(cur_venues(name)))}"{attr}>{e(name)}</option>')
        if group:
            choices.append(f'<optgroup label="{e(region)}">{"".join(group)}</optgroup>')
    totals = [('all', '全部', len(cities))]
    if CUR:
        totals.append(('recent', '本期', len({v['city'] for v in CUR['venues']})))
    totals.append(('people', '有组织者', sum(bool(c['organizers']) for c in cities)))
    tabs = ''.join(f'<button class="chip" type="button" data-scope="{key}" aria-pressed="{str(key=="all").lower()}">'
                   f'{e(label)} <span>{num} 城</span></button>' for key, label, num in totals if num)
    first_count = len(NATIONAL[0]['cities'])
    current = CUR['no'] if CUR else ''
    return f'''<div id="city-trail" data-atlas data-current="{current}" hidden>
      <section class="trip-control" aria-label="按期看城市">
        <div class="trip-head">
          <h3>从 {first_count} 座城市开始</h3>
          <button class="trip-play" type="button" data-trip-play>从第一期播放</button>
        </div>
        {city_guide.strip(NATIONAL)}
        <div class="trip-status">
          <p data-trip-title aria-live="polite" aria-atomic="true">选择期号，看看当时有哪些城市参加。+ 代表番外。</p>
          <a class="text-link" href="#history" data-trip-review hidden>全国回顾 ↗</a>
        </div>
      </section>
      <div class="atlas">
      <div class="atlas-side">
        <h3>在哪座城市见面？</h3>
        <div class="chips" role="group" aria-label="按城市情况筛选">{tabs}</div>
        <div class="city-info">
          <div class="city-pick">
            <select aria-label="选择城市" data-pick-city>{"".join(choices)}</select>
            <a class="text-link" data-city-go href="{first['slug']}/index.html">进入城市页 →</a>
          </div>
          <div role="status" aria-atomic="true">
            <span data-stat></span><span data-hosts></span>
          </div>
        </div>
        <p class="map-note">点选城市。圆点越大，切磋场次越多。</p>
        <p class="map-more">还有 {" ".join(extra)}</p>
      </div>
      <div class="plot">
        <div class="dots" aria-hidden="true"></div>
        <div class="near" role="group" aria-label="选择相邻点位" hidden></div>
      </div>
      </div>
      <div class="trip-detail" data-trip-detail hidden>
        <nav class="trip-links" aria-label="进入各城当期回顾" data-trip-links></nav>
        <div class="trip-album" hidden>
          <div class="trip-head"><h3>这一期的现场</h3><div>
            <button type="button" data-trip-slide="-1" aria-label="上一组现场照片">←</button>
            <button type="button" data-trip-slide="1" aria-label="下一组现场照片">→</button>
          </div></div>
          <div class="trip-images" tabindex="0" role="region" aria-label="当期现场照片，可左右滑动"></div>
        </div>
      </div>
      <script type="application/json" id="trip-data">{as_json(city_guide.trip_data(NATIONAL, BY_NAME))}</script>
      <script type="application/json" id="city-points">{as_json(points)}</script>
    </div>'''


def signup_link(upcoming):
    if not upcoming or not upcoming.get('registration'):
        return ''
    return outside(upcoming['registration'], f"{month_day(upcoming['date'])} 全国报名", 'btn sm')


def page_home():
    # 历史公告规模可能含停办城市。只使用逐场核过签到或现场的记录展示同期开场规模。
    verified = [ed for ed in NATIONAL if ed.get('coverage') == 'recorded']
    peak = max(verified or NATIONAL, key=lambda ed: len(ed['cities']))
    node_cities = sum(1 for c in CITIES if c['organizers'])
    all_count = len(CITIES)
    # 主站从 .stats > div、.cr、.city-card 取数据。保持类名、相对路径和统计名称。
    stats = f'''<div class="stats">
      <div><b>{len(COUNT)}</b><span>座城市办过 AI 切磋大会</span></div>
      <div><b>{len(NATIONAL)}</b><span>场全国联动（含番外）</span></div>
      <div><b>{len(peak["cities"])}</b><span>座城市同时开场 · <span class="keep">{e(peak["theme"])}</span></span></div>
      <div><b>{node_cities}</b><span>座城市已有组织者</span></div>
    </div>'''
    top = ranked_cities()[:12]
    ranking = ''.join(f'<li><a href="{c["slug"]}/index.html"><b>{e(c["name"])}</b><span>{COUNT.get(c["name"],0)} 场</span></a></li>' for c in top)
    directory = city_atlas() + stats + f'<p class="cutoff">截至 {recaps.RECAPS["as_of"].replace("-", ".")} · 同城同一期只计一次</p><div class="subhead"><h3>常办切磋的城市</h3><a class="text-link" href="all/index.html">全部 {all_count} 城 →</a></div><ol class="ranking">{ranking}</ol>'
    people = all_people()
    wall = ''.join(wall_item(c, o) for c, o in people)
    action = f'''<div class="actions-list">
      <a href="join/index.html#signup"><b>登记进群</b><span>认识同城的朋友</span></a>
      <a href="join/index.html#organizer"><b>成为组织者</b><span>个人、团队申请或场地合作</span></a>
      <a href="rules/index.html#grade"><b>活动报备</b><span>先做活动分级自查</span></a>
      <a href="join/index.html#result"><b>提交活动成果</b><span>活动结束后 3 天内提交</span></a>
    </div>'''
    upcoming = site.get('next_edition')
    if upcoming:
        entry = signup_link(upcoming)
        action += f'''<div class="extra" data-through="{upcoming['date']}"><div>
          <p class="muted">下一期 AI 切磋大会 · {date_of(upcoming['date']).year} 年 {month_day(upcoming['date'])}</p>
          <h3>{e(upcoming['title'])}</h3></div><div class="next-actions">{entry}{outside(upcoming['url'], '看活动安排', 'btn ghost')}</div></div>'''
    body = (home_hero() + edition_sections() +
            band(3, 'cities', '找同城', '看看身边的 AI 社区', directory, '<a href="all/index.html">全部城市 →</a>') +
            band(2, 'history', '历届切磋', '从第一场到今天', archive_list(), '<a href="#edition">回到本期 ↑</a>' if CUR else '') +
            band(1, 'people', '城市组织者', '按已记录的举办场次排序',
                 f'<div class="wall">{wall}</div>', '<a href="organizers/index.html">认识他们 →</a>') +
            band(0, 'join-us', '加入社区', '来参加，也可以来组织', action, '<a href="rules/index.html">城市站规则 →</a>'))
    return layout('WaytoAGI 城市站 · 找同城', f'{len(COUNT)} 座城市办过 AI 切磋大会。找同城、看回顾、参加或发起本城活动。', body, 0, 'home')


def page_all():
    groups = ''
    regions = []
    for reg in REGIONS:
        cities = [c for c in ranked_cities() if c['region'] == reg]
        if not cities:
            continue
        regions.append(reg)
        group = ''.join(city_card(c, '../') for c in cities)
        groups += f'''<section class="region" data-region-block="{e(reg)}">
            <h2>{e(reg)}<span data-count>{len(cities)}</span></h2><div class="city-grid">{group}</div>
          </section>'''
    chips = ''.join(f'<button class="chip" type="button" aria-pressed="{str(not r).lower()}" data-filter="{e(r)}">{e(r) or "全部"}</button>' for r in ['', *regions])
    open_count = sum(bool(c.get('group_qr')) for c in CITIES)
    describe = (f'其中 {open_count} 座城市可扫码进群。' if open_count else '想加入当地社群，可先登记。')
    group_filter = '<label><input type="checkbox" data-qr-only>可扫码进群</label>' if open_count else ''
    latest_filter = f'<label><input type="checkbox" data-recent-only>仅看{CUR_LABEL}城市</label>' if CUR else ''
    body = f'''<section class="page-head"><div class="wrap">
    <h1>全部城市</h1><p class="lead">截至 {recaps.RECAPS["as_of"].replace("-", ".")}，{len(COUNT)} 座城市有 AI 切磋大会记录。{describe} <a class="text-link" href="../index.html#history" data-trip-entry>按期看城市 →</a></p>
    <div class="filterbar" hidden><input type="search" data-filter-q placeholder="输入城市名或拼音" aria-label="筛选城市">
      <div class="chips" role="group" aria-label="按大区筛选">{chips}</div>
      <div class="filter-line">{latest_filter}{group_filter}<span role="status" data-found></span>
      <button type="button" class="text-link" data-clear hidden>清空筛选</button></div>
    </div></div></section>
    <div class="wrap city-list" data-city-list>{groups}
      <div class="no-match" data-empty hidden><h2>没有匹配的城市</h2>
        <p>试试清空筛选，或登记希望开展活动的城市。</p>{form_btn('city_signup','登记我的城市','btn ghost sm')}</div>
    </div>'''
    return layout('全部城市 · WaytoAGI 城市站', '按大区、城市名或拼音查找城市，了解当地活动和组织者。', body, 1, 'all', 'all/')


def page_people():
    people = all_people()
    recent = {person_id(c, o): i for i, (c, o) in enumerate(all_people(current=True))}
    active = sum(in_current(c, o) for c, o in people)
    overlap = sum(in_current(c, o) and not o.get('venue_only') for c, o in people)
    note = f'本期 {active} 位中有 {overlap} 位城市组织者。' if overlap and active != overlap else ''
    city_total = sum(len(c['organizers']) for c in CITIES)
    filters = [('all', '全部', len(people)), ('current', '本期', active), ('city', '城市组织者', city_total)]
    chips = ''.join(f'<button type="button" class="chip" data-roster="{scope}" aria-pressed="{str(scope=="all").lower()}">'
                    f'{title} <span>{n}</span></button>' for scope, title, n in filters
                    if n and (scope == 'all' or n != len(people)))
    body = f'''<section class="page-head"><div class="wrap">
      <h1>城市组织者</h1>
      <p class="lead" data-roster-order>按个人举办场次排序，场次相同时，最近办过活动的组织者在前。</p>
      <div class="cta-row"><a href="../join/index.html#organizer" class="btn">成为组织者</a>
        <a href="../index.html#{'venues' if CUR else 'history'}" class="text-link">{'看本期会场' if CUR else '历届切磋大会'} →</a></div>
    </div></section>
    <section class="wrap people" data-results="people" aria-labelledby="people-heading">
      <h2 class="sr" id="people-heading">全国组织者名单</h2>
      <div class="list-tools" hidden>
        <div class="chips" role="group" aria-label="筛选组织者" aria-describedby="people-note">{chips}</div>
        <label class="sr" for="people-q">搜索城市或组织者</label>
        <input type="search" data-quick="people" id="people-q" placeholder="搜城市、拼音或组织者" maxlength="48">
      </div>
      <p id="people-note" class="fine">截至 {recaps.RECAPS["as_of"].replace("-", ".")}。{note}点姓名可查看举办记录。</p>
      <p class="sr" data-roster-result role="status"></p>
      <div class="honor">{''.join(honor_card(o, c, '../', link=True, recent_rank=recent[person_id(c, o)]) for c, o in people)}</div>
      <div class="no-match" data-no-match="people" hidden>
        没有匹配的组织者。<button class="text-link" type="button" data-roster-clear>清空筛选</button>
      </div>
      <details class="portrait-help"><summary>怎样上传人物形象？</summary><p>城市站后台开放后，组织者可自行上传本人创作或获授权的形象，审核通过后展示。建议竖版 4∶5、1200 × 1500 像素以上，JPG、PNG 或 WebP，2 MB 以内。请勿提交他人肖像、品牌标识或他人 IP。</p></details>
    </section>'''
    return layout('城市组织者 · WaytoAGI 城市站', '认识各地的城市组织者和本期会场组织者，了解他们办过的活动。', body, 1, 'people', 'organizers/')


def city_current(c):
    name = c['name']
    if not CUR:
        return ''
    vs = cur_venues(name)
    extras = ''.join(extra_event(x) for x in CUR.get('additional', []) if x['city'] == name)
    if not vs:
        return extras
    dates = {v.get('date') or CUR['date'] for v in vs}

    def local_date(day):
        year = day[:4] + ' 年 ' if len(dates) == 1 or day[:4] != CUR['date'][:4] else ''
        return year + month_day(day)

    when = local_date(next(iter(dates))) if len(dates) == 1 else f'本城 {len(vs)} 场'
    page = recaps.NOTES.get(c['slug'], {}).get(str(CUR.get('no')), {})
    places = page.get('venues', [])
    rows = []
    for v in vs:
        venue = v['venue'] or name
        if len(vs) == len(places) == 1:
            venue = places[0] if not v['venue'] or v['venue'] in places[0] else venue + ' · ' + places[0]
        label = e(venue)
        if len(dates) > 1:
            label += ' · ' + local_date(v.get('date') or CUR['date'])
        credit_line = f'<span>本场组织者　{e("、".join(v["organizers"]))}</span>' if v['organizers'] else ''
        rows.append(f'<li><b>{label}</b>{credit_line}{outside(v["url"], "会场页")}</li>')
    story = recaps.writeup({**page, 'works': []}, places=len(places) > 1)
    if page.get('works'):
        story += f'<a class="text-link works-go" href="#work-{CUR["no"]}">看本场 {len(page["works"])} 件作品 ↓</a>'
    image = recaps.gallery(name, CUR.get('no'), page, lead=True)
    return f'''<section id="local-current" class="local-edition{' has-photo' if image else ''}">
        <div><p class="eyebrow">{when} · {CUR_LABEL} AI 切磋大会</p>
          <h2 id="ed-city-title">{e(CUR['theme'])}</h2>
          {story}<ul class="local-credits">{''.join(rows)}</ul>
          <div class="cta-row">{outside(CUR['gallery'],'看本期作品','btn sm')}
            {outside(CUR['recap'],'全国回顾','btn ghost sm') if CUR.get('recap') else ''}</div>
        </div>{image}</section>{extras}'''


def group_entry(c):
    if not c.get('group_qr'):
        return form_btn('city_signup', '登记进本城群'), ''
    name, image = e(c['name']), '../assets/qr/' + e(c['group_qr'])
    date_text = e(c.get('group_qr_updated') or '')
    stamp = f'<time datetime="{date_text}">{date_text} 更新</time>' if date_text else ''
    link = f'<a class="btn" href="{image}" data-open="qr-dialog" aria-haspopup="dialog" aria-controls="qr-dialog">进本城群</a>'
    dialog = f'''<dialog id="qr-dialog" class="qr" aria-labelledby="qr-title" aria-describedby="qr-hint">
        <form method="dialog"><button class="close" aria-label="关闭" autofocus>×</button></form>
        <h2 id="qr-title">WaytoAGI · {name}城市群</h2>
        <div class="qr-image"><img src="{image}" alt="{name}城市群入群二维码" width="248" height="248">
        <p role="status" hidden>群码加载失败，可先登记进群意向。</p></div>
        <p id="qr-hint">用微信扫码，或在微信里长按识别。<br>如果出现第二张群码，请再次识别。</p>
        <div class="qr-foot">{form_btn('city_signup', '登记进群意向', 'text-link')}{stamp}</div>
      </dialog>'''
    return link, dialog


def timeline(ed, city):
    number = ed['no']
    dates = '<br>'.join(day.replace('-', '.') for day in city_date_labels(ed, city))
    title = f'<a href="../index.html#round-{number}">{e(ed_label(ed))}</a>'
    if CUR and number == CUR.get('no'):
        return (f'<li class="report"><div><span>{dates}</span><h3>{title}</h3></div>'
                '<a class="text-link" href="#local-current">看本城现场 ↑</a></li>')
    row = recaps.entry(city, number, CITIES)
    hosts = list(dict.fromkeys(host for v in recorded_venues(ed) if v['city'] == city for host in v['organizers']))
    hosts = hosts or ed.get('organizers', {}).get(city, [])
    text = recaps.writeup({**row, 'works': []}, hosts=hosts)
    if row.get('works'):
        text += f'<a class="text-link works-go" href="#work-{number}">看本场 {len(row["works"])} 件作品 ↑</a>'
    summary = ed.get('intro', '')
    if not row.get('moments') and not row.get('works') and summary:
        text += f'<p class="round-about">{e(summary)}</p>'
    photos = recaps.gallery(city, number, row)
    cls = ' report-with-photo' if photos else ''
    return (f'<li class="report{cls}" id="city-round-{number}"><div><span>{dates}</span>'
            f'<h3>{title}</h3>{text}</div>{photos}</li>')


def neighbour_image(c):
    shot = city_guide.picture(c['slug'], editions_of(c['name']))
    if not shot:
        return ''
    edition, key = shot
    return recaps.image(key, f'{c["name"]} · {city_guide.label(edition["no"])}现场', '../', card=True)


def page_city(c):
    n = c['name']
    eds = editions_of(n)
    times = len(eds)
    latest = CUR['no'] if CUR else None
    photos = {k for row in recaps.NOTES.get(c['slug'], {}).values() for k in row.get('photos', [])}
    stats = [(c['region'], '所在区域')]
    if eds:
        stats += [(ym(FIRST.get(n)), '第一次参加'), (ym(city_dates(eds[-1], n)[-1]), '最近一次')]
    if photos:
        stats.append((f'{len(photos)} 张', '本站现场照'))
    if n in Q1024:
        q = Q1024[n]
        stats.append((f'{q["ci"]} 人', '1024 现场签到' + ('（联合会场）' if q['joint'] else '')))
    numbers = ''.join(f'<div><dt>{e(t)}</dt><dd>{e(v)}</dd></div>' for v, t in stats)
    orgs = ordered_orgs(c, with_venues=True)
    if orgs:
        org_intro = '按个人举办场次排序，场次相同时，最近办过活动的组织者在前。' if len(orgs) > 1 else ''
        if not c['organizers']:
            org_intro = '以下伙伴组织了本期切磋大会。'
        people = '<div class="honor">' + ''.join(honor_card(o,c,'../') for o in orgs) + '</div>'
    else:
        org_intro, people = '这里还没有公示的城市组织者。欢迎带着首场活动计划来申请。', ''
    signup, dialog = group_entry(c)
    if orgs:
        prefix = '组织者' if c['organizers'] else '本期会场'
        local_names = '、'.join(e(o['name']) for o in orgs)
        org_link, org_path = f'{prefix} · {local_names} ↓', '#organizers'
    else:
        org_link, org_path = '申请成为组织者 →', f'../join/index.html?city={quote(n)}#organizer'
    if org_intro:
        people = f'<p class="muted">{org_intro}</p>' + people
    events_city = c.get('events_city') or n
    events = c.get('events_url') or f"{site['links']['events']}/?city={quote(events_city)}"
    history = ('<ol class="timeline">'+''.join(timeline(ed, n) for ed in reversed(eds))+'</ol>'
               if eds else '<p class="muted">本城暂无已核实的历史参与记录。</p>')
    evs = sorted([x for x in EVENTS if x['city'] == n], key=lambda x:x['date'], reverse=True)
    specials = [ed for ed in EDITIONS if ed.get('local') and n in ed['cities']]
    if specials:
        history += '<h3 class="local-recap">本地番外</h3><ol class="timeline">' + ''.join(
            timeline(ed, n) for ed in reversed(specials)) + '</ol>'
    ev_rows = ''.join(
        f'<li><span>{e(x["date"])}</span><div>{outside(x["url"], x["title"])}'
        f'<small>{e(x["kind"])} · {e(x["host"])}</small></div><small>{int(x["checkins"])} 人签到</small></li>' for x in evs)
    ev_html = f'<ol class="timeline">{ev_rows}</ol>' if evs else ''
    ev_intro = (f'已收录 {len(evs)} 场，累计签到 {sum(int(x["checkins"]) for x in evs)} 人次。'
                if evs else '组织者可在活动结束后 3 天内提交活动成果，审核通过后在这里展示。')
    jsonld = as_json({'@context': 'https://schema.org', '@type': 'Organization', 'name': f'WaytoAGI {n}',
                      'parentOrganization': {'@type':'Organization','name':'WaytoAGI','url':site['links']['home']},'areaServed':n})
    intro = city_guide.summary(c, eds, ym(FIRST.get(n)), city_dates)
    cover = city_guide.hero(c, eds, latest, city_date_labels)
    period_count = f'参加 {times} 期全国切磋' if times else '同城社区'
    works = city_guide.selected_works(c, eds + specials, latest)
    jump_works = '<a class="text-link" href="#local-works">本城作品 ↓</a>' if works else ''
    jump_current = '<a class="text-link" href="#local-current">本期现场 ↓</a>' if cur_venues(n) else ''
    upcoming = site.get('next_edition')
    registration = signup_link(upcoming)
    if registration:
        registration = f'''<div class="local-signup" data-next-until="{upcoming['date']}" hidden>
          {registration}<p>{outside(upcoming['url'], '活动安排')} · 各城场次以当地通知为准</p></div>'''
    strip = city_guide.strip(NATIONAL, local=c, latest=latest) if eds else ''
    if strip:
        strip = f'''<div class="local-strip">
          <p>点期号看回顾。绿色有照片，描边有记录，灰色未收录，+ 代表番外。</p>{strip}</div>'''
    nearby = city_guide.nearby(c, CITIES, COUNT, lambda name: ym(FIRST[name]), neighbour_image)
    pictures = photo_dialog() if photos else ''
    body = f'''<section class="page-head city-head">
      <div class="wrap city-profile">
        <h1><span>{e(n)}</span><small>{period_count}</small></h1>
        <div class="city-brief">
          <p class="lead">{intro}</p>
          <div class="cta-row">{signup}{outside(events,'看本城活动','btn ghost')}</div>
          <div class="city-jumps">{jump_current}<a class="text-link" href="#local-history">看本城回顾 ↓</a>{jump_works}
            <a class="text-link" href="{org_path}">{org_link}</a></div>
        </div>
        {cover}
        <aside class="city-facts" aria-label="{e(n)}活动概况">
          <dl>{numbers}</dl>
          <p class="city-as-of">截至 {recaps.RECAPS["as_of"].replace("-", ".")} · 同城同一期只计一次</p>
          {registration}
        </aside>
      </div>
    </section>
    <div class="wrap city-body">
      {city_current(c)}
      <section data-upcoming="{e(events_city)}">
        <div class="subhead"><h2>近期活动</h2>{outside(events, '全部本城活动')}</div>
        <div data-agenda><p class="muted">本城最新排期和报名信息请查看活动平台。</p></div>
      </section>
      <section id="organizers">
        <div class="subhead"><h2>本城组织者</h2><a class="text-link" href="../join/index.html?city={quote(n)}#organizer">申请成为组织者 →</a></div>
        {people}
      </section>
      {works}
      <section id="local-history"><div class="subhead"><h2>AI 切磋大会 · {e(n)}回顾</h2><a class="text-link" href="../index.html#history">全国回顾 →</a></div>{strip}{history}</section>
      <section class="local-events"><h2>本城收录活动</h2><p class="muted">{ev_intro}</p>{ev_html}
        <div class="cta-row">{form_btn('event_result','提交活动成果','btn sm')}<a class="text-link" href="../rules/index.html#listing">收录规范 →</a></div>
      </section>
      {nearby}
      <section class="organize"><h2>在{e(n)}办活动</h2>
        <ul class="checks">
          <li>社区活动登记即办，不抽成。请在活动平台发布并选择本城。</li>
          <li>活动页和海报放「关于 WaytoAGI」统一介绍，使用官方标识原件。</li>
          <li>现场扫码签到，活动后 3 天内提交活动成果。</li>
          <li>引入赞助、商业合作、政府或境外合作，按活动分级提前报备。单场合作社区署名须提前 7 天报备。</li>
        </ul>
        <div class="cta-row"><a class="btn ghost sm" href="../rules/index.html#grade">活动分级自查</a>{form_btn('event_report','活动报备','btn sm')}</div>
      </section>
    </div>{dialog}{pictures}
    <script type="application/ld+json">{jsonld}</script>'''
    return layout(f'WaytoAGI {n} · 城市站', f'查看{n}的城市群、活动、组织者和 {times} 场 AI 切磋大会参与记录。', body, 1, 'city', c['slug'] + '/')


def page_rules():
    r = '../'
    factors = [('sponsor', '引入赞助，或与企业、园区联名', 'B'), ('cosign', '单场活动以「合作社区：WaytoAGI」署名', 'B'), ('big', '规模较大（以城市运营通知为准）', 'B'),
               ('order', '总部介绍的商业合作，或以 WaytoAGI 名义签约、报价', 'C'), ('national', '全国联动活动的分会场', 'C'),
               ('gov', '政府、协会或青年组织合作', 'D'), ('abroad', '在港澳或境外举办', 'D'), ('media', '有媒体采访', 'D')]
    fac_html = ''.join(f'<label class="check"><input type="checkbox" data-level="{lv}" value="{k}"><span>{e(t)}</span></label>' for k, t, lv in factors)
    body = f'''
<section class="page-head">
  <div class="wrap">
    <h1>城市站规则<small>{e(site['rules_version'])}</small></h1>
    <p class="lead">同城可有多位组织者，彼此平级，活动不限场次。每城一页，由总部统一维护。</p>
    <nav class="toc" aria-label="本页目录"><a href="#roles">角色</a><a href="#join">加入</a><a href="#cosign">单场合作社区</a><a href="#multi">同城多位组织者</a><a href="#grade">活动分级</a><a href="#listing">收录规范</a><a href="#fund">城市基金</a><a href="#redline">红线与处理</a></nav>
  </div>
</section>
<div class="wrap rules">
  <section id="roles" class="rsec">
    <h2>角色</h2>
    <ul class="dl">
      <li><b>组织者</b><span>每城不限人数，彼此平级。在本城办活动，可带自己的团队，人手自行安排。</span></li>
      <li><b>怎么产生</b><span>申请后试办首场，合格即在城市页公示。</span></li>
      <li><b>认可</b><span>帮周边新城市办成第一场的组织者，会在人物卡上获得荣誉标签；总部介绍商业合作时参考组织者的活动记录。</span></li>
    </ul>
    <p class="muted" style="margin-top:12px">园区、OPC 社区、联合办公空间、高校、协会和海外社群是合作伙伴，按机构合作管理，不占个人身份。来参加活动、帮忙的人统称参与者，不设头衔。</p>
  </section>

  <section id="join" class="rsec">
    <h2>怎么成为组织者</h2>
    <div class="grid g3">
      <div class="card"><span class="tag">组织者</span><h3>个人或团队</h3><p class="muted">有首场的场地和计划就能申请。团队可以起一个展示名。</p></div>
      <div class="card"><span class="tag">合作伙伴 · 空间</span><h3>园区、OPC 社区、联合办公空间</h3><p class="muted">能稳定提供场地，指定 1 名对接人；活动由组织者或总部搭档完成。</p></div>
      <div class="card"><span class="tag">合作伙伴 · 机构</span><h3>高校社团、青年组织、港澳及海外社群</h3><p class="muted">提交书面合作说明；涉及政府、协会或境外合作的事项逐项授权。</p></div>
    </div>
    <ol class="steps">
      <li><b>申请登记</b><span>城市运营通过预留微信联系；场地或机构合作按所提供资源对接</span></li>
      <li><b>试办首场</b><span>60 天内按收录规范办第一场，期间显示「筹备中」，不对外使用 WaytoAGI 名义签约</span></li>
      <li class="on"><b>正式组织者</b><span>首场达到合格标准（以城市运营通知为准），在城市页公示团队名和活动记录</span></li>
      <li><b>每年续期</b><span>连续 6 个月无合规活动转为休眠，重新办活动即可恢复</span></li>
    </ol>
    <p class="muted">参加活动无需申请成为组织者。可从城市页进群或登记意向。</p>
  </section>

  <section id="cosign" class="rsec">
    <h2>单场合作社区</h2>
    <p class="muted">只想办一场、希望 WaytoAGI 以合作社区身份署名的个人、团队或其他社区，不需要先成为组织者，按 B 级报备。</p>
    <ul class="dl">
      <li><b>署名</b><span>统一写「合作社区：WaytoAGI」或「支持社区：WaytoAGI」，不得写主办、联合主办或官方。</span></li>
      <li><b>报备</b><span>活动前 7 天填活动报备，勾选「单场合作社区」；城市运营 3 个工作日内回复，确认后才可署名。</span></li>
      <li><b>社区提供</b><span>标识原件与「关于 WaytoAGI」介绍；本城城市群转发一次。公众号与全国渠道宣发另行申请，由总部决定。</span></li>
      <li><b>你需要做到</b><span>按收录规范办；不收费，赞助在报名页写明；活动后 3 天内提交活动成果。审核通过的活动收录到城市页。</span></li>
      <li><b>转正</b><span>同一主体办满 2 场合格活动，可申请转为正式组织者或长期合作伙伴。</span></li>
      <li><b>不接</b><span>商业推广、卖课、引流到付费群、无实际活动内容的挂名。</span></li>
    </ul>
    <div class="cta-row">{form_btn('event_report', '申请单场合作社区')}</div>
  </section>

  <section id="multi" class="rsec">
    <h2>同城多位组织者</h2>
    <ul class="dl">
      <li><b>平级</b><span>同城组织者彼此平级，各自带团队办活动。本城排期和城市群由城市运营统筹。</span></li>
      <li><b>展示顺序</b><span>全国和城市页按个人已收录的举办场次从多到少排列。场次相同，最近办过活动的在前。「本期」按活动日期从近到远排列，同场按公开署名顺序展示。</span></li>
      <li><b>命名</b><span>「WaytoAGI · 城市名」只由总部使用；组织者团队可用「WaytoAGI 城市名 · 团队名」。个人头衔只用「组织者」，不得自称城市负责人、区域负责人、城市代理或总代。</span></li>
      <li><b>城市群</b><span>每城一个长期群，由总部账号建群，本城组织者任管理员。组织者可另建活动群，但不得冠以城市群名义，不得收取群费。</span></li>
      <li><b>撞期</b><span>活动在活动站选择本城发布，组织者都能看到本城排期；同城同时段可并行；仅在争用场地、预算或联动名额时由城市运营协调。</span></li>
      <li><b>全国联动</b><span>切磋大会等全国活动，每位正式组织者都可报名分会场，各会场分别满足场地和签到要求。</span></li>
      <li><b>争议</b><span>相关组织者先自行沟通；5 个工作日内无法解决的，交城市运营裁定。</span></li>
    </ul>
  </section>

  <section id="grade" class="rsec">
    <h2>活动分级</h2>
    <p class="muted">越涉及品牌背书、资金、政府或境外合作，审核越前置；普通社区活动登记即办。</p>
    <div class="grade-tool" hidden>
      <fieldset class="card"><legend>勾选这场活动的情况</legend>{fac_html}<p class="muted small">都不勾，就是普通社区活动。</p></fieldset>
      <div class="card grade-out" data-grade-out aria-live="polite"><p>可按下表核对活动级别。</p></div>
    </div>
    {grade_table()}
    <div class="tablebox"><table>
      <thead><tr><th scope="col">适用情形</th><th scope="col">须交材料</th></tr></thead>
      <tbody>
        <tr><td>所有活动</td><td>3 天内提交活动成果：活动站链接、扫码签到人数、获准公开的现场照片</td></tr>
        <tr><td>引入赞助</td><td>对应的收支明细</td></tr>
        <tr><td>有商业交付</td><td>交付验收与甲方反馈；约定分成的另登记结算</td></tr>
        <tr><td>专项授权或官方媒体稿</td><td>按授权要求复盘；官方稿件发布前送审</td></tr>
      </tbody></table></div>
    <div class="cta-row">{form_btn('event_report', 'B / C / D 级活动报备')}</div>
  </section>

  <section id="listing" class="rsec">
    <h2>收录规范</h2>
    <p class="muted">组织者自办活动不限场次、不抽成。满足以下五项的活动收录到城市页，并计入组织者活动记录。</p>
    <ul class="checks cols">
      <li><b>发布</b>在活动站发布</li>
      <li><b>官方介绍</b>活动页底部和海报放「关于 WaytoAGI」统一介绍</li>
      <li><b>品牌素材</b>使用总部提供的标识原件，不重画、不变形、不改色</li>
      <li><b>签到</b>现场扫活动站签到码</li>
      <li><b>照片</b>活动后 3 天内上传现场照片</li>
    </ul>
    <p class="muted">试行期内暂不办公开收费活动。活动结束后 3 天内用「提交活动成果」表提交活动站链接、签到人数和现场照片，审核通过即收录到本城页面。请勿提交报名名单。</p>
  </section>

  <section class="rsec"><h2>提交活动成果</h2><p>活动结束后 3 天内提交，审核通过即收录到本城页面，并计入你的活动记录。查进度或更正，写在表单「补充说明」里注明原活动名和日期。</p>{form_btn('event_result', '提交活动成果')}</section>
  <section id="fund" class="rsec">
    <h2>商业合作与城市基金</h2>
    <div class="fund">
      <div class="fund-bar" aria-hidden="true"><span style="flex:8">80% 执行的组织者</span><span style="flex:2">20%</span></div>
      <ul class="dl">
        <li><b>比例</b><span>总部介绍给城市的商业合作，原则上按书面约定基数的 20% 进城市基金、80% 归执行组织者。开工前确认基数、成本、税费、退款与结算日期；非标项目单议。</span></li>
        <li><b>授权</b><span>以 WaytoAGI 名义签约或对外报价，须总部一单一授权。</span></li>
        <li><b>用途</b><span>城市基金用于城市运营人力、物料、切磋大会和城市活动支持。</span></li>
        <li><b>公示</b><span>每季度向本城组织者公示基金收入与支出汇总。</span></li>
      </ul>
    </div>
  </section>

  <section id="redline" class="rsec">
    <h2>红线与处理</h2>
    <div class="grid g2">
      <div class="card"><h3>通用规则</h3><ul class="checks">
        <li>不得自称官方、总部或城市代理，不冒用大厂、嘉宾、赞助方名义</li>
        <li>试行期内暂不办公开收费活动；不私下收费、不收群费，不把成员引到个人付费群</li>
        <li>报名名单不导出给第三方；拍照须在报名须知中说明</li>
        <li>不夸大 AI 能力，不做收益承诺，不涉及投资理财、医疗和政治议题</li>
        <li>不以官方身份接受采访或发声明，统一转总部</li>
        <li>大型活动确认场地容量和疏散通道；有未成年人参加须取得监护人同意</li>
      </ul></div>
      <div class="card"><h3>违规处理</h3><ol class="ladder"><li>提醒修改</li><li>不收录</li><li>暂停资格</li><li>取消身份</li></ol><p class="muted">私下收费、导出成员数据、冒用官方名义的，直接暂停资格，核实后决定是否取消。</p></div>
    </div>
  </section>
</div>'''
    return layout('城市站规则 · WaytoAGI 城市站', 'WaytoAGI 城市站规则（试行）：角色、怎么成为组织者、同城多位组织者、活动分级、收录规范与城市基金。', body, 1, 'rules', 'rules/')


def page_join():
    r = '../'
    body = f'''
<section class="page-head">
  <div class="wrap">
    <h1>加入与报备</h1>
    <p class="lead">申请办活动、登记进群或提交活动资料。微信仅用于跟进，公示名称前会另行征得同意。</p>
    <nav class="toc join-toc" aria-label="加入与报备快捷入口">
      <a href="#organizer">申请成为组织者</a><a href="#signup">登记进群</a>
      <a href="#report">活动报备</a><a href="#result">提交活动成果</a>
    </nav>
  </div>
</section>
<div class="wrap join">
  <div class="grid g2">
    <section class="card entry" id="organizer">
      <span class="num">01</span><h2>申请成为组织者</h2>
      <p class="city-hint" data-join-city hidden></p>
      <p class="muted">个人或团队都可以申请；园区、空间和机构请在表单里选「合作伙伴」。组织者填写首场计划；合作伙伴只需说明可提供的资源或合作意向，不必承诺主办。</p>
      <ol class="mini"><li>城市运营通过微信联系</li><li>60 天内试办首场</li><li>达标后另征得本人同意再公示</li></ol>
      {form_btn('organizer_apply', '填写申请', hint=True)}
    </section>
    <section class="card entry" id="signup">
      <span class="num">02</span><h2>登记我的城市</h2>
      <p class="muted">想认识同城伙伴，可先登记进群意向。已有群的城市由城市运营协助加入，其他城市在人数足够后开群。</p>
      <ol class="mini"><li>留下城市和联系方式</li><li>城市运营通过微信联系你</li><li>本城开群时第一时间通知</li></ol>
      {form_btn('city_signup', '登记城市', hint=True)}
    </section>
    <section class="card entry" id="report">
      <span class="num">03</span><h2>活动报备</h2>
      <p class="muted">B、C、D 级活动在这里报备或申请授权：引入赞助、单场合作社区署名、商业合作、政府或境外合作、媒体采访。</p>
      <ol class="mini"><li>先用活动分级确认级别</li><li>按级别提前提交</li><li>城市运营或总部确认</li></ol>
      {form_btn('event_report', '提交报备', hint=True)}<a class="btn ghost sm" href="{r}rules/index.html#grade">活动分级自查</a>
    </section>
    <section class="card entry" id="result">
      <span class="num">04</span><h2>提交活动成果</h2>
      <p class="muted">活动结束后 3 天内提交活动站链接、签到人数和现场照片。审核通过即收录到本城页面，并计入你的活动记录。</p>
      <ol class="mini"><li>按收录规范办活动</li><li>3 天内提交成果</li><li>审核通过后上城市页</li></ol>
      {form_btn('event_result', '提交成果', hint=True)}<a class="btn ghost sm" href="{r}rules/index.html#listing">收录规范</a>
    </section>
  </div>
  <section class="card faq">
    <h2>常见问题</h2>
    <details><summary>同一个城市已经有组织者了，我还能申请吗？</summary><p>可以。同城可以有多位组织者，各自带团队办活动，彼此平级；排期和城市群由城市运营统筹。</p></details>
    <details><summary>需要配副手或固定团队吗？</summary><p>不强制。人手由组织者自行安排。</p></details>
    <details><summary>办活动要交钱或被抽成吗？</summary><p>不用。组织者自办社区活动不抽成；试行期内也暂不办公开收费活动。总部介绍的商业合作原则上按书面约定基数的 20% 进城市基金，用于反哺城市运营。</p></details>
    <details><summary>我只想办一场，能让 WaytoAGI 作为合作社区吗？</summary><p>可以。活动前 7 天提交活动报备并勾选「单场合作社区」，确认后按「合作社区：WaytoAGI」署名，不需要先成为组织者。详见<a href="{r}rules/index.html#cosign">单场合作社区规则</a>。</p></details>
    <details><summary>办完活动，成果交到哪里？</summary><p>活动结束后 3 天内填「提交活动成果」表：活动站链接、签到人数、现场照片。审核通过后收录到本城页面。需要查进度或更正，在表单「补充说明」里注明原活动名和日期。</p></details>
    <details><summary>办多少场有限制吗？</summary><p>不限场次。按收录规范办的活动，都会进本城记录。</p></details>
  </section>
</div>'''
    return layout('加入与报备 · WaytoAGI 城市站', '申请成为 WaytoAGI 城市组织者、登记城市、提交活动报备。', body, 1, 'join', 'join/')


def build():
    recaps.validate(CITIES, EDITIONS, CUR)
    for ed in [CUR, *ARCHIVES.values()]:
        for venue in (ed or {}).get('venues', []):
            validate_credits(venue)
            if venue.get('date'):
                day = date_of(venue['date'])
                require(day.isoformat() == venue['date'] and day <= date_of(ed['updated']),
                        f'{venue["city"]} 会场日期格式不符或晚于核对日，未举办场次应单列')
    manifest = json.loads((ROOT / 'assets' / 'logo' / 'source-manifest.json').read_text('utf-8'))
    for logo, source in ((LOGO_FILE, LOGO_SOURCE), (DARK_LOGO, DARK_SOURCE)):
        want = next(v['sha256'] for v in manifest['variants'] if v['file'] == source)
        require(hashlib.sha256((ROOT / 'assets' / logo).read_bytes()).hexdigest() == want,
                f'Logo 与官方素材清单不一致：{logo}')
    require(all(c['region'] in REGIONS for c in CITIES), '未登记的大区')
    slugs = [c['slug'] for c in CITIES]
    for sl in slugs:
        if not SLUG_RE.fullmatch(sl or ''):
            raise SystemExit(f'城市 slug 不合法：{sl!r}（只能用小写字母开头，含小写字母、数字和 -）')
        if not (DIST / sl).resolve().is_relative_to(DIST.resolve()):
            raise SystemExit(f'城市 slug 越出 hq/：{sl!r}')
    if len(slugs) != len(set(slugs)):
        raise SystemExit('城市 slug 重复')
    if RESERVED & set(slugs):
        raise SystemExit(f'城市 slug 与保留路径冲突：{sorted(RESERVED & set(slugs))}')
    used_codes = set()
    for c in CITIES:
        if c.get('events_url'):
            check_url(c['events_url'])
        names = [n.strip().casefold() for o in c['organizers'] for n in [o['name'], *o.get('aliases', [])]]
        require(all(names) and len(names) == len(set(names)), f'{c["name"]} 组织者姓名或别名为空或重复')
        for key in ('group_qr',):
            if c.get(key) and not SAFE_FILE.fullmatch(c[key]):
                raise SystemExit(f'{c["name"]} 的 {key} 只能是文件名：{c[key]!r}')
        for o in c['organizers']:
            if portrait_of(o) and not SAFE_FILE.fullmatch(portrait_of(o)):
                raise SystemExit(f'{c["name"]} {o["name"]} 的人物形象只能是文件名：{portrait_of(o)!r}')
        if c.get('group_qr'):
            qr = ROOT / 'assets' / 'qr' / c['group_qr']
            require(qr.is_file() and not qr.is_symlink() and qr.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp'},
                    f'{c["name"]} 缺少有效的群码图片')
            date_of(c.get('group_qr_updated'))
            fingerprint = hashlib.sha256(qr.read_bytes()).hexdigest()
            require(fingerprint not in used_codes, f'{c["name"]} 与另一城市的群码文件完全相同')
            used_codes.add(fingerprint)
        for o in c['organizers']:
            pic = portrait_of(o)
            if pic:
                f = ROOT / 'assets' / 'people' / pic
                if not f.exists():
                    raise SystemExit(f'{c["name"]} {o["name"]} 的人物形象不存在：assets/people/{pic}')
                if f.suffix.lower() not in ('.jpg', '.jpeg', '.png', '.webp'):
                    raise SystemExit(f'人物形象只支持 jpg、png、webp：{pic}')
                if f.stat().st_size > 2 * 1024 * 1024:
                    raise SystemExit(f'人物形象超过 2MB，请压缩后再放：{pic}')
    # 只发布已配置的群入口，避免将待验码的素材带到公开目录。
    allowed_codes = {c['group_qr'] for c in CITIES if c.get('group_qr')}

    def ignore_unused(folder, files):
        if Path(folder) == ROOT / 'assets' / 'qr':
            return [f for f in files if f != '.gitkeep' and f not in allowed_codes]
        return []

    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / 'assets').mkdir(parents=True)
    shutil.copytree(ROOT / 'assets', DIST / 'assets', dirs_exist_ok=True, ignore=ignore_unused)
    # 栏目样式在构建时合并，首屏无需新增请求。
    for suffix, parts in [('css', ('site', 'chrome', 'recaps', 'guide')), ('js', ('chrome', 'site'))]:
        pieces = [(ROOT / 'src' / f'{part}.{suffix}').read_text('utf-8') for part in parts]
        (DIST / 'assets' / f'site.{suffix}').write_text('\n'.join(pieces), 'utf-8')
    lang_scripts = [(ROOT / 'src' / f'{part}.js').read_text('utf-8') for part in ('chrome', 'locale')]
    (DIST / 'assets/locale.js').write_text('\n'.join(lang_scripts), 'utf-8')
    for asset in ('locale.css', 'sky.js', 'rainbow.css', 'rainbow.js', 'atlas.js'):
        shutil.copy(ROOT / 'src' / asset, DIST / 'assets' / asset)
    pages = {'index.html': page_home(), 'all/index.html': page_all(), 'rules/index.html': page_rules(), 'join/index.html': page_join(), 'organizers/index.html': page_people()}
    for c in CITIES:
        pages[f'{c["slug"]}/index.html'] = page_city(c)
    translated = locales.pages(sys.modules[__name__])
    pages.update(translated)
    for path, content in pages.items():
        p = DIST / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(line.rstrip() for line in content.splitlines()) + "\n", encoding="utf-8")
    base = site['base_url'].rstrip('/')
    urls = [''] + ['all/', 'organizers/', 'rules/', 'join/'] + [c['slug'] + '/' for c in CITIES]
    urls.extend(path.removesuffix('index.html') for path in translated)
    (DIST / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(f'<url><loc>{base}/{u}</loc></url>\n' for u in urls) + '</urlset>\n')
    print(f'生成 {len(pages)} 个页面到 hq/（城市页 {len(CITIES)} 个）')


if __name__ == '__main__':
    build()
