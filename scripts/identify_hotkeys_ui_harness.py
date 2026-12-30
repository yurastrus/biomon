"""Local UI harness for /identify keyboard shortcuts (2026-11-02).

SQLite main DB, SQLite CT session with a few species and behaviour tags (some
with fixed keys), a fake "next series" API that serves numbered SVG frames.
Touches no real database. Serves on http://127.0.0.1:5079; open /__login
first (logs in a fake admin and lands on /uk/camera-traps/identify).

    venv/Scripts/python scripts/identify_hotkeys_ui_harness.py

AI boxes: set HARNESS_AI_BOXES to a folder with real samples (see _sample_series).
"""
import itertools
import os
import sys
from unittest.mock import MagicMock, patch

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

patch('app.camera_traps.database.create_engine', return_value=MagicMock()).start()

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.camera_traps import models as m  # noqa: E402

ct_engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                          poolclass=StaticPool)
for t in (m.Species.__table__, m.BehaviorType.__table__, m.SpeciesProposal.__table__,
          m.Observation.__table__, m.Photo.__table__, m.Identification.__table__):
    t.create(bind=ct_engine)
ct_session = sessionmaker(bind=ct_engine)()
ct_session.add_all([
    m.Species(id=-1, scientific_name='empty', category='empty',
              common_name_ua='Пусто', common_name_en='Empty'),
    m.Species(id=1, scientific_name='Vulpes vulpes', category='mammal',
              common_name_ua='Лисиця', common_name_en='Red fox'),
    m.Species(id=2, scientific_name='Capreolus capreolus', category='mammal',
              common_name_ua='Козуля', common_name_en='Roe deer'),
    m.Species(id=3, scientific_name='Sus scrofa', category='mammal',
              common_name_ua='Кабан', common_name_en='Wild boar'),
])
if os.environ.get('HARNESS_REAL_SPECIES'):
    # Docs screenshots (2026-12-07): a species list shaped like production's
    # (real categories and the special negative-id options), for guide pictures.
    ct_session.query(m.Species).filter(m.Species.id > 0).update({'category': 'mammals'})
    ct_session.add_all([m.Species(id=i, scientific_name=s, category=c, common_name_ua=u,
                                  common_name_en=e) for i, s, c, u, e in [
        (4, 'Cervus elaphus', 'mammals', 'Олень благородний', 'Red deer'),
        (5, 'Meles meles', 'mammals', 'Борсук', 'Badger'),
        (6, 'Lepus europaeus', 'mammals', 'Заєць сірий', 'Brown hare'),
        (7, 'Canis lupus', 'mammals', 'Вовк', 'Grey wolf'),
        (12, 'Garrulus glandarius', 'birds', 'Сойка', 'Eurasian jay'),
        (-18, 'otherbird', 'birds', 'Птах', 'Bird'),
        (-29, 'mammal', 'mammals', 'Ссавець', 'Mammal'),
        (-5, 'Homo sapiens', 'other', 'Людина', 'Human'),
        (-3, 'vehicle', 'other', 'Автомобіль', 'Car'),
        (-2, 'other', 'other', 'Інший вид', 'Other species'),
        (-6, 'not identifiable', 'other', 'Неможливо визначити', 'Not identifiable'),
    ]])
TAGS = [('Переміщення', 'Moving', 1), ('Самець', 'Male', 2), ('Харчування', 'Feeding', 3),
        ('Обслуговування фотопасток', 'Photo traps maintenance', 4), ('Самиця', 'Female', 5),
        ('Пильність', 'Vigilance', 6), ('Дорослий з потомством', 'Adult with juveniles', 7),
        ('Вигул собак(и)', 'Dog walking', 8), ('Молода особина', 'Juvenile', 9),
        ('Відпочинок', 'Resting', 10), ('Соціальна взаємодія', 'Social interaction', None),
        ('Їзда на велосипеді', 'Biking', None), ('Догляд за собою', 'Grooming', None),
        ('Маркування території', 'Territory marking', None)]
ct_session.add_all([m.BehaviorType(name_ua=u, name_en=e, hotkey=k) for u, e, k in TAGS])
ct_session.commit()
ct_session.close = lambda: None

patch('app.camera_traps.routes.get_ct_session', return_value=ct_session).start()
patch('app.camera_traps.routes.close_ct_session').start()
# Species proposals (2026-12): "Виду немає у списку" and the pending group.
patch('app.camera_traps.species_proposals.get_ct_session', return_value=ct_session).start()
patch('app.camera_traps.species_proposals.close_ct_session').start()
# /admin/species with its "keep photos" checkboxes
patch('app.camera_traps.species_admin.get_ct_engine', return_value=ct_engine).start()
patch('app.camera_traps.database.get_ct_session', return_value=ct_session).start()
patch('app.camera_traps.database.close_ct_session').start()
patch('app.camera_traps.routes.get_species_ranking', return_value={}).start()
patch('app.camera_traps.routes.get_behavior_ranking', return_value={}).start()
# AI filter list: "Empty" sits mid-alphabet in the real query, the template
# moves it up next to "not empty".
AI_SPECIES = [{'id': i, 'text': f'{n} ({c})'} for i, n, c in [
    (5, 'Борсук (Meles meles)', 12), (6, 'Вовк (Canis lupus)', 3), (1, 'Лисиця (Vulpes vulpes)', 40),
    (2, 'Козуля (Capreolus capreolus)', 210), (7, 'Куниця (Martes sp.)', 9), (8, 'Олень (Cervus elaphus)', 88),
    (-1, 'Пусто', 530), (3, 'Кабан (Sus scrofa)', 140), (9, 'Рись (Lynx lynx)', 2), (10, 'Заєць (Lepus europaeus)', 31),
]]
patch('app.camera_traps.ai_runner.is_ai_available', return_value=True).start()
AI_LIST_CALLS = itertools.count()


def fake_ai_options(**_):
    """Every call returns smaller counts, so a refresh of the open list shows;
    from the 3rd call on the lynx is gone (its last series answered)."""
    import re
    n = next(AI_LIST_CALLS)
    items = [{'id': s['id'], 'text': re.sub(r'\((\d+)\)$', lambda c: f'({int(c[1]) - n})', s['text'])}
             for s in AI_SPECIES if not (s['id'] == 9 and n >= 2)]
    return {'items': items, 'group_counts': {'': 1200 - n, 'not_empty': 535 - n, 'animals': 495 - n}}


patch('app.camera_traps.ai_runner.get_ai_filter_options', side_effect=fake_ai_options).start()

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False

with app.app_context():
    from app.models import Role, User
    db.create_all()
    u = User(username='harness_admin', password_hash='x')
    u.roles.append(Role(name='admin'))
    db.session.add(u)
    from app.models import Institution
    for i, (uk, eco) in enumerate([('Розточчя', 'Розточчя'), ('Яворівський НПП', 'Розточчя'),
                                   ('Карпатський БЗ', 'Карпати'), ('Синевир', 'Карпати'),
                                   ('Ужанський НПП', 'Карпати'), ('Гуцульщина', 'Карпати'),
                                   ('Шацький НПП', 'Полісся'), ('Древлянський', 'Полісся'),
                                   ('Черемський', 'Полісся'), ('Деснянсько-Старогутський', 'Полісся')], 1):
        db.session.add(Institution(name_uk=uk, code=f'I{i}', ecoregion_uk=eco))
    db.session.commit()
    uid = u.id

_series = itertools.count(101)
SUBMITTED = []
NEXT_CALLS = []
# Slow "next series" like production (~0.5 s), so the prefetch shows.
NEXT_DELAY = float(os.environ.get('HARNESS_NEXT_DELAY', '0.6'))


# "Рамки ШІ" (2026-12-07): HARNESS_AI_BOXES=<dir> with ai_box_samples.json
# ([{obs, photos: [{f, bbox, label, score, top1}]}]) and ai_box_thumbs/<f>
# serves real thumbnails with their real DeepFaune boxes. Without it the SVG
# frames get a synthetic box (frame 3 has none, frame 1 sits at the top edge).
AI_BOX_DIR = os.environ.get('HARNESS_AI_BOXES')
AI_SAMPLES = []
if AI_BOX_DIR:
    import json
    with open(os.path.join(AI_BOX_DIR, 'ai_box_samples.json'), encoding='utf-8') as fh:
        AI_SAMPLES = json.load(fh)
AI_NAMES = {'roe deer': 'Козуля', 'fox': 'Лисиця', 'wild boar': 'Кабан', 'red deer': 'Олень',
            'bird corvid': 'Воронові', 'bird passerine': 'Горобцеподібні', 'badger': 'Борсук'}


AI_NAMES_EN = {k: k.capitalize() for k in AI_NAMES}


def _sample_series(obs, lang_code='uk'):
    from types import SimpleNamespace
    from app.camera_traps.ai_runner import ai_boxes_from_rows
    if AI_SAMPLES:
        fixed = os.environ.get('HARNESS_FIXED_SAMPLE')  # docs screenshots: same series every time
        s = AI_SAMPLES[int(fixed) if fixed else obs % len(AI_SAMPLES)]
        photos = [{'id': obs * 100 + i, 'thumbnail_url': f'/__thumb/{p["f"]}',
                   'captured_at': f'2026-11-02 12:00:{i:02d}'} for i, p in enumerate(s['photos'])]
        rows = [SimpleNamespace(photo_id=obs * 100 + i, bbox_json=p['bbox'], base_label=p['label'],
                                base_score=p['score'], top1_label=p['top1'])
                for i, p in enumerate(s['photos'])]
    else:
        photos = [{'id': obs * 100 + i, 'thumbnail_url': f'/__img/{obs}/{i}',
                   'captured_at': f'2026-11-02 12:00:{i:02d}'} for i in range(6)]
        sizes = [(960, 720), (866, 649), (822, 616)]
        rows = []
        for i in range(6):
            w, h = sizes[i % 3]
            box = (None if i == 2 else
                   {'x1': w * 0.30, 'y1': 2.0 if i == 0 else h * 0.40,
                    'x2': w * 0.55, 'y2': h * 0.75})
            rows.append(SimpleNamespace(photo_id=obs * 100 + i, bbox_json=box,
                                        base_label='roe deer', base_score=0.9 + i / 100,
                                        top1_label='roe deer'))
    return photos, {'species_id': 2, 'species_label': 'Roe deer' if lang_code == 'en' else 'Козуля', 'score': 0.95,
                    'animal_count': 1, 'boxes': ai_boxes_from_rows(rows, AI_NAMES_EN if lang_code == 'en' else AI_NAMES)}


def fake_next(lang_code):
    import time
    from flask import jsonify, request
    time.sleep(NEXT_DELAY)
    obs = next(_series)
    NEXT_CALLS.append({'served': obs, 'exclude': request.args.getlist('exclude_obs_id')})
    photos, ai_prediction = _sample_series(obs, lang_code)
    return jsonify({
        'observation_id': obs, 'location_name': 'Харнес', 'review_mode': False,
        'photos': photos, 'ai_prediction': ai_prediction, 'my_identification': None,
    })


@app.route('/__thumb/<path:name>')
def _thumb(name):
    from flask import abort, send_from_directory
    if not AI_BOX_DIR:
        abort(404)
    return send_from_directory(os.path.join(AI_BOX_DIR, 'ai_box_thumbs'), name)


def fake_submit(lang_code):
    from flask import jsonify, request
    SUBMITTED.append(request.get_json())
    print('SUBMIT', request.get_json(), flush=True)
    return jsonify({'ok': True}), 201


app.view_functions['camera_traps.next_observation_for_identification'] = fake_next
app.view_functions['camera_traps.submit_identification'] = fake_submit


def fake_stats(lang_code):
    from flask import jsonify
    return jsonify({'remaining_count': 40 - len(SUBMITTED), 'already_identified_count': 8,
                    'identified_today': len(SUBMITTED)})


app.view_functions['camera_traps.api_get_identification_stats'] = fake_stats


@app.route('/__img/<int:obs>/<int:i>')
def _img(obs, i):
    from flask import Response
    # Real thumbnails of one series come in slightly different sizes (old
    # 300 KB cap shrank detailed frames: 960/866/822 px); the frame must not jump.
    w, h = [(960, 720), (866, 649), (822, 616)][i % 3]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">'
           f'<rect width="100%" height="100%" fill="hsl({i * 50},40%,45%)"/>'
           f'<text x="50%" y="55%" font-size="90" text-anchor="middle" fill="#fff">'
           f'{obs} · {i + 1}</text></svg>')
    return Response(svg, mimetype='image/svg+xml')


@app.route('/__submitted')
def _submitted():
    from flask import jsonify
    return jsonify(SUBMITTED)


@app.route('/__next_calls')
def _next_calls():
    from flask import jsonify
    return jsonify(NEXT_CALLS)


@app.route('/__login')
def _login():
    from flask import redirect
    from flask_login import login_user
    login_user(db.session.get(User, uid))
    return redirect('/uk/camera-traps/identify')


if __name__ == '__main__':
    app.run(port=int(os.environ.get('HARNESS_PORT', 5079)), debug=False, use_reloader=False)
