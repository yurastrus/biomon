"""Local UI harness: PAM audio verification page (/pam/verification/verify).

Made for the beginner guide screenshots (2026-12-07). SQLite main DB and faked
PAM endpoints: touches no real database. Serves on http://127.0.0.1:5085
(HARNESS_PORT overrides); open /__login first (fake admin, lands on the page).

One real segment is served for every request: set HARNESS_PAM_SAMPLE to a
folder with ``seg.png`` (spectrogram) and ``seg.flac`` (audio).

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
        institutions=[{'id': 1, 'name': 'ПЗ "Розточчя"' if lang_code == 'uk' else 'Roztochya Nature Reserve'}],
        max_queue_skips=50, classes=['Aves', 'Amphibia'], orders=['Passeriformes'],
        families=['Muscicapidae', 'Fringillidae', 'Paridae', 'Turdidae'])


def fake_segment(lang_code):
    return jsonify({
        'segment_id': 7, 'scientific_name': 'Erithacus rubecula',
        'species_display_name': SPECIES[lang_code][0],
        'location_name': 'PAM-05', 'recorded_date': '17.08.2026', 'recorded_time': '05:14:05',
        'rights_holder': None, 'audio_url': '/__audio',
    })


def fake_stats(lang_code):
    return jsonify({'user_stats': {'total_verifications': 37, 'positive_verifications': 29,
                                   'negative_verifications': 6, 'skipped_verifications': 0,
                                   'remaining_verifications': 412}})


def fake_submit(lang_code):
    print('SUBMIT', request.get_json(silent=True), flush=True)
    return jsonify({'success': True, 'token': 'x'})


def fake_spectrogram(lang_code, segment_id):
    return send_from_directory(SAMPLE, 'seg.png')


app.view_functions['pam.verification_interface'] = fake_page
app.view_functions['pam.api_next_verification_segment'] = fake_segment
app.view_functions['pam.api_verification_stats'] = fake_stats
app.view_functions['pam.api_verification_filter_options'] = lambda lang_code: jsonify({})
app.view_functions['pam.api_submit_verification'] = fake_submit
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
