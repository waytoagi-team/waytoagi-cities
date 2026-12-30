"""城市站外文页面。复用中文站同一份城市、署名、排序、日期、图片与表单。"""
from datetime import datetime, timedelta, timezone
from html import escape as e
import json
from pathlib import Path
from urllib.parse import quote

import chrome
import city_guide
import recaps

DATA = Path(__file__).resolve().parents[1] / 'data'
TEXT = json.loads((DATA / 'locale_ui.json').read_text('utf-8'))
TRANSLATIONS = json.loads((DATA / 'translations.json').read_text('utf-8'))
PAGES = {'': 'root', 'all/': 'directory', 'organizers/': 'peopleTitle',
         'rules/': 'rulesTitle', 'join/': 'joinTitle'}
FORMS = {'signup': 'city_signup', 'organizer': 'organizer_apply',
         'report': 'event_report', 'result': 'event_result'}


def linked(href, label, cls='text-link', *, zh=False):
    extra = ' · 中文' if zh else ''
    target = ' target="_blank" rel="noopener"' if href.startswith('https:') else ''
    mark = ' <span aria-hidden="true">↗</span>' if target else ''
    language = ' hreflang="zh"' if zh else ''
    return f'<a class="{cls}" href="{e(href)}"{target}{language}>{e(label)}{extra}{mark}</a>'


def alternatives(base, page):
    if page not in chrome.TRANSLATED:
        return ''
    return '\n'.join(f'<link rel="alternate" hreflang="{lang}" href="{base}/'
                     f'{"" if lang == "zh" else lang + "/"}{page}">' for lang in chrome.LANGS)


class Localized:
    def __init__(self, core, lang):
        self.b, self.lang = core, lang
        self.t = TEXT[lang]
        self.d = TRANSLATIONS[lang]
        self.cities = {c['slug']: c for c in core.CITIES}
        self.recent = {core.person_id(c, o): i for i, (c, o) in enumerate(core.all_people(current=True))}
        self.dated = self.t['asof'].format(date=recaps.RECAPS['as_of'])
        self.names = {slug: self.d['cities'].get(slug, c['name']) for slug, c in self.cities.items()}

    def label(self, key, **values):
        return e(self.t[key].format(**values))

    def event_title(self, ed):
        n = ed['no']
        number = self.t['round'].format(n=n) if isinstance(n, int) else self.t['special']
        title = self.d['rounds'].get(str(n)) or ed['theme'] + ' · 中文'
        return f'{number} · {title}'

    def city_target(self, slug):
        if slug + '/' in chrome.TRANSLATED:
            return self.up + slug + '/index.html', ''
        return self.root + slug + '/index.html', ' · 中文'

    def city_terms(self, c):
        parts = [c['name'], c['slug'], self.names[c['slug']], *c.get('search_aliases', [])]
        return ' '.join(parts)

    def navigation(self, page, title):
        t, up = self.t, self.up
        home = up + 'index.html' if page else ''
        active = {'all/': 'all', 'organizers/': 'people', 'join/': 'join', 'rules/': 'rules'}.get(page)
        home_item = ' aria-current="page"' if not page else ''
        brand = f'<a href="{up}index.html" class="brand-city"{home_item}>{e(t["station"])}</a>'
        top = ''
        tabs = [('all', 'all/index.html'), ('people', 'organizers/index.html')]
        if self.b.CUR:
            tabs.append(('edition', home + '#edition'))
        tabs.extend([('history', home + '#history'), ('rules', 'rules/index.html'), ('join', 'join/index.html')])
        for key, href in tabs:
            current = ' aria-current="page"' if key == active else ''
            if key == 'all' and page not in PAGES:
                current = ' aria-current="location"'
            base = '' if '#' in href else up
            top += f'<a data-page="{key}" href="{base}{href}"{current}>{e(t[key])}</a>'
        quick = ''.join(chrome.link(up + 'join/index.html#' + key, t[key]) for key in FORMS)
        if self.b.CUR:
            quick += chrome.link(home + '#venues', t['venue'])
        quick += chrome.link(home + '#history', t['archive'])
        quick += chrome.link(up + 'rules/index.html#grade', t['level'])
        quick += linked(self.b.site['links']['events'], t['events'], 'ext', zh=True)
        quick += linked(chrome.LANGS[self.lang]['home'], t['return'], 'tiny-exit')
        search = '#directory-q' if page == 'all/' else up + 'all/index.html#directory-q'
        header = chrome.navigation(self.root, self.lang, page, self.logo, brand, search, t, top, quick)
        crumbs = chrome.breadcrumb(self.root, self.lang, title, page not in PAGES) if page else ''
        return header, crumbs

    def render(self, page):
        self.up = '../' if page else ''
        r = self.root = self.up + '../'
        self.logo = self.b.logo(r).replace('WaytoAGI 主站', 'WaytoAGI')
        t = self.t
        title = t[PAGES[page]] if page in PAGES else self.names[page.rstrip('/')]
        header, crumbs = self.navigation(page, title)
        if page in PAGES:
            desc, content = getattr(self, 'page_' + (page.rstrip('/') or 'home'))()
        else:
            desc, content = self.page_city(self.cities[page.rstrip('/')])
        base = self.b.site['base_url'].rstrip('/')
        canonical = f'{base}/{self.lang}/{page}'
        name = e(title + ' · WaytoAGI')
        chrome_bottom = chrome.footer(r, self.lang, page, self.logo)
        return f'''<!doctype html>
<html lang="{self.lang}" data-sky="day">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canonical}">
{alternatives(base, page)}
<meta property="og:url" content="{canonical}">
<meta property="og:title" content="{name}">
<meta property="og:description" content="{e(desc)}">
<meta name="theme-color" content="#ffffff">
<script src="{r}assets/sky.js"></script>
<link rel="stylesheet" href="{r}assets/site.css">
<link rel="stylesheet" href="{r}assets/locale.css">
<script src="{r}kit/v1.js" data-chrome="none" defer></script>
<script src="{r}assets/locale.js" defer></script>
</head>
<body class="international">
<a href="#main" class="skip">{e(t["skip"])}</a>
{header}
<main id="main">{crumbs}
<section class="page-head"><div class="wrap"><h1>{e(title)}</h1><p class="lead">{e(desc)}</p></div></section>
<div class="wrap inside">{content}</div>
</main>
{chrome_bottom}
</body></html>'''

    def filters(self, ident, prompt, tags, *, latest=False):
        chips = ''.join(f'<button class="chip" type="button" data-option="{e(value)}" '
                        f'aria-pressed="{str(not value).lower()}">{e(label)}</button>' for value, label in tags)
        checkbox = ''
        if latest:
            checkbox = f'<label><input type="checkbox" data-latest> {self.label("only")}</label>'
        return f'''<div class="intl-tools" hidden>
        <input type="search" id="{ident}-q" maxlength="48" placeholder="{self.label(prompt)}" aria-label="{self.label(prompt)}">
        <div class="chips" role="group" aria-label="{self.label("groupBy")}">{chips}</div>
        <div class="filter-line">{checkbox}<span role="status">{self.label("count")} <b data-total></b></span>
          <button type="button" class="text-link" data-reset>{self.label("clear")}</button></div>
        <p data-none hidden>{self.label("empty")} {linked(self.up + "join/index.html#signup", self.t["signup"])}</p>
        </div>'''

    def page_all(self):
        b, t = self.b, self.t
        regions = [('', t['filterAll'])] + [(r, self.d['regions'][r]) for r in b.REGIONS]
        lead = self.label('overview', n=len(b.COUNT))
        body = f'<p class="muted">{e(self.dated)} · {lead}</p><section data-search-list="region">'
        body += self.filters('directory', 'ph', regions, latest=bool(b.CUR))
        cards = []
        for c in b.ranked_cities():
            slug, name = c['slug'], c['name']
            url, mark = self.city_target(slug)
            times = b.COUNT.get(name, 0)
            since = self.label('first', date=b.FIRST[name][:7]) if times else ''
            total = self.label('once' if times == 1 else 'timecount', n=times)
            cover = next((v['photos'][0] for v in reversed(recaps.NOTES.get(slug, {}).values()) if v.get('photos')), None)
            photo = recaps.image(cover, self.names[slug] + ' · ' + self.d['kinds'][recaps.IMAGES[cover]['kind']],
                                  self.root, card=True) if cover else ''
            cards.append(f'''<a class="city-card" data-item data-city="{e(name)}" data-region="{e(c["region"])}"
                 data-terms="{e(self.city_terms(c))}" data-active="{int(bool(b.cur_venues(name)))}" href="{url}">
                {photo}<div><b>{e(self.names[slug])}</b><small>{mark}</small><span>{total} · {since}</span></div></a>''')
        body += f'<div class="city-grid" data-items>{"".join(cards)}</div></section>'
        return t['regionText'], body

    def person(self, c, o):
        b = self.b
        pid = b.person_id(c, o)
        n = b.activity_stats(c, o)[0]
        name = o['name']
        terms = ' '.join([self.city_terms(c), name, *o.get('aliases', [])])
        href = self.root + c['slug'] + '/index.html#' + pid
        role = 'venue' if o.get('venue_only') else 'city'
        count = self.label('hostedOne' if n == 1 else 'hosted', n=n)
        return f'''<li data-item data-terms="{e(terms)}" data-role="{role}" data-id="{e(pid)}" data-count="{n}"
                data-active="{int(b.in_current(c, o))}" data-recent="{self.recent[pid]}">
            <a href="{href}" hreflang="zh"><b>{e(name)}</b> <span>{e(self.names[c["slug"]])}</span>
            <span>{count} · 中文 →</span></a></li>'''

    def page_organizers(self):
        b, t = self.b, self.t
        items = b.all_people()
        tabs = [('', t['filterAll'], len(items)), ('city', t['cityHost'], sum(len(c['organizers']) for c in b.CITIES))]
        if b.CUR:
            tabs.append(('current', t['recentHosts'], sum(b.in_current(c, o) for c, o in items)))
        filters = self.filters('people', 'findperson', [(s, f'{label} {n}') for s, label, n in tabs])
        rows = ''.join(self.person(c, o) for c, o in items)
        return t['hostOrder'], f'''<section data-search-list="scope"><p class="muted">{e(self.dated)}</p>{filters}
        <ul class="intl-people" data-items>{rows}</ul></section>'''

    def latest(self):
        b, cur, t = self.b, self.b.CUR, self.t
        if not cur:
            return ''
        venues = cur['venues']
        n = len({v['city'] for v in venues})
        counts = self.label('latest', cities=n, venues=len(venues))
        title = self.event_title(b.EDITIONS[-1])
        entries = []
        for v in venues:
            city = b.BY_NAME[v['city']]
            name = self.names[city['slug']] + (' · ' + v['venue'] if v['venue'] else '')
            link = linked(v['url'], name, 'venue-anchor', zh=True)
            hosts = ' · '.join(e(s) for s in v['organizers'])
            entries.append(f'<li>{link}<span>{e(v.get("date") or cur["date"])} {hosts}</span></li>')
        extra = ''
        for row in cur.get('additional', []):
            key = b.BY_NAME[row['city']]['slug']
            label = self.names.get(key, row['city'])
            if key == 'xian' and row['date'] == '2027-01-01':
                label = t['xian']
            start, end = row['time'].split('–')
            def local_time(stamp):
                local = datetime.fromisoformat(row['date'] + 'T' + stamp + '+08:00')
                return local.astimezone(timezone(timedelta(hours=9))).strftime('%H:%M')
            hours = e(row['time']) + ' UTC+8'
            if self.lang in ('ja', 'ko'):
                zone = 'JST' if self.lang == 'ja' else 'KST'
                hours += f' · {local_time(start)}–{local_time(end)} {zone}'
            cutoff = row.get('deadline', '')
            closed = f'<p>{self.label("closed")}</p>' if cutoff and cutoff[:10] < recaps.RECAPS['as_of'] else ''
            extra += f'''<div class="more-event" data-through="{e(row["date"])}">
            {linked(row["url"], label, zh=True)}<p>{e(row["date"])} · {hours}</p>
            {closed}</div>'''
        gallery = linked(cur['gallery'], t['resultsLink'], zh=True) if cur.get('gallery') else ''
        return f'''<section class="intl-group" id="edition">
         <p>{self.label("show")} · {e(cur["date"])}</p>
         <h2>{e(title)}</h2><p>{counts} · {e(self.dated)}</p>
         <div class="cta-row">{linked("organizers/index.html?scope=current", t["recentHosts"], "btn ghost")}{gallery}</div>
         {extra}
         <details id="venues"><summary>{self.label("venue")} ({len(venues)})</summary>
            <ul class="intl-venues">{"".join(entries)}</ul></details></section>'''

    def next_signup(self):
        item = self.b.site.get('next_edition')
        if not item or not item.get('registration'):
            return ''
        return linked(item['registration'], self.t['registerNext'], 'btn sm', zh=True)

    def page_home(self):
        b, t = self.b, self.t
        intro = self.label('overview', n=len(b.COUNT))
        action = linked('all/index.html', t['search'], 'btn primary') + linked('join/index.html#organizer', t['organizer'], 'btn ghost')
        launch = f'<div class="cta-row">{action}</div><p class="fine">{e(self.dated)} · {intro}</p>'
        nxt = b.site.get('next_edition')
        if nxt:
            next_title = t['nextText'] if nxt['date'] == '2027-01-24' else nxt['title'] + ' · 中文'
            launch += f'''<section class="intl-group" data-through="{e(nxt["date"])}"><p>{self.label("next")} · {e(nxt["date"])}</p>
            <h2>{e(next_title)}</h2><div class="next-actions">{self.next_signup()}{linked(nxt["url"], t["allEvents"], zh=True)}</div>
            <p class="muted">{self.label("localNotice")}</p></section>'''
        rows = []
        years = set()
        for ed in reversed(b.EDITIONS):
            names = [b.BY_NAME[name] for name in ed.get('cities', [])]
            dates = b.round_dates(ed)
            year = dates[0][:4]
            years.add(year)
            title = self.event_title(ed)
            terms = ' '.join([title, str(ed['no']), *dates, *(self.city_terms(c) for c in names)])
            links = ''
            for c in names:
                slug = c['slug']
                url, mark = self.city_target(slug)
                links += chrome.link(url, self.names[slug] + mark)
            rows.append(f'''<details data-item data-year="{year}" data-terms="{e(terms)}" id="round-{ed["no"]}">
              <summary><time>{b.stamp(ed, full=True)}</time><b>{e(title)}</b></summary>
              <div class="intl-links">{links}</div></details>''')
        tabs = [('', t['filterAll'])] + [(year, year) for year in sorted(years, reverse=True)]
        filters = self.filters('round', 'findround', tabs)
        past = f'''<section class="intl-group" id="history" data-search-list="year">
        <h2>{self.label("archive")}</h2><p>{self.label("past")}</p>
        {filters}<div data-items>{"".join(rows)}</div></section>'''
        return t['intro'], launch + self.latest() + past

    def page_rules(self):
        t = self.t
        def section(key, copy):
            return f'<div class="policy-row"><h3>{self.label(key)}</h3><p>{self.label(copy)}</p></div>'
        grades = ''.join(section(key, key + 't') for key in 'abcd')
        rules = f'''<p class="muted">{self.label("policy")}</p>
        <div class="cta-row">{linked("../join/index.html#report", t["report"], "btn primary")}
            {linked(self.root + "rules/index.html", t["guide"], zh=True)}</div>
        <section class="intl-group" id="grade"><h2>{self.label("level")}</h2>{grades}</section>'''
        for key in ('roles', 'co', 'listing', 'fund', 'safety'):
            rules += f'<section class="intl-group"><h2>{self.label(key)}</h2><p>{self.label(key + "Text")}</p></section>'
        return t['policyIntro'], rules

    def page_join(self):
        t = self.t
        nav = ''.join(chrome.link('#' + key, t[key]) for key in FORMS)
        form_list = f'<nav class="toc" aria-label="{self.label("joinTitle")}">{nav}</nav>'
        for key, field in FORMS.items():
            url = self.b.site['forms'].get(field)
            action = linked(url, t['joinShort'], 'btn primary', zh=True) if url else ''
            if key == 'report':
                action += linked('../rules/index.html#grade', t['level'])
            form_list += f'''<section class="intl-group" id="{key}"><h2>{self.label(key)}</h2>
            <p>{self.label(key + "Text")}</p><div class="cta-row">{action}</div></section>'''
        return t['applyText'], form_list

    def page_city(self, c):
        b, t = self.b, self.t
        slug, name = c['slug'], c['name']
        total = b.COUNT.get(name, 0)
        times = self.label('once' if total == 1 else 'timecount', n=total)
        events = c.get('events_url') or b.site['links']['events'] + '/?city=' + quote(c.get('events_city') or name)
        actions = linked(events, t['events'], 'btn primary', zh=True)
        actions += linked('../join/index.html#signup', t['signup'], 'btn ghost')
        actions += linked(self.root + slug + '/index.html', t['full'], zh=True)
        organizers = ''.join(self.person(c, o) for o in b.ordered_orgs(c, with_venues=True))
        orgs = f'<ul class="intl-people">{organizers}</ul>' if organizers else linked('../join/index.html#organizer', t['organizer'])
        next_link = self.next_signup()
        if next_link:
            date = e(b.site['next_edition']['date'])
            next_link = f'''<div class="local-signup" data-through="{date}" hidden>
              <div class="next-actions">{next_link}<b>{date}</b></div><p>{self.label("localNotice")}</p></div>'''
        details = f'''<p class="muted">{times} · {e(self.dated)}</p><div class="cta-row">{actions}</div>{next_link}
        <section class="intl-group"><h2>{self.label("peopleTitle")}</h2>{orgs}</section>'''
        rows = []
        for ed in reversed(b.EDITIONS):
            if name not in ed.get('cities', []):
                continue
            no = str(ed['no'])
            dates = ' · '.join(b.city_date_labels(ed, name))
            photos = recaps.NOTES.get(slug, {}).get(no, {}).get('photos', [])
            copy = self.d['recaps'].get(slug, {}).get(no, {})
            data = [*copy.get('venues', []), *copy.get('moments', [])]
            if not copy.get('moments') and no in self.d['intro']:
                data.append(self.d['intro'][no])
            words = ''.join(f'<p>{e(v)}</p>' for v in data)
            names = [n for v in b.recorded_venues(ed) if v['city'] == name for n in v['organizers']]
            hosts = list(dict.fromkeys(names)) or ed.get('organizers', {}).get(name, [])
            if hosts:
                words += f'<p class="where">{self.label("peopleTitle")} · {e(" · ".join(hosts))}</p>'
            if copy.get('works'):
                items = []
                for work in copy['works']:
                    credits = ' · '.join(e(work[f]) for f in ('author','award') if work.get(f))
                    items.append(f'<li><b>{e(work["title"])}</b><span>{credits}</span><p>{e(work["description"])}</p></li>')
                words += f'<details><summary>{self.label("works")}</summary><ul class="local-works">{"".join(items)}</ul></details>'
            photo = ''
            if photos:
                album = []
                for key in photos:
                    kind = self.d['kinds'][recaps.IMAGES[key]['kind']]
                    img = recaps.image(key, f'{self.names[slug]} · {dates} · {kind}', self.root, card=True)
                    album.append(f'<a href="{self.root}assets/photos/{key}.webp" class="photo">{img}</a>')
                photo = f'<div class="report-gallery">{"".join(album)}</div>'
            grid = ' report-with-photo' if photo else ''
            rows.append(f'''<li id="city-round-{no}" class="report{grid}"><div><span>{e(dates)}</span>
             <h3>{e(self.event_title(ed))}</h3><div class="report-text">{words}</div></div>{photo}</li>''')
        index = city_guide.strip(b.NATIONAL, local=c, event_title=self.event_title, photo_hint=t['hasPhotos'])
        details += f'''<section class="intl-group"><h2>{self.label("show")}</h2>
        <p class="muted">{self.label("dateNote")}</p>
        <div class="local-strip"><p>{self.label("roundLegend")}</p>{index}</div>
        <ol class="timeline">{"".join(rows)}</ol></section>'''
        return t['local'], details


def pages(core):
    result = {}
    for lang in TEXT:
        localized = Localized(core, lang)
        for page in sorted(chrome.TRANSLATED):
            result[f'{lang}/{page}index.html'] = localized.render(page)
    return result
