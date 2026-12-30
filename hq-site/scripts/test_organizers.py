"""全国与同城展示顺序、人物链接的回归检查。只使用内存中的测试数据。"""
from datetime import date
from unittest import TestCase, main
from unittest.mock import patch

import build


class CityOrderTest(TestCase):
    def setUp(self):
        self.city = {
            'name': '测试城', 'slug': 'fixture',
            'organizers': [{'name': '甲'}, {'name': '乙', 'aliases': ['Beta']}, {'name': '甲乙'}]
        }
        self.first, self.second, self.third = self.city['organizers']
        self.archive = {
            1: {'date': '2026-11-29', 'venues': [
                {'city': '测试城', 'organizers': ['乙', '甲乙', '甲']}]}
        }
        self.events = []
        self.current = {'date': '2026-12-27', 'venues': [
            {'city': '测试城', 'organizers': ['甲', '乙']},
            {'city': '另一城', 'organizers': ['甲乙']}]}
        sources = patch.multiple(build, EVENTS=self.events, CUR=self.current, ARCHIVES=self.archive)
        sources.start()
        self.addCleanup(sources.stop)

    def names(self):
        return [o['name'] for o in build.ordered_orgs(self.city, today=date(2026, 12, 31))]

    def activity(self, host, day='2026-12-28', **changes):
        self.events.append({'city': '测试城', 'date': day, 'kind': '组织者', 'host': host, **changes})

    def test_archive_order(self):
        self.current['venues'].clear()
        self.assertEqual(self.names(), ['乙', '甲乙', '甲'])

    def test_counts_before_recency_and_links_stay_stable(self):
        self.assertEqual(self.names(), ['甲', '乙', '甲乙'])
        self.activity('乙')
        self.assertEqual(self.names(), ['乙', '甲', '甲乙'])
        self.activity('甲乙', '2026-12-29')
        self.assertEqual(self.names(), ['乙', '甲乙', '甲'])
        self.activity('甲', '2026-12-30')
        self.assertEqual(self.names(), ['甲', '乙', '甲乙'])
        self.assertEqual(build.person_id(self.city, self.second), 'p-fixture-2')
        self.assertEqual(self.city['organizers'], [self.first, self.second, self.third])

    def test_same_venue_uses_public_order(self):
        self.current['venues'][0]['organizers'] = ['乙', '甲']
        self.assertEqual(self.names(), ['乙', '甲', '甲乙'])
        self.activity('团队', organizers=['甲乙', '甲'])
        self.assertEqual(self.names(), ['甲', '甲乙', '乙'])

    def test_future_partner_and_other_city_do_not_change_order(self):
        self.activity('乙', '2027-01-02')
        self.activity('乙', kind='合作社区')
        self.activity('甲乙', city='另一城')
        self.activity('乙方')
        self.assertEqual(self.names(), ['甲', '乙', '甲乙'])
        self.assertFalse(build.in_current(self.city, self.third))

    def test_exact_alias_only(self):
        self.activity('beta')
        self.assertEqual(self.names(), ['乙', '甲', '甲乙'])
        self.current['venues'][0]['organizers'] = ['甲乙']
        self.assertFalse(build.in_current(self.city, self.first))

    def test_archived_cross_city_credit_is_explicit_and_uses_actual_city(self):
        away = {'city': '另一城', 'organizers': ['乙', '甲']}
        self.archive[1].update(no=1, theme='测试', venues=[away])
        self.current['venues'].clear()
        self.assertEqual(self.stats(self.first)[0], 0)
        away['also_credit'] = [{'city': '测试城', 'name': '甲'}]
        self.assertEqual(self.stats(self.first), (1, 20261129, 1))
        self.assertEqual(self.stats(self.second)[0], 0)
        self.assertIn('测试 · 另一城', build.activity_links(self.city, self.first))
        self.assertFalse(build.in_current(self.city, self.first))
        self.archive[1]['venues'].append({'city': '测试城', 'organizers': ['甲']})
        self.assertEqual(self.stats(self.first)[0], 2)

    def test_current_cross_city_credit_does_not_create_a_duplicate_or_promote_a_namesake(self):
        away = {'city': '另一城', 'organizers': ['甲', '来客'],
                'also_credit': [{'city': '测试城', 'name': '甲'}]}
        other = {'name': '另一城', 'organizers': []}
        self.current['venues'] = [away]
        self.archive.clear()
        self.assertFalse(build.in_current(self.city, self.first, today=date(2026, 12, 26)))
        self.assertTrue(build.in_current(self.city, self.first, today=date(2026, 12, 31)))
        self.assertFalse(build.in_current(other, self.first, today=date(2026, 12, 31)))
        self.assertEqual(self.stats(self.first)[0], 1)
        self.assertEqual([p['name'] for p in build.display_roster(other, today=date(2026, 12, 31))], ['来客'])
        with patch.object(build, 'BY_NAME', {'测试城': self.city}):
            build.validate_credits(away)
            for ref in ({'city': '测试城', 'name': '乙'}, {'city': '不存在', 'name': '甲'},
                        {'city': '测试城', 'name': '来客'}):
                with self.assertRaises(SystemExit):
                    build.validate_credits({**away, 'also_credit': [ref]})

    def test_postponed_venue_date_is_consistent_before_and_after_archiving(self):
        ed = {'date': '2026-12', 'day': 27, 'no': 30, 'theme': '测试', 'cities': ['测试城', '另一城']}
        self.current.update(no=30, theme='测试', gallery='https://example.org/gallery')
        venue = self.current['venues'][0]
        venue.update(date='2027-01-01', venue='', url='https://example.org/test')
        self.archive.clear()
        self.assertEqual(self.stats(self.first)[0], 0)
        self.assertEqual(self.stats(self.first, date(2027, 1, 1)), (1, 20270101, 0))
        local = build.city_current(self.city)
        self.assertIn('2027 年 1 月 1 日', local)
        self.assertNotIn('12 月 27 日', local)
        self.assertIn('2027.01.01', build.timeline(ed, '测试城'))
        self.assertIn('2026.12.27', build.timeline(ed, '另一城'))
        self.assertEqual(build.round_dates(ed), ['2026-12-27', '2027-01-01'])
        with patch.object(build, 'local_today', return_value=date(2027, 1, 1)):
            self.assertIn('datetime="2027-01-01"', build.activity_links(self.city, self.first))
        self.archive[30] = self.current
        with patch.object(build, 'CUR', None):
            self.assertEqual(build.city_dates(ed, '测试城'), ['2027-01-01'])
            self.assertIn('2027.01.01', build.timeline(ed, '测试城'))

    def test_historical_city_dates_in_search_timeline_and_credits(self):
        self.current['venues'].clear()
        self.archive.clear()
        ed = {'no': 16, 'date': '2025-08', 'day': 31, 'theme': '测试',
              'cities': ['测试城', '另一城'], 'city_dates': {'测试城': ['2025-09-07']},
              'organizers': {'测试城': ['甲']}}
        build.validate_city_dates(ed)
        self.assertEqual(build.round_dates(ed), ['2025-08-31', '2025-09-07'])
        self.assertEqual(build.city_dates(ed, '另一城'), ['2025-08-31'])
        self.assertIn('2025.09.07', build.timeline(ed, '测试城'))
        with patch.object(build, 'EDITIONS', [ed]):
            self.assertEqual(self.stats(self.first, date(2025, 9, 6))[0], 0)
            self.assertEqual(self.stats(self.first, date(2025, 9, 7)), (1, 20250907, 0))

    def test_known_personal_history_uses_host_city_date_without_creating_credits(self):
        self.current['venues'].clear()
        self.archive.clear()
        ed = {'no': 24, 'date': '2026-05', 'day': 31, 'cities': ['另一城'],
              'city_dates': {'另一城': ['2026-05-30']}, 'theme': '测试'}
        history = {'editions': ['第24期'], 'venue_cities': {'24': '另一城'}}
        self.first['history'] = history
        with patch.object(build, 'EDITIONS', [ed]):
            self.assertEqual(self.stats(self.first), (1, 20260530, 0))
            self.assertIn('另一城场', build.activity_log(self.city, self.first)[0][2])
            history['editions'].clear()
            with self.assertRaises(SystemExit):
                self.stats(self.first)

    def test_city_date_must_be_in_edition_with_no_other_date_source(self):
        ed = {'no': 24, 'date': '2026-05', 'day': 31, 'cities': ['测试城']}
        for dates in ({'别处': ['2026-05-30']}, {'测试城': ['2026-02-31']},
                      {'测试城': ['20260530']}, ['2026-05-30'], {'测试城': []},
                      {'测试城': ['2026-05-30', '2026-05-30']}):
            with self.assertRaises(SystemExit):
                build.validate_city_dates({**ed, 'city_dates': dates})
        ed['city_dates'] = {'测试城': ['2026-05-30']}
        self.assertEqual(build.round_dates(ed), ['2026-05-30', '2026-05-31'])
        for conflict in ({'archive': '2026-05'}, {'coverage': 'recorded'}):
            with self.assertRaises(SystemExit):
                build.validate_city_dates({**ed, **conflict})

    def test_shorter_local_dates_during_multi_day_edition(self):
        ed = {'no': 18, 'date': '2025-10', 'day': 25, 'end_day': 26, 'cities': ['甲城', '乙城', '丙城'],
              'default_dates': ['2025-10-26'], 'city_dates': {'乙城': ['2025-10-25'],
                                                           '丙城': ['2025-10-25', '2025-10-26']}}
        build.validate_city_dates(ed)
        self.assertEqual(build.city_dates(ed, '甲城'), ['2025-10-26'])
        self.assertEqual(build.city_dates(ed, '乙城'), ['2025-10-25'])
        self.assertEqual(build.city_dates(ed, '丙城'), build.round_dates(ed))
        self.assertEqual(build.city_date_labels(ed, '丙城'), ['2025-10-25–26'])
        self.assertEqual(build.city_date_labels(ed, '甲城'), ['2025-10-26'])
        with self.assertRaises(SystemExit):
            build.validate_city_dates({**ed, 'default_dates': ['2025-10-27']})

    def test_search_dates_include_each_day_and_exclude_unconfirmed_venues(self):
        self.current.update(no=30, additional=[{'date': '2027-01-01'}])
        ed = {'date': '2026-12', 'day': 27, 'no': 30, 'end_day': 29}
        self.assertEqual(build.round_dates(ed), ['2026-12-27', '2026-12-28', '2026-12-29'])
        self.assertEqual(build.round_dates({'date': '2024-09', 'no': 6}), ['2024-09'])

    def test_multi_day_city_displays_both_dates_in_a_single_round(self):
        ed = {'date': '2026-12', 'day': 27, 'no': 30, 'theme': '测试', 'cities': ['测试城']}
        self.current.update(no=30, theme='测试', gallery='https://example.org/gallery')
        a, b = self.current['venues']
        a.update(venue='东', url='https://example.org/east')
        b.update(venue='西', city='测试城', date='2026-12-28', url='https://example.org/west')
        local = build.city_current(self.city)
        self.assertIn('东 · 12 月 27 日', local)
        self.assertIn('西 · 12 月 28 日', local)
        line = build.timeline(ed, '测试城')
        self.assertEqual(line.count('round-30'), 1)
        self.assertIn('2026.12.27<br>2026.12.28', line)
        b['date'] = '2026-12-27'
        self.assertEqual(build.city_dates(ed, '测试城'), ['2026-12-27'])

    def test_no_activity_preserves_input_order(self):
        self.archive.clear()
        self.current['venues'].clear()
        self.first['since'] = '2026-12'
        self.second['since'] = '2026-01'
        self.assertEqual(self.names(), ['甲', '乙', '甲乙'])

    def national(self, other):
        with patch.object(build, 'CITIES', [other, self.city]):
            return [o['name'] for c, o in build.all_people(today=date(2026, 12, 31))]

    def test_national_counts_then_recency_across_cities(self):
        other = {'name': '另一城', 'slug': 'abc', 'organizers': [{'name': '丙'}, {'name': '丁'}]}
        self.current['venues'][1].update(organizers=['丁'], date='2026-12-25')
        self.assertEqual(self.national(other), ['甲', '乙', '丁', '甲乙', '丙'])
        self.activity('丙', city='另一城')
        self.assertEqual(self.national(other), ['甲', '乙', '丙', '丁', '甲乙'])
        self.assertEqual(self.names(), ['甲', '乙', '甲乙'])

    def test_national_order_preserves_venue_credits_and_aliases(self):
        other = {'name': '另一城', 'slug': 'zzz', 'organizers': [{'name': '丙'}]}
        self.current['venues'][0]['organizers'] = ['Beta', '甲']
        self.current['venues'][1]['organizers'] = ['丙']
        self.assertEqual(self.national(other), ['乙', '甲', '丙', '甲乙'])
        self.assertEqual(self.names(), ['乙', '甲', '甲乙'])

    def test_older_personal_editions_only(self):
        self.current['venues'].clear()
        self.archive.clear()
        self.third['history'] = {'editions':['第26期']}
        self.first['history'] = {'editions':['第25期']}
        self.second['history'] = {'editions':['特别场']}
        self.second['record'] = {'event':'1024 超能 Coding 周末'}
        editions = [{'no':25,'date':'2026-06'}, {'no':26,'date':'2026-07'},
                    {'no':'1024','theme':'超能 Coding 周末','date':'2026-10'}]
        with patch.object(build, 'EDITIONS', editions):
            self.assertEqual(self.names(), ['乙', '甲乙', '甲'])
            self.activity('甲乙', '2026-10-09')
            self.assertEqual(self.names(), ['甲乙', '乙', '甲'])
            self.second['record'].clear()
            self.assertEqual(self.names(), ['甲乙', '甲', '乙'])

    def test_guest_and_regular_organizers_are_shown_once(self):
        self.current['venues'][0]['organizers'] = ['访客', 'Beta', '甲']
        self.current['venues'].append({'city':'测试城', 'organizers':['访客', '乙']})
        both = build.ordered_orgs(self.city, with_venues=True, today=date(2026, 12, 31))
        self.assertEqual([o['name'] for o in both], ['乙', '甲', '访客', '甲乙'])
        self.assertEqual([o['name'] for o in both if o.get('venue_only')], ['访客'])
        self.assertEqual(len(self.city['organizers']), 3)
        self.assertFalse(any(o.get('venue_only') for o in build.ordered_orgs(self.city)))

    def test_guest_credits_expire_with_edition_and_ignore_future(self):
        self.current['venues'][0]['organizers'] = ['访客']
        before = build.display_roster(self.city, today=date(2026, 12, 26))
        self.assertEqual(before, self.city['organizers'])
        self.assertEqual(len(build.display_roster(self.city, today=date(2026, 12, 27))), 4)
        with patch.object(build, 'CUR', None):
            self.assertEqual(build.display_roster(self.city), self.city['organizers'])

    def test_later_local_activity_precedes_current_edition(self):
        self.current['venues'][0]['organizers'] = ['访客', '甲']
        self.activity('乙', day='2026-12-28')
        rows = build.ordered_orgs(self.city, with_venues=True, today=date(2026, 12, 31))
        self.assertEqual([o['name'] for o in rows], ['乙', '甲', '访客', '甲乙'])


    def stats(self, person, day=date(2026, 12, 31)):
        return build.activity_stats(self.city, person, today=day)

    def test_current_scope_keeps_recency_and_public_order(self):
        self.activity('乙', '2026-08-01')
        self.assertEqual(self.names(), ['乙', '甲', '甲乙'])
        with patch.object(build, 'CITIES', [self.city]):
            pairs = build.all_people(today=date(2026, 12, 31), current=True)
            actual = [o['name'] for c, o in pairs if build.in_current(c, o)]
        self.assertEqual(actual, ['甲', '乙'])

    def test_two_venues_in_one_edition_are_two_events_not_three(self):
        self.current['no'] = 30
        self.current['venues'][0].update(venue='南场', url='https://example.org/south')
        self.current['venues'].append({'city': '测试城', 'venue': '北场', 'organizers': ['Beta'],
                                       'url': 'https://example.org/north'})
        self.second['history'] = {'editions': ['第30期', '第30期']}
        self.archive.clear()
        self.assertEqual(self.stats(self.second), (2, 20261227, 0))
        self.assertEqual(self.stats(self.first)[0], 1)

    def test_local_copy_and_alias_of_one_venue_only_count_once(self):
        self.archive.clear()
        self.current['venues'][0]['url'] = 'https://example.org/events/one'
        self.activity('Beta', day='2026-12-27', url='https://example.org/events/one/?from=local')
        self.assertEqual(self.stats(self.second)[0], 1)
        self.activity('乙', day='2026-12-27', url='https://example.org/events/two')
        self.assertEqual(self.stats(self.second)[0], 2)

    def test_old_record_is_neither_a_city_total_nor_an_extra_credit(self):
        self.current['venues'].clear()
        self.archive.clear()
        self.first['history'] = {'count': 888, 'editions': ['第17期', '第17期']}
        self.second['history'] = {'count': 999}
        editions = [{'no': 17, 'date': '2025-09', 'day': 27, 'cities': ['测试城'],
                     'organizers': {'测试城': ['甲', 'beta'], '另一城': ['甲乙']}},
                    {'no': 18, 'date': '2025-10', 'cities': ['测试城']}]
        with patch.object(build, 'EDITIONS', editions):
            self.assertEqual(self.stats(self.first), (1, 20250927, 0))
            self.assertEqual(self.stats(self.second)[0], 1)
            self.assertEqual(self.stats(self.third)[0], 0)
            self.assertEqual(self.stats(self.first, date(2025, 9, 26))[0], 0)

    def test_legacy_special_and_numbered_edition_are_one_event(self):
        self.archive.clear()
        self.current['venues'].clear()
        self.second['record'] = {'event': '1024 超能 Coding 周末'}
        self.second['history'] = {'editions': ['第28期', '特别场']}
        editions = [{'no': 28, 'date': '2026-10', 'day': 24, 'end_day': 25,
                     'theme': '1024 超能 Coding 周末', 'organizers': {'测试城': ['乙']}}]
        with patch.object(build, 'EDITIONS', editions):
            self.assertEqual(self.stats(self.second), (1, 20261024, 0))
            self.assertIn('round-28', build.activity_links(self.city, self.second))
            self.assertEqual(build.stamp(editions[0], full=True), '2026.10.24–25')

    def test_public_record_does_not_promote_past_guests(self):
        editions = [{'no': 17, 'date': '2025-09', 'day': 27, 'organizers': {'测试城': ['前嘉宾']}}]
        with patch.object(build, 'EDITIONS', editions):
            self.assertEqual(build.display_roster(self.city), self.city['organizers'])
            self.assertNotIn('前嘉宾', self.names())



if __name__ == '__main__':
    main()
