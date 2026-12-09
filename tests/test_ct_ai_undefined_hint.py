"""/identify hint when DeepFaune's series answer is 'undefined' (2026-12-09).

'undefined' tells the verifier nothing, so the hint shows the best meaningful
frame answer: most frames, then best score; 'empty' and 'undefined' frames do
not count, an 'undefined' frame counts as its top-1 (as on the boxes). Series
with any other answer keep the hint as before.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.camera_traps.ai_runner import undefined_hint_fallback


def _f(base, bscore, top1='dog', tscore=0.66):
    return SimpleNamespace(base_label=base, base_score=bscore,
                           top1_label=top1, top1_score=tscore)


def test_series_147289_human_on_most_frames_wins():
    frames = [_f('empty', 1.0), _f('empty', 1.0), _f('human', 1.0),
              _f('undefined', 0.66), _f('human', 1.0), _f('human', 1.0)]
    assert undefined_hint_fallback(frames) == ('human', 1.0)


def test_undefined_frames_count_as_their_top1():
    frames = [_f('undefined', 0.5, 'fox', 0.5), _f('undefined', 0.6, 'fox', 0.6),
              _f('human', 1.0)]
    assert undefined_hint_fallback(frames) == ('fox', 0.6)


def test_tie_on_frames_broken_by_score():
    frames = [_f('human', 0.8), _f('undefined', 0.9, 'dog', 0.9)]
    assert undefined_hint_fallback(frames) == ('dog', 0.9)


def test_all_empty_falls_back_to_frames_top1():
    frames = [_f('empty', 1.0, 'Roe Deer', 0.4), _f('empty', 1.0, 'roe deer', 0.3),
              _f('empty', 1.0, 'fox', 0.9)]
    assert undefined_hint_fallback(frames) == ('roe deer', 0.4)


def test_nothing_meaningful_keeps_undefined():
    frames = [_f('empty', 1.0, top1='undefined'), _f('undefined', 0.3, None, None)]
    assert undefined_hint_fallback(frames) is None
    assert undefined_hint_fallback([]) is None


def _session(win, frames, label_map_id, species_row, win_rows=None):
    q_win = MagicMock()
    for m in ('join', 'outerjoin', 'filter'):
        getattr(q_win, m).return_value = q_win
    q_win.all.return_value = win_rows or [(win, 0)]
    q_max = MagicMock()
    q_max.filter.return_value = q_max
    q_max.scalar.return_value = 1
    q_frames = MagicMock()
    q_frames.filter.return_value = q_frames
    q_frames.all.return_value = frames
    q_box = MagicMock()
    q_box.filter.return_value = q_box
    q_box.all.return_value = []
    sess = MagicMock()
    sess.query.side_effect = [q_win, q_max, q_frames, q_box]
    lookup = MagicMock()
    lookup.scalar.return_value = label_map_id
    species = MagicMock()
    species.fetchone.return_value = species_row
    sess.execute.side_effect = [lookup, species]
    return sess


def test_hint_shows_fallback_species_and_its_score():
    win = SimpleNamespace(prediction_species_id=None, prediction_label='undefined',
                          prediction_score=0.66, top1_label='dog', top1_score=0.66,
                          animal_count=0, model_id=5)
    frames = [_f('empty', 1.0), _f('human', 1.0), _f('human', 1.0), _f('undefined', 0.66)]
    sess = _session(win, frames, -5, SimpleNamespace(
        common_name_ua='Людина', common_name_en='Human', scientific_name='Homo sapiens'))
    with patch('app.camera_traps.ai_runner.get_ct_session', return_value=sess):
        from app.camera_traps.ai_runner import get_observation_ai_prediction
        result = get_observation_ai_prediction(147289)
    assert result['species_label'] == 'Людина'
    assert result['species_id'] == -5
    assert result['score'] == 1.0


def test_defined_series_answer_is_untouched():
    win = SimpleNamespace(prediction_species_id=42, prediction_label='roe deer',
                          prediction_score=0.9, top1_label='roe deer', top1_score=0.9,
                          animal_count=1, model_id=7)
    q_win = MagicMock()
    for m in ('join', 'outerjoin', 'filter'):
        getattr(q_win, m).return_value = q_win
    q_win.all.return_value = [(win, 0)]
    q_max = MagicMock()
    q_max.filter.return_value = q_max
    q_max.scalar.return_value = 1
    q_box = MagicMock()
    q_box.filter.return_value = q_box
    q_box.all.return_value = []
    sess = MagicMock()
    sess.query.side_effect = [q_win, q_max, q_box]  # no frame query
    species = MagicMock()
    species.fetchone.return_value = SimpleNamespace(
        common_name_ua='Козуля', common_name_en='Roe deer', scientific_name='Capreolus capreolus')
    sess.execute.side_effect = [species]
    with patch('app.camera_traps.ai_runner.get_ct_session', return_value=sess):
        from app.camera_traps.ai_runner import get_observation_ai_prediction
        result = get_observation_ai_prediction(1)
    assert result['species_label'] == 'Козуля'
    assert result['score'] == 0.9


def test_mixed_no_species_group_with_undefined_takes_fallback():
    """Series 133557: the winning no-species group mixes 'chamois' (best frame)
    with 'undefined' frames; like the filter SQL, the hint uses the fallback."""
    win = SimpleNamespace(prediction_species_id=None, prediction_label='chamois',
                          prediction_score=0.91, animal_count=1, model_id=5)
    und = SimpleNamespace(prediction_species_id=None, prediction_label='undefined',
                          prediction_score=0.6, animal_count=1, model_id=5)
    frames = [_f('undefined', 0.6, 'roe deer', 0.6), _f('undefined', 0.5, 'roe deer', 0.5),
              _f('chamois', 0.91, 'chamois', 0.91)]
    sess = _session(win, frames, 4, SimpleNamespace(
        common_name_ua='Козуля', common_name_en='Roe deer', scientific_name='Capreolus capreolus'),
        win_rows=[(win, 0), (und, 0), (und, 0)])
    with patch('app.camera_traps.ai_runner.get_ct_session', return_value=sess):
        from app.camera_traps.ai_runner import get_observation_ai_prediction
        result = get_observation_ai_prediction(133557)
    assert result['species_label'] == 'Козуля'
    assert result['species_id'] == 4
