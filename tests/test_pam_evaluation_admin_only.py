"""BirdNET evaluation controls are admin only and live on /pam/admin (2026-12-14).

Managers used to see a control panel on /pam/evaluation/results and could run
the metric recalculation and the global "delete completed files" cleanup. Both
act on every institution's data. The panel moved to the admin hub and both
endpoints now need the admin role.
"""
from unittest.mock import MagicMock, patch

import pytest

from flask import g


def _mock_conn():
    conn = MagicMock()
    result = MagicMock()
    result.fetchall.return_value = []
    result.fetchone.return_value = None
    result.scalar.return_value = 0
    result.__iter__ = lambda self: iter([])
    conn.execute.return_value = result
    return conn


def _get(client, url):
    g.pop('_login_user', None)
    conn = _mock_conn()
    with patch('app.pam.utils.get_pam_db_connection', return_value=conn), \
         patch('app.pam.routes.get_pam_db_connection', return_value=conn, create=True), \
         patch('app.pam.pam_evaluation_utils.get_evaluation_summary',
               return_value={'summary': {}, 'logistic_summary': {}}), \
         patch('app.pam.pam_evaluation_utils.get_species_for_dropdown',
               return_value=[{'species_id': 7, 'scientific_name': 'Strix aluco',
                              'common_name_uk': 'Сова сіра', 'common_name_en': 'Tawny Owl',
                              'verified_segments': 9, 'total_verifications': 12}]):
        return client.get(url)


@pytest.mark.parametrize('role,manages', [('manager', True), ('analyst', False),
                                          ('admin', False)])
def test_results_page_has_no_control_panel(auth_client, role, manages):
    """The control block moved to /pam/admin: no one sees it on the results page."""
    resp = _get(auth_client(role=role, manages=manages), '/uk/pam/evaluation/results')
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'admin-panel' not in body
    assert '/admin/evaluation/recalculate' not in body
    assert '/admin/verification/cleanup' not in body


def test_results_page_links_admin_to_hub(auth_client):
    body = _get(auth_client(role='admin'), '/uk/pam/evaluation/results').get_data(as_text=True)
    assert '/uk/pam/admin' in body


def test_admin_hub_has_moved_controls(auth_client):
    resp = _get(auth_client(role='admin'), '/uk/pam/admin')
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    for url in ('/admin/evaluation/recalculate', '/admin/verification/cleanup',
                '/admin/evaluation/build-spectrograms', '/admin/evaluation/convert-to-flac'):
        assert url in body
    assert 'Strix aluco' in body


@pytest.mark.parametrize('role,manages', [('manager', True), ('analyst', False)])
def test_admin_hub_refuses_non_admin(auth_client, role, manages):
    resp = _get(auth_client(role=role, manages=manages), '/uk/pam/admin')
    assert resp.status_code in (302, 403)


@pytest.mark.parametrize('url,target', [
    ('/uk/admin/evaluation/recalculate',
     'app.pam.pam_evaluation_utils.recalculate_all_metrics'),
    ('/uk/admin/verification/cleanup',
     'app.pam.pam_evaluation_utils.cleanup_completed_verifications'),
])
def test_endpoints_refuse_manager(app, auth_client, url, target):
    app.config['WTF_CSRF_ENABLED'] = False
    client = auth_client(role='manager', manages=True)
    g.pop('_login_user', None)
    with patch(target) as fn:
        resp = client.post(url, data={'min_verifications': '1',
                                      'species_choice': 'all'})
    assert resp.status_code in (302, 403)
    fn.assert_not_called()


def test_recalculate_runs_for_admin(app, auth_client):
    app.config['WTF_CSRF_ENABLED'] = False
    client = auth_client(role='admin')
    g.pop('_login_user', None)
    with patch('app.pam.pam_evaluation_utils.recalculate_all_metrics',
               return_value={'success': True, 'calculated': 0,
                             'failed': 0, 'message': 'ok'}) as fn:
        resp = client.post('/uk/admin/evaluation/recalculate',
                           data={'min_verifications': '1',
                                 'species_choice': 'all'})
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/uk/pam/admin')
    fn.assert_called_once()
