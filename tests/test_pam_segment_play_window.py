# SPDX-License-Identifier: AGPL-3.0-only
"""The 3 s window of a longer clip: stored on upload, sent to the verification page (2026-12-26)."""
import re
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import text

from app.pam.pam_segment_sampling import clean_window_start, register_sampled_segment
from tests.test_pam_verification_location_filter import engine  # noqa: F401  (throwaway Postgres)


@pytest.mark.parametrize('raw, stored', [
    ('3.5', 3.5), ('-1', -1.0), ('0', None), (None, None), ('', None), ('abc', None),
    ('nan', None), ('inf', None), ('61', None)])
def test_clean_window_start(raw, stored):
    assert clean_window_start(raw) == stored


def test_page_gets_the_window(engine, auth_client):  # noqa: F811
    client = auth_client(role='admin')

    def window():
        with patch('app.pam.routes.get_pam_db_connection', side_effect=engine.connect):
            return client.get('/uk/api/verification/next-segment',
                              query_string={'filter_location_ids': 12}).get_json()['window_start_s']
    assert window() == 0                                    # NULL: the clip starts with the detection
    with engine.begin() as c:
        c.execute(text('UPDATE segments SET window_start_s = 3.5 WHERE id = 103'))
    try:
        assert window() == 3.5
    finally:
        with engine.begin() as c:
            c.execute(text('UPDATE segments SET window_start_s = NULL WHERE id = 103'))


def test_register_stores_the_window(engine):  # noqa: F811
    with engine.connect() as c:                             # rolled back
        c.exec_driver_sql('CREATE SEQUENCE seg_w START 900; ALTER TABLE segments ALTER id SET DEFAULT nextval(\'seg_w\');'
                          'ALTER TABLE segments ADD upload_date timestamp, ADD model_id int,'
                          ' ADD selection_method text, ADD classifier_id int; ALTER TABLE detections ADD classifier_id int')
        sid = register_sampled_segment(
            c, species_id=1, detection_id=1, recording_id=1, segment_filename='w.flac', confidence=0.9,
            location_name='A1', recorded_date='2026-05-01', recorded_time='05:00', file_path='w.flac',
            window_start_s=3.5)
        assert c.execute(text('SELECT window_start_s FROM segments WHERE id = :i'), {'i': sid}).scalar() == 3.5


@pytest.mark.skipif(not shutil.which('node'), reason='node is not installed')
def test_cutter_reports_where_the_detection_sits():
    js = Path('app/pam/static/js/segment_cutter.js').read_text(encoding='utf-8')
    fn = re.search(r'function windowStart.*?\n    }', js, re.S).group(0)
    calls = '[[100, 0], [100, -3.5], [2, -3.5], [100, 1]]'  # a negative start is clamped to 0
    out = subprocess.run(['node', '-e', f'{fn}; console.log({calls}.map(([s, h]) => windowStart({{start_s: s}}, h)).join())'],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert out == '0,3.5,2,-1'
