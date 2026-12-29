"""同城展示顺序与人物链接的回归检查。只使用内存中的测试数据。"""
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


if __name__ == '__main__':
    main()
