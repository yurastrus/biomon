"""Top verifiers widget on /pam/verification/segments (bar chart, 2026-12-08).

The API flags import accounts ("system (import)") with ``is_system`` so the
page can mute them; the template draws horizontal bars instead of a list.
"""
from unittest.mock import MagicMock, patch


def _conn_with_rows(rows):
    conn = MagicMock()
    result = MagicMock()
    result.fetchall.return_value = rows
    conn.execute.return_value = result
    return conn


def test_top_verifiers_flags_system_account(app, auth_client, make_user):
    client = auth_client(role='admin')
    sys_user = make_user(username='system (import)')
    person = make_user(username='vasylyna')
    conn = _conn_with_rows([(sys_user.id, 4297), (person.id, 3923)])
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = client.get('/uk/api/pam/verification/top-verifiers')
    assert resp.status_code == 200
    data = resp.get_json()['verifiers']
    assert data == [
        {'username': 'system (import)', 'verifications_count': 4297, 'is_system': True},
        {'username': 'vasylyna', 'verifications_count': 3923, 'is_system': False},
    ]


def test_segments_page_renders_bar_chart(app, auth_client, mock_pam_conn):
    client = auth_client(role='admin')
    with mock_pam_conn():
        resp = client.get('/uk/pam/verification/segments')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'top-verifiers-bar' in html
    assert 'is-system' in html


def test_bar_styles_exist_in_pam_css():
    with open('app/pam/static/css/pam_style.css', encoding='utf-8') as f:
        css = f.read()
    for cls in ('.top-verifiers-row', '.top-verifiers-bar', '.top-verifiers-row.is-system'):
        assert cls in css
