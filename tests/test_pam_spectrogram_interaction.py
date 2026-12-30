"""
Task #16: spectrogram smooth playback line + click-to-seek + drag.

This is a client-side (JS+CSS) feature -- pytest does not run JS, so this is
only a regression guard: the verify page renders and contains the key
constructs of the new logic. Behavioral testing is done manually in a browser
(7 steps in the report).

Run:
    venv/Scripts/python -m pytest tests/test_pam_spectrogram_interaction.py -v
"""
from collections import namedtuple
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = REPO_ROOT / 'app/pam/templates/pam_verification_interface.html'
CSS = REPO_ROOT / 'app/pam/static/css/pam_style.css'


def _mock_pam_conn():
    conn = MagicMock()
    result = MagicMock()
    result.fetchall.return_value = []
    result.fetchone.return_value = None
    result.scalar.return_value = 0
    result.__iter__ = lambda self: iter([])
    conn.execute.return_value = result
    return conn


def test_verify_page_renders_with_interaction_js(auth_client):
    """Page renders (200) and carries the new interactive logic."""
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.routes.get_pam_db_connection', return_value=_mock_pam_conn()):
        resp = cl.get('/uk/pam/verification/verify')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    # RAF smooth-loop
    assert 'requestAnimationFrame' in html
    assert 'cancelAnimationFrame' in html
    # click-to-seek + drag helpers
    assert 'clientXToTime' in html
    assert 'isDragging' in html
    assert "addEventListener('mousedown'" in html
    assert "addEventListener('touchmove'" in html
    # a11y
    assert 'role="slider"' in html
    filters = html.split('class="filters-panel"', 1)[1].split('id="user-stats"', 1)[0]
    assert filters.index('id="verification-sort"') < filters.index('id="class-filter"')
    assert 'verificationSort.select2({' in html
    # Greatest benefit is the default order; only ?sort_by=consensus opens the other (2026-12-30).
    assert filters.index('value="benefit"') < filters.index('value="consensus"')
    assert "DEEP.get('sort_by') === 'consensus' ? 'consensus' : 'benefit'" in html
    assert 'id="verification-interface" style="display: none;"' not in html
    # Stats sit in the left column under the filters, above the segment info (2026-12-17).
    assert html.index('class="filters-panel"') < html.index('id="user-stats"') < html.index('class="segment-info"')


def test_previous_answer_can_be_reopened_even_when_queue_is_empty(auth_client):
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.routes.get_pam_db_connection', return_value=_mock_pam_conn()):
        response = cl.get('/en/pam/verification/verify')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert html.count('class="btn btn-secondary verify-back"') == 2
    empty_queue = html.split('id="no-segment-message"', 1)[1].split('</div>', 1)[0]
    assert 'Return to the previous answer' in empty_queue
    assert 'Editing your previous answer. Choose the correct option.' in html


def test_verification_page_shows_taxa_and_species_above_verdicts(auth_client):
    species_row = namedtuple('SpeciesRow', (
        'species_id', 'scientific_name', 'common_name_uk', 'common_name_en',
        'class_name', 'order_name', 'family_name',
    ))
    conn = _mock_pam_conn()
    conn.execute.return_value.fetchall.return_value = [
        species_row(5, 'Parus major', None, 'Great tit', 'Aves', 'Passeriformes', 'Paridae'),
        species_row(6, 'Corvus corax', None, 'Raven', 'Aves', 'Passeriformes', 'Corvidae'),
        species_row(7, 'Unclassified', None, None, None, '', None),
    ]
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        response = auth_client(role='admin').get('/en/pam/verification/verify')

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    orders = html.split('id="order-filter"', 1)[1].split('</select>', 1)[0]
    families = html.split('id="family-filter"', 1)[1].split('</select>', 1)[0]
    assert orders.count('value="Passeriformes"') == 1
    assert orders.count('value=""') == 1
    assert 'All orders' in orders and 'All families' in families
    assert families.index('Corvidae') < families.index('Paridae')
    assert html.index('id="verdict-species"') < html.index('id="verify-yes"')
    assert "$('#verdict-species').text(segment.species_display_name)" in html
    # The left panel no longer repeats the name; xeno-canto sits by the verdict title.
    assert 'id="segment-species"' not in html
    assert html.index('id="verdict-species"') < html.index('id="segment-xc-link"') < html.index('id="verify-yes"')
    css = CSS.read_text(encoding='utf-8')
    species_style = css.split('.verification-current-species {', 1)[1].split('}', 1)[0]
    assert 'text-align: center' in species_style


def test_padding_constants_unchanged(auth_client):
    """Matplotlib axis constants unchanged (12.0 / 1.6)."""
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.routes.get_pam_db_connection', return_value=_mock_pam_conn()):
        html = cl.get('/uk/pam/verification/verify').get_data(as_text=True)
    assert 'SPECTROGRAM_PADDING_LEFT_PERCENT = 12.0' in html
    assert 'SPECTROGRAM_PADDING_RIGHT_PERCENT = 1.6' in html


def test_region_line_logic_preserved(auth_client):
    """Yellow region-lines for long files are left untouched."""
    cl = auth_client(role='pam_verifier')
    with patch('app.pam.routes.get_pam_db_connection', return_value=_mock_pam_conn()):
        html = cl.get('/uk/pam/verification/verify').get_data(as_text=True)
    assert 'region-start-line' in html
    assert 'region-end-line' in html
    assert 'duration > WINDOW_SECONDS + 0.25' in html  # only clips longer than the 3 s window


def test_verification_grid_right_column_is_flexible():
    """#33: the right column (spectrogram) must be minmax(0, 760px), not a
    hard 760px -- otherwise on narrow screens the right edge gets clipped."""
    css = CSS.read_text(encoding='utf-8')
    start = css.index('.verification-layout {')
    block = css[start:css.index('}', start) + 1]
    assert 'minmax(0, 760px)' in block, (
        'права колонка має бути гнучкою (minmax), щоб сонограма вписувалась')
    assert '480px 760px' not in block, 'жорсткий grid повертати не можна'


def test_css_playback_line_is_draggable():
    """CSS: the line is now interactive (pointer-events:auto, ew-resize),
    with an expanded hit-area via ::before."""
    css = CSS.read_text(encoding='utf-8')
    # find the #playback-line block
    start = css.index('#playback-line {')
    block = css[start:css.index('}', start) + 1]
    assert 'pointer-events: auto' in block
    assert 'cursor: ew-resize' in block
    assert 'touch-action: none' in block
    assert '#playback-line::before' in css
    # the old unsafe rule is removed specifically from the main block
    assert 'pointer-events: none' not in block
