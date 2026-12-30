"""城市站共用导航。主站栏目和页脚取自官网公布的 shell，站内常用操作放在独立一行。"""
import json
from html import escape as e
from pathlib import Path

SEED = json.loads((Path(__file__).resolve().parents[1] / 'data/official_links.json').read_text('utf-8'))
LANGS = SEED['locales']
MAIN = 'https://www.waytoagi.com/'
TRANSLATED = {'', 'all/', 'organizers/', 'rules/', 'join/', 'hongkong/', 'macau/', 'tokyo/', 'singapore/', 'chiangmai/'}


def page_url(root, lang, path):
    return root + ('' if lang == 'zh' else lang + '/') + path + 'index.html'


def link(href, label, attrs=''):
    ext = ' target="_blank" rel="noopener"' if href.startswith('https://') else ''
    return f'<a href="{e(href)}"{ext}{attrs}>{e(label)}</a>'


def menu_links(root, lang, page):
    # 暂无译文的城市详情回到该语言的城市总览。
    result = ''
    for key, words in LANGS.items():
        target = page if key == 'zh' or page in TRANSLATED else 'all/'
        extra = ' aria-current="true"' if key == lang else ''
        result += link(page_url(root, key, target), words['name'], f' hreflang="{key}" lang="{key}"{extra}')
    return result


def header(root, lang, page):
    locale = LANGS[lang]
    copy = locale['copy']
    items = []
    for nav in locale['nav']:
        if nav['key'] == 'ct':
            items.append(link(page_url(root, lang, ''), nav['label'], ' aria-current="location"'))
        else:
            items.append(link(nav['href'], nav['label']))
    choice = (f'<details class="language"><summary aria-label="{e(copy["language"])} · {e(locale["name"])}">'
              f'{e(locale["short"])}</summary><div>{menu_links(root, lang, page)}</div></details>')
    login = link(MAIN + 'login', copy['login'], ' class="official-login"')
    return ''.join(items), choice, login


def footer(root, lang, page, logo):
    locale = LANGS[lang]
    t = locale['copy']
    def entry(v):
        href = v['href']
        if href.rstrip('/') == 'https://cities.waytoagi.com':
            href = page_url(root, lang, '')
        suffix = {'zh': ' · 中文', 'en': ' · EN'}.get(v.get('lang'), '')
        return link(href, v['label'] + suffix)
    cols = ''.join(f'<div><h2>{e(col["title"])}</h2>{"".join(entry(v) for v in col["links"])}</div>'
                   for col in locale['footer'])
    cols += f'<div><h2>{e(t["language"])}</h2>{menu_links(root, lang, page)}</div>'
    notices = link(locale['terms'], t['terms']) + link(locale['privacy'], t['privacy'])
    legal = SEED['compliance']
    notices += link(legal['icpUrl'], legal['icp']) + link(legal['policeUrl'], legal['police'])
    if lang == 'zh':
        notices += link('https://cities.waytoagi.com/privacy/', '城市站隐私政策')
    index = {q['key']: q for q in locale['nav']}
    names = {
        'zh': ['查阅教程与学习路线', '参加线下活动', '看大家做了什么', '找到适合的工具', '认识 WaytoAGI'],
        'en': ['Browse learning guides', 'Find an event', 'Explore projects', 'Find tools', 'Meet WaytoAGI'],
        'ja': ['学習ガイドを読む', 'イベントを探す', '作品を見る', 'ツールを探す', 'WaytoAGI を知る'],
        'ko': ['학습 가이드 보기', '행사 찾기', '작품 둘러보기', '도구 찾기', 'WaytoAGI 소개'],
    }[lang]
    doors = ''
    for i, (key, color) in enumerate([('kb', 5), ('ev', 4), ('sp', 2), ('tl', 1), ('ab', 0)]):
        if lang != 'zh' and color in (5, 1):
            color = 6 - color
        nav = index[key]
        badge = ' · 中文' if nav.get('lang') == 'zh' else ''
        doors += (f'<a href="{e(nav["href"])}" target="_blank" rel="noopener" style="--stripe:var(--c{color})">'
                  f'<b>{e(nav["label"])}</b><span>{names[i]}{badge}</span><i aria-hidden="true">↗</i></a>')
    return f'''<nav class="next-places" aria-label="WaytoAGI">{doors}</nav>
<footer class="foot">
  <div class="foot-in">{logo}
    <div class="fcols">{cols}</div>
    <div class="footnote"><span>© WaytoAGI</span>{notices}</div>
  </div>
</footer>'''


def breadcrumb(root, lang, label, is_city=False):
    first, all_cities = {
        'zh': ('首页', '全部城市'), 'en': ('Home', 'All cities'),
        'ja': ('ホーム', '都市一覧'), 'ko': ('홈', '전체 도시')
    }[lang]
    links = link(page_url(root, lang, ''), first)
    if is_city:
        links += link(page_url(root, lang, 'all/'), all_cities)
    return f'<div class="bread">{links}<span aria-current="page">{e(label)}</span></div>'



def navigation(root, lang, page, logo, local, search_target, labels, nav, shortcuts):
    network, language, login = header(root, lang, page)
    home = LANGS[lang]['home']
    search_mode = ' aria-haspopup="dialog"' if page and lang == 'zh' else ''
    return f'''<header class="nav">
  <div class="mast">
    <div class="brand">{logo}{local}</div>
    <nav class="network" aria-label="{e(LANGS[lang]["copy"]["main"])}">{network}</nav>
    <a href="{e(search_target)}" class="find" data-search-open{search_mode} aria-label="{e(labels["search"])}">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><circle cx="10" cy="10" r="7"></circle><path d="m15 15 6 6" stroke-linecap="round"></path></svg>
      <span>{e(labels["search"])}</span></a>
    {language}
    <button type="button" class="sky" aria-label="{e(LANGS[lang]["copy"]["toNight"])}" data-sky-toggle hidden>
      <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1 Q13.7 10.3 23 12 Q13.7 13.7 12 23 Q10.3 13.7 1 12 Q10.3 10.3 12 1Z" fill="currentColor"/></svg>
    </button>
    {login}
    <button type="button" class="menu" aria-label="{e(labels["more"])}" aria-controls="more-panel" aria-expanded="false" hidden>{e(labels["more"])}</button>
  </div>
  <div class="city-nav">
    <nav aria-label="{e(labels["nav"])}" id="top-links">{nav}</nav>
    <div id="more-panel">
      <nav aria-label="{e(labels["more"])}" id="quick-nav">{shortcuts}</nav>
      <nav aria-label="WaytoAGI · {e(labels["more"])}" class="more-network">{network}{login}</nav>
    </div>
    <a class="main-exit" href="{home}" target="_blank" rel="noopener">{e(labels["return"])} <span aria-hidden="true">↗</span></a>
  </div>
</header>'''
