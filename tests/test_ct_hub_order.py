"""
Hub section order on the CT and PAM landing pages.

History: #40 (earlier) put "Analytics" first on the CT hub. Superseded on
2026-12-08 at the user's request: the working sections come first, i.e.
"Робота" on the CT hub and "Верифікація" on the PAM hub, analytics below.
"""
import re


def _section_titles(body):
    return re.findall(r'class="hub-section-title">([^<]+)<', body)


def test_ct_overview_work_first(auth_client, db_session):
    cl = auth_client(role='admin')
    resp = cl.get('/uk/camera-traps/')
    assert resp.status_code == 200
    titles = _section_titles(resp.get_data(as_text=True))
    assert titles[:2] == ['Робота', 'Аналітика'], titles


def test_pam_home_verification_first(auth_client, db_session):
    cl = auth_client(role='admin')
    resp = cl.get('/uk/pam')
    assert resp.status_code == 200
    titles = _section_titles(resp.get_data(as_text=True))
    assert titles[:2] == ['Верифікація', 'Аналітика'], titles
