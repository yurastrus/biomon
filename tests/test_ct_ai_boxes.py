"""DeepFaune detector boxes on /identify (toggle "Рамки ШІ", 2026-12-07).

ai_predictions.bbox_json holds DeepFaune's best box in pixels of the classified
file, (0, 0, 0, 0) for an empty frame. The series hint carries the non-zero
boxes of the winning model per photo, captioned with the per-photo classifier
label and score. AIPrediction uses JSONB, so the session is mocked.
"""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.camera_traps.ai_runner import _ai_box_coords, ai_boxes_from_rows

TEMPLATE = os.path.join(os.path.dirname(__file__), '..', 'app', 'camera_traps',
                        'templates', 'identification.html')


def _row(photo_id, bbox, base_label='roe deer', base_score=0.97, top1_label=None):
    return SimpleNamespace(photo_id=photo_id, bbox_json=bbox, base_label=base_label,
                           base_score=base_score, top1_label=top1_label or base_label)


BOX = {'x1': 551.7, 'y1': 280.1, 'x2': 615.7, 'y2': 308.3}
ZERO = {'x1': 0.0, 'y1': 0.0, 'x2': 0.0, 'y2': 0.0}


def test_zero_and_malformed_boxes_are_not_boxes():
    assert _ai_box_coords(ZERO) is None
    assert _ai_box_coords(None) is None
    assert _ai_box_coords({'x1': 1}) is None
    assert _ai_box_coords({'x1': 'a', 'y1': 0, 'x2': 1, 'y2': 1}) is None
    assert _ai_box_coords({'x1': 10, 'y1': 10, 'x2': 5, 'y2': 20}) is None  # inverted
    assert _ai_box_coords({'x1': -3, 'y1': 0, 'x2': 5, 'y2': 20}) is None
    assert _ai_box_coords(BOX) == (551.7, 280.1, 615.7, 308.3)


def test_boxes_keyed_by_photo_and_captioned_per_frame():
    out = ai_boxes_from_rows(
        [_row(1, BOX), _row(2, ZERO), _row(3, None)],
        {'roe deer': 'Козуля'})
    assert list(out) == ['1']
    assert out['1'] == {'x1': 551.7, 'y1': 280.1, 'x2': 615.7, 'y2': 308.3,
                        'label': 'Козуля', 'score': 0.97}


def test_undefined_label_falls_back_to_top1_and_unmapped_keeps_raw():
    out = ai_boxes_from_rows(
        [_row(5, BOX, base_label='undefined', base_score=0.41, top1_label='fox'),
         _row(6, BOX, base_label='Badger')],
        {'fox': 'Лисиця'})
    assert out['5']['label'] == 'Лисиця' and out['5']['score'] == 0.41
    assert out['6']['label'] == 'Badger'  # no mapping → raw model label


def _session(win_row, box_rows, label_rows):
    q_win = MagicMock()
    for m in ('join', 'outerjoin', 'filter', 'order_by'):
        getattr(q_win, m).return_value = q_win
    q_win.all.return_value = [(win_row, 0)]
    q_max = MagicMock()
    q_max.filter.return_value = q_max
    q_max.scalar.return_value = 1
    q_box = MagicMock()
    q_box.filter.return_value = q_box
    q_box.all.return_value = box_rows
    sess = MagicMock()
    sess.query.side_effect = [q_win, q_max, q_box]
    species = MagicMock()
    species.fetchone.return_value = SimpleNamespace(
        common_name_ua='Козуля', common_name_en='Roe deer', scientific_name='Capreolus capreolus')
    sess.execute.side_effect = [species, label_rows]
    return sess


def test_series_hint_carries_boxes_of_winning_model():
    win = SimpleNamespace(prediction_species_id=42, prediction_label='roe deer',
                          prediction_score=0.9, animal_count=1, model_id=7)
    labels = [SimpleNamespace(label='roe deer', common_name_ua='Козуля',
                              common_name_en='Roe deer', scientific_name='Capreolus capreolus')]
    sess = _session(win, [_row(11, BOX), _row(12, ZERO)], labels)
    with patch('app.camera_traps.ai_runner.get_ct_session', return_value=sess):
        from app.camera_traps.ai_runner import get_observation_ai_prediction
        result = get_observation_ai_prediction(123, lang_code='en')
    assert result['species_label'] == 'Roe deer'
    assert list(result['boxes']) == ['11']
    assert result['boxes']['11']['label'] == 'Roe deer'


def test_box_failure_does_not_lose_the_hint():
    win = SimpleNamespace(prediction_species_id=None, prediction_label='roe deer',
                          prediction_score=0.9, animal_count=1, model_id=7)
    q_win = MagicMock()
    for m in ('join', 'outerjoin', 'filter', 'order_by'):
        getattr(q_win, m).return_value = q_win
    q_win.all.return_value = [(win, 0)]
    q_max = MagicMock()
    q_max.filter.return_value = q_max
    q_max.scalar.return_value = None
    sess = MagicMock()
    sess.query.side_effect = [q_win, q_max, RuntimeError('boom')]
    sess.execute.return_value.scalar.return_value = None
    with patch('app.camera_traps.ai_runner.get_ct_session', return_value=sess):
        from app.camera_traps.ai_runner import get_observation_ai_prediction
        result = get_observation_ai_prediction(123)
    assert result['species_label'] == 'roe deer'
    assert result['boxes'] == {}


def test_identify_page_has_persistent_toggle():
    html = open(TEMPLATE, encoding='utf-8').read()
    assert 'id="ai-boxes-toggle-input"' in html
    assert 'id="ai-box-layer"' in html
    assert "localStorage.getItem('ct-ai-boxes')" in html
    # The toggle sits after every autoplay control, before the hotkey buttons.
    i = html.index('id="ai-boxes-toggle-input"')
    assert html.index('id="autoplay-buffer"') < i < html.index('id="hotkeys-hint"')
    # form.reset() on every series must not drop the remembered state
    assert "$('#ai-boxes-toggle-input').prop('checked', aiBoxesOn);" in html
