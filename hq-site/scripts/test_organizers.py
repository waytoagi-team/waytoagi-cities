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

    def test_new_host_moves_first_and_old_links_stay_stable(self):
        self.assertEqual(self.names(), ['甲', '乙', '甲乙'])
        self.activity('乙')
        self.assertEqual(self.names(), ['乙', '甲', '甲乙'])
        self.activity('甲乙', '2026-12-29')
        self.assertEqual(self.names(), ['甲乙', '乙', '甲'])
        self.activity('甲', '2026-12-30')
        self.assertEqual(self.names(), ['甲', '甲乙', '乙'])
        self.assertEqual(build.person_id(self.city, self.second), 'p-fixture-2')
        self.assertEqual(self.city['organizers'], [self.first, self.second, self.third])

    def test_same_venue_uses_public_order(self):
        self.current['venues'][0]['organizers'] = ['乙', '甲']
        self.assertEqual(self.names(), ['乙', '甲', '甲乙'])
        self.activity('团队', organizers=['甲乙', '甲'])
        self.assertEqual(self.names(), ['甲乙', '甲', '乙'])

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

    def test_no_activity_preserves_input_order(self):
        self.archive.clear()
        self.current['venues'].clear()
        self.first['since'] = '2026-12'
        self.second['since'] = '2026-01'
        self.assertEqual(self.names(), ['甲', '乙', '甲乙'])

    def national(self, other):
        with patch.object(build, 'CITIES', [other, self.city]):
            return [o['name'] for c, o in build.all_people(today=date(2026, 12, 31))]

    def test_recent_organizers_precede_other_cities(self):
        other = {'name': '另一城', 'slug': 'abc', 'organizers': [{'name': '丙'}, {'name': '丁'}]}
        self.current['venues'][1].update(organizers=['丁'], date='2026-12-25')
        self.assertEqual(self.national(other), ['甲', '乙', '丁', '甲乙', '丙'])
        self.activity('丙', city='另一城')
        self.assertEqual(self.national(other), ['丙', '甲', '乙', '丁', '甲乙'])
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
        self.assertEqual([o['name'] for o in both], ['访客', '乙', '甲', '甲乙'])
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
        self.assertEqual([o['name'] for o in rows], ['乙', '访客', '甲', '甲乙'])


if __name__ == '__main__':
    main()
