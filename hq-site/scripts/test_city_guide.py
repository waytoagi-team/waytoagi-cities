"""城市回顾、地图与场次跳转必须来自同一组已收录的活动。"""
from html import escape
import re
from unittest import TestCase, main

import build
import city_guide as guide
import recaps


class GuideTest(TestCase):
    def setUp(self):
        self.rounds = build.NATIONAL
        self.latest = build.CUR['no'] if build.CUR else None

    def test_city_list_uses_national_rounds_in_chronological_order(self):
        order = [str(ed['no']) for ed in self.rounds]
        self.assertEqual(re.findall('data-trip="([^"]+)"', guide.strip(self.rounds)), order)
        self.assertEqual(list(guide.trip_data(self.rounds, build.BY_NAME)), order)

    def test_all_map_destinations_exist(self):
        data = guide.trip_data(self.rounds, build.BY_NAME)
        pages = {c['slug']: build.page_city(c) for c in build.CITIES}
        for ed in self.rounds:
            key = str(ed['no'])
            target = guide.round_id(ed['no'], self.latest)
            slugs = data[key]['cities']
            self.assertEqual(slugs, [build.BY_NAME[name]['slug'] for name in ed['cities']])
            self.assertEqual(len(set(slugs)), len(slugs))
            for slug in slugs:
                self.assertEqual(pages[slug].count(f'id="{target}"'), 1, (key, slug))

    def test_round_26_keeps_postponed_venues_out_of_attendance(self):
        # 补办材料到位时，同步修订名单、实际日期和本项预期。
        data = guide.trip_data(self.rounds, build.BY_NAME)
        held = {'chengdu', 'haikou', 'qingdao', 'ningbo'}
        self.assertTrue(held.isdisjoint(data['26']['cities']))
        for slug in held:
            city = next(c for c in build.CITIES if c['slug'] == slug)
            self.assertNotIn('id="city-round-26"', build.page_city(city))

    def test_september_extra_has_both_documented_cities(self):
        data = guide.trip_data(self.rounds, build.BY_NAME)
        self.assertTrue({'shenyang', 'xinyang'}.issubset(data['番外']['cities']))

    def test_photo_strip_does_not_mix_rounds(self):
        for key, row in guide.trip_data(self.rounds, build.BY_NAME).items():
            self.assertLessEqual(len(row['photos']), 6)
            images = set()
            for slug, picture in row['photos']:
                self.assertIn(slug, row['cities'])
                self.assertIn(picture, recaps.NOTES[slug][key]['photos'])
                self.assertNotIn(picture, images)
                images.add(picture)

    def test_local_strip_matches_only_covered_rounds(self):
        for city in build.CITIES:
            name, slug = city['name'], city['slug']
            strip = guide.strip(self.rounds, local=city, latest=self.latest)
            for ed in self.rounds:
                anchor = guide.round_id(ed['no'], self.latest)
                ref = f'href="#{anchor}"'
                self.assertEqual(ref in strip, name in ed['cities'], (name, anchor))
                row = recaps.NOTES.get(slug, {}).get(str(ed['no']), {})
                self.assertEqual(ref + ' class="has-scene"' in strip, bool(row.get('photos')))
            self.assertEqual(strip.count('<a '), build.COUNT.get(name, 0))

    def test_cover_and_caption_belong_to_same_city_and_round(self):
        for city in build.CITIES:
            name, slug = city['name'], city['slug']
            own = build.editions_of(name)
            figure = guide.hero(city, own, self.latest, build.city_date_labels)
            if not figure:
                continue
            ed, key = guide.picture(slug, own, earlier=True)
            self.assertIn(key, recaps.NOTES[slug][str(ed['no'])]['photos'])
            self.assertIn(f'/photos/{key}s.webp', figure)
            self.assertIn(f'/photos/{key}.webp', figure)
            self.assertIn('#' + guide.round_id(ed['no'], self.latest), figure)
            for date in build.city_date_labels(ed, name):
                self.assertIn(date.replace('-', '.'), figure)

    def test_work_title_credit_and_jump_are_preserved(self):
        for city in build.CITIES:
            name, slug = city['name'], city['slug']
            rounds = [ed for ed in build.EDITIONS if name in ed.get('cities', [])]
            works = guide.selected_works(city, rounds, self.latest)
            n = 0
            for key, entry in recaps.NOTES.get(slug, {}).items():
                if not entry.get('works'):
                    continue
                self.assertEqual(works.count(f'id="work-{key}"'), 1)
                for work in entry['works']:
                    n += 1
                    for field in ('title', 'author', 'award', 'description'):
                        if work.get(field):
                            self.assertIn(escape(work[field]), works)
            self.assertEqual(works.count('<li'), n, name)

    def test_neighbours_are_distinct_and_have_real_city_pages(self):
        known = {c['slug'] for c in build.CITIES}
        for city in build.CITIES:
            links = guide.nearby(city, build.CITIES, build.COUNT, lambda name: '', lambda c: '')
            slugs = re.findall(r'<li><a href="\.\./([^/]+)/index.html"', links)
            self.assertNotIn(city['slug'], slugs)
            self.assertTrue(set(slugs) <= known)
            self.assertEqual(len(set(slugs)), len(slugs))
            self.assertLessEqual(len(slugs), 4)

    def test_local_legend_and_titles_escape_input(self):
        item = dict(no=100, theme='主题 "B" <A>', date='2030-04', cities=['测试'])
        strip = guide.strip([item], local={'name': '测试', 'slug': 'demo'})
        self.assertNotIn('<A>', strip)
        self.assertIn('&quot;B&quot;', strip)
        translated = guide.strip([item], local={'name': '测试', 'slug': 'demo'},
                                 event_title=lambda ed: 'Round 100')
        self.assertIn('aria-label="Round 100"', translated)
        self.assertNotIn('主题', translated)


if __name__ == '__main__':
    main()
