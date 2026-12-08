"""Per-institution verification statistics page.

Covers:
  - access follows institution access: admin any institution, a user only
    their own (404 otherwise, also for a user without institutions),
    anonymous redirects to login;
  - names on /institution-stats link to the page only where the viewer may open it;
  - the page queries one institution, renders both modes and the charts;
  - the pure aggregation in verification_stats.build_verification_stats.
"""

import contextlib
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from tests.test_ct_institution_stats_access import InstitutionStatsBase, _generic_session, _login

from app.camera_traps.verification_stats import build_verification_stats, to_local


def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class TestVerificationStatsAccess(InstitutionStatsBase):

    def url(self, inst_id, query=''):
        return f'/uk/camera-traps/institution-stats/{inst_id}{query}'

    def _get_page(self, inst_id, user_id=None, votes=(), series=(), query=''):
        from flask import g
        g.pop('_login_user', None)
        if user_id:
            _login(self.client, user_id)
        fetch_votes = MagicMock(return_value=list(votes))
        fetch_series = MagicMock(return_value=list(series))
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch('app.camera_traps.routes.get_ct_session',
                                      return_value=_generic_session()))
            stack.enter_context(patch('app.camera_traps.routes.close_ct_session'))
            stack.enter_context(patch('app.camera_traps.verification_stats.fetch_votes', fetch_votes))
            stack.enter_context(patch('app.camera_traps.verification_stats.fetch_series', fetch_series))
            resp = self.client.get(self.url(inst_id, query))
        return resp, fetch_votes

    def test_anonymous_redirects(self):
        resp, _ = self._get_page(self.inst_a.id)
        self.assertEqual(resp.status_code, 302)

    def test_own_institution_opens_and_is_scoped_to_it(self):
        resp, fetch = self._get_page(self.inst_a.id, self.verifier.id)
        self.assertEqual(resp.status_code, 200)
        params = fetch.call_args.args[2]
        self.assertEqual(params['selected_inst_id'], [self.inst_a.id])
        self.assertEqual(params['user_inst_ids'], [self.inst_a.id])

    def test_other_institution_is_404(self):
        resp, fetch = self._get_page(self.inst_b.id, self.verifier.id)
        self.assertEqual(resp.status_code, 404)
        fetch.assert_not_called()

    def test_user_without_institutions_is_404(self):
        resp, _ = self._get_page(self.inst_a.id, self.viewer.id)
        self.assertEqual(resp.status_code, 404)

    def test_admin_opens_any_and_unknown_is_404(self):
        resp, _ = self._get_page(self.inst_b.id, self.admin.id)
        self.assertEqual(resp.status_code, 200)
        resp, _ = self._get_page(99999, self.admin.id)
        self.assertEqual(resp.status_code, 404)

    def test_renders_table_and_charts_in_both_modes(self):
        now = datetime.now(timezone.utc)
        votes = [(1, self.verifier.id, 5, now), (2, self.verifier.id, 5, now)]
        series = [(1, now, 'completed'), (2, now, 'pending'), (3, now, 'pending')]
        resp, _ = self._get_page(self.inst_a.id, self.admin.id, votes, series)
        html = resp.get_data(as_text=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('ct_verifier_u', html)
        self.assertIn('id="ch-hour"', html)
        self.assertIn('id="heat"', html)
        with patch('app.camera_traps.routes.Species'):
            resp, _ = self._get_page(self.inst_a.id, self.admin.id, votes, series,
                                     query='?group=species&period=0')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('Верифікаторів', resp.get_data(as_text=True))

    def test_list_links_only_open_institutions(self):
        rows = [
            SimpleNamespace(institution_id=self.inst_a.id, d_today=0, d_week=1,
                            d_month=1, d_year=1, total=1),
            SimpleNamespace(institution_id=self.inst_b.id, d_today=0, d_week=1,
                            d_month=1, d_year=1, total=1),
        ]
        patches = [
            patch('app.camera_traps.routes.query_institution_stats', return_value=rows),
            patch('app.camera_traps.routes.query_verification_forecast', return_value=None),
        ]
        html = self._get(user_id=self.verifier.id, extra_patches=patches).get_data(as_text=True)
        self.assertIn(f'/institution-stats/{self.inst_a.id}"', html)
        self.assertNotIn(f'/institution-stats/{self.inst_b.id}"', html)
        from flask import g
        g.pop('_login_user', None)  # one app context for the whole test
        html = self._get(user_id=self.admin.id, extra_patches=patches).get_data(as_text=True)
        self.assertIn(f'/institution-stats/{self.inst_b.id}"', html)


# ---------------------------------------------------------------------------
# Pure aggregation
# ---------------------------------------------------------------------------

NOW = _utc(2026, 12, 8, 10, 0)


def test_votes_collapse_per_series_and_person():
    # Same person, same series, two species and a later duplicate row -> one vote.
    votes = [
        (1, 7, 10, _utc(2026, 12, 8, 6, 0)),
        (1, 7, 11, _utc(2026, 12, 8, 6, 5)),
        (1, 7, 10, _utc(2026, 12, 8, 9, 0)),
        (2, 8, 10, _utc(2026, 11, 1, 6, 0)),
    ]
    stats = build_verification_stats(votes, [], NOW)
    rows = {r['group_id']: r for r in stats['rows']}
    assert rows[7]['total'] == 1 and rows[7]['d_today'] == 1
    assert rows[8]['total'] == 1 and rows[8]['d_today'] == 0 and rows[8]['d_month'] == 0
    assert rows[8]['d_year'] == 1
    assert stats['summary']['votes'] == 2
    assert stats['summary']['multi_species'] == 1


def test_hours_are_kyiv_time():
    # 06:00 UTC in December = 08:00 in Kyiv (UTC+2); Tuesday.
    stats = build_verification_stats([(1, 7, 10, _utc(2026, 12, 8, 6, 0))], [], NOW)
    assert stats['hour'][8] == 1
    assert stats['weekday'][1] == 1
    assert stats['heat'][1][8] == 1
    assert stats['week'][to_local(_utc(2026, 12, 8, 6)).isocalendar()[1] - 1] == 1


def test_naive_times_are_utc():
    stats = build_verification_stats([(1, 7, 10, datetime(2026, 7, 1, 6, 0))], [], NOW,
                                     period_days=0)
    assert stats['hour'][9] == 1  # summer, UTC+3


def test_species_mode_counts_series_per_species():
    votes = [
        (1, 7, 10, _utc(2026, 12, 1)), (1, 8, 10, _utc(2026, 12, 2)),
        (1, 8, 11, _utc(2026, 12, 2)), (2, 7, 10, _utc(2026, 12, 3)),
    ]
    stats = build_verification_stats(votes, [], NOW, mode='species')
    rows = {r['group_id']: r for r in stats['rows']}
    assert rows[10]['total'] == 2 and rows[10]['verifiers'] == 2
    assert rows[11]['total'] == 1 and rows[11]['verifiers'] == 1
    assert stats['top'][0] == {'group_id': 10, 'count': 2}


def test_period_limits_charts_not_table():
    votes = [(1, 7, 10, _utc(2024, 1, 10)), (2, 7, 10, _utc(2026, 12, 1))]
    stats = build_verification_stats(votes, [], NOW, period_days=90)
    assert stats['rows'][0]['total'] == 2
    assert stats['summary']['votes'] == 1
    assert stats['timeline']['labels'] == ['2026-12']
    all_time = build_verification_stats(votes, [], NOW, period_days=0)
    assert len(all_time['timeline']['labels']) == 36  # 2024-01 .. 2026-12, gap-filled


def test_speed_voters_and_queue():
    votes = [
        (1, 7, 10, _utc(2026, 12, 1, 12)), (1, 8, 10, _utc(2026, 12, 5, 12)),
        (2, 7, 10, _utc(2026, 12, 2, 12)),
    ]
    series = [
        (1, _utc(2026, 11, 30, 12), 'completed'),  # first after 1 day, closed after 5
        (2, _utc(2026, 12, 2, 0), 'pending'),      # first after 0.5 day, 1 voter
        (3, _utc(2026, 12, 3, 0), 'pending'),      # no votes
    ]
    stats = build_verification_stats(votes, series, NOW)
    labels = stats['lag_labels']
    assert stats['first_hist'][labels.index('<1')] == 1
    assert stats['first_hist'][labels.index('1-7')] == 1
    assert stats['close_hist'][labels.index('1-7')] == 1
    assert stats['summary']['median_first_days'] == 0.8
    assert stats['summary']['median_close_days'] == 5.0
    assert stats['verifiers_per_closed'] == [0, 1, 0, 0, 0]
    assert stats['queue'] == [1, 1, 0, 0]
    assert stats['summary']['queue_total'] == 2


def test_timeline_keeps_top_groups_and_other():
    votes = [(i, i, 10, _utc(2026, 12, 1)) for i in range(1, 10)]
    stats = build_verification_stats(votes, [], NOW)
    assert len(stats['timeline']['series']) == 6
    assert stats['timeline']['other'] == [3]


def test_empty_input():
    stats = build_verification_stats([], [], NOW)
    assert stats['rows'] == [] and stats['timeline']['labels'] == []
    assert stats['summary']['median_first_days'] is None
