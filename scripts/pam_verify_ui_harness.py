"""Local UI harness: PAM audio verification page (/pam/verification/verify).

Made for the beginner guide screenshots (2026-12-07). SQLite main DB and faked
PAM endpoints: touches no real database. Serves on http://127.0.0.1:5085
(HARNESS_PORT overrides); open /__login first (fake admin, lands on the page).

One real segment is served for every request: set HARNESS_PAM_SAMPLE to a
folder with ``seg.png`` (spectrogram) and ``seg.flac`` (audio). Custom
spectrogram views (2026-12-17) are rendered from that ``seg.flac``; band
presets (global and personal) and the saved per-user view live in memory.

    venv/Scripts/python scripts/pam_verify_ui_harness.py
"""
import os
import sys
from unittest.mock import MagicMock, patch

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

patch('app.camera_traps.database.create_engine', return_value=MagicMock()).start()

from flask import g, jsonify, render_template, request, send_from_directory  # noqa: E402
from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

SAMPLE = os.environ.get('HARNESS_PAM_SAMPLE', '')

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False

with app.app_context():
    from app.models import Role, User
    db.create_all()
    u = User(username='harness_admin', password_hash='x')
    u.roles.append(Role(name='admin'))
    db.session.add(u)
    db.session.commit()
    uid = u.id

SPECIES = {
    'uk': ['Вільшанка (Erithacus rubecula)', 'Зяблик (Fringilla coelebs)',
           'Синиця велика (Parus major)', 'Дрізд співочий (Turdus philomelos)'],
    'en': ['European robin (Erithacus rubecula)', 'Common chaffinch (Fringilla coelebs)',
           'Great tit (Parus major)', 'Song thrush (Turdus philomelos)'],
}


def fake_page(lang_code):
    g.lang_code = lang_code
    return render_template(
        'pam_verification_interface.html',
        available_species=[{'id': i + 1, 'name': n} for i, n in enumerate(SPECIES[lang_code])],
        locations=[{'id': 5, 'text': 'PAM-05'}],
        institutions=[{'id': 1, 'text': 'ПЗ "Розточчя"' if lang_code == 'uk' else 'Roztochya Nature Reserve'}],
        max_queue_skips=50, classes=['Aves', 'Amphibia'], orders=['Passeriformes'],
        families=['Muscicapidae', 'Fringillidae', 'Paridae', 'Turdidae'],
        spectro_settings=SETTINGS.get('saved'),
        comments_enabled=True, max_comment_chars=500)


def fake_segment(lang_code):
    return jsonify({
        'segment_id': 7, 'scientific_name': 'Erithacus rubecula',
        'species_display_name': SPECIES[lang_code][0],
        'location_name': 'PAM-05', 'recorded_date': '17.08.2026', 'recorded_time': '05:14:05',
        'rights_holder': None, 'audio_url': '/__audio',
        'window_start_s': float(os.environ.get('HARNESS_WINDOW_START') or 0), 'sample_rate': _sample_rate(),
        'my_comment': COMMENTS.get(7),
    })


def fake_stats(lang_code):
    return jsonify({'user_stats': {'total_verifications': 37, 'positive_verifications': 29,
                                   'negative_verifications': 6, 'skipped_verifications': 0,
                                   'remaining_verifications': 412}})


COMMENTS = {}     # segment id -> the harness user's comment (pam_segment_comments in memory)


def fake_comment(lang_code):
    data = request.get_json(silent=True) or {}
    COMMENTS[data['segment_id']] = (data.get('comment') or '').strip() or None
    print('COMMENT', data, flush=True)
    return jsonify({'saved': True, 'comment': COMMENTS[data['segment_id']]})


def fake_submit(lang_code):
    data = request.get_json(silent=True) or {}
    if 'comment' in data:
        COMMENTS[data['segment_id']] = (data.get('comment') or '').strip() or None
    print('SUBMIT', data, flush=True)
    return jsonify({'success': True, 'token': 'x'})


def fake_spectrogram(lang_code, segment_id):
    return send_from_directory(SAMPLE, 'seg.png')


def _sample_rate():
    from app.pam.spectro_view import sample_rate_of
    return sample_rate_of(os.path.join(SAMPLE, 'seg.flac'))


# Custom spectrograms: the real renderer on the sample file; presets kept in memory
# (seeded like migration 0015), so saving and deleting work without pam_db.
PRESETS = [
    {'id': 1, 'name_uk': 'Сичик-горобець: пісня', 'name_en': 'Eurasian Pygmy Owl: song',
     'bands': [[500, 4000], [2400, 3300], [1100, 1800]]},
    {'id': 2, 'name_uk': 'Співочі птахи: 2–8 кГц', 'name_en': 'Songbirds: 2-8 kHz',
     'bands': [[500, 11000], [2000, 8000]]},
    {'id': 3, 'name_uk': 'Мій: жаби', 'name_en': None, 'bands': [[200, 3000]], 'scope': 'mine'},
]
SETTINGS = {}     # 'saved': the last PUT of /api/pam/spectrogram-settings (survives a page reload)


def fake_view(lang_code, segment_id):
    from flask import Response
    from app.pam import spectro_view as sv
    try:
        view = sv.parse_view(request.args)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    print('VIEW', request.query_string.decode(), flush=True)
    return Response(sv.render_view(os.path.join(SAMPLE, 'seg.flac'), view), mimetype='image/png')


def _preset_out(p, lang_code):
    scope = p.get('scope', 'global')
    return {**p, 'scope': scope, 'can_delete': True,
            'name': (p['name_en'] or p['name_uk']) if lang_code == 'en' else p['name_uk']}


def fake_presets(lang_code):
    ordered = sorted(PRESETS, key=lambda p: p.get('scope') == 'mine')
    return jsonify({'available': True, 'can_edit': True, 'can_save_personal': True,
                    'presets': [_preset_out(p, lang_code) for p in ordered]})


def fake_preset_create(lang_code):
    from app.pam import spectro_view as sv
    data = request.get_json(silent=True) or {}
    try:
        bands = sv.parse_bands(data.get('bands'))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    p = {'id': max([x['id'] for x in PRESETS] or [0]) + 1, 'name_uk': data.get('name_uk'),
         'name_en': data.get('name_en') or None, 'bands': sv.preset_bands_json(bands),
         'scope': data.get('scope') or 'global'}
    print('PRESET', p, flush=True)
    PRESETS.append(p)
    return jsonify({'preset': _preset_out(p, lang_code)}), 201


def fake_preset_delete(lang_code, preset_id):
    PRESETS[:] = [p for p in PRESETS if p['id'] != preset_id]
    return jsonify({'deleted': preset_id})


def fake_settings(lang_code):
    return jsonify({'available': True, 'settings': SETTINGS.get('saved')})


def fake_settings_save(lang_code):
    from app.pam.spectro_routes import clean_settings
    try:
        SETTINGS['saved'] = clean_settings(request.get_json(silent=True))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    print('SETTINGS', SETTINGS['saved'], flush=True)
    return jsonify({'settings': SETTINGS['saved']})


app.view_functions['pam.verification_interface'] = fake_page
app.view_functions['pam.api_spectrogram_settings'] = fake_settings
app.view_functions['pam.api_spectrogram_settings_save'] = fake_settings_save
app.view_functions['pam.serve_spectrogram_view'] = fake_view
app.view_functions['pam.api_spectrogram_presets'] = fake_presets
app.view_functions['pam.api_spectrogram_preset_create'] = fake_preset_create
app.view_functions['pam.api_spectrogram_preset_delete'] = fake_preset_delete
app.view_functions['pam.api_next_verification_segment'] = fake_segment
app.view_functions['pam.api_verification_stats'] = fake_stats
app.view_functions['pam.api_verification_filter_options'] = lambda lang_code: jsonify({})
app.view_functions['pam.api_submit_verification'] = fake_submit
app.view_functions['pam.api_segment_comment'] = fake_comment
app.view_functions['pam.serve_spectrogram_image'] = fake_spectrogram


@app.route('/__audio')
def _audio():
    return send_from_directory(SAMPLE, 'seg.flac', mimetype='audio/flac')


@app.route('/__login')
def _login():
    from flask import redirect
    from flask_login import login_user
    login_user(db.session.get(User, uid))
    return redirect('/uk/pam/verification/verify')


if __name__ == '__main__':
    app.run(port=int(os.environ.get('HARNESS_PORT', 5085)), debug=False, use_reloader=False)
