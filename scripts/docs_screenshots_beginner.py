"""Screenshots for the three beginner guides (2026-12-07).

    venv/Scripts/python -m scripts.docs_screenshots_beginner register OUT_DIR
    venv/Scripts/python -m scripts.docs_screenshots_beginner identify OUT_DIR   # harness on :5079
    venv/Scripts/python -m scripts.docs_screenshots_beginner pam OUT_DIR        # harness on :5085

``register`` reads the public https://biomon.app register/login pages and only
types example data into the form, it never submits. ``identify`` needs
``scripts/identify_hotkeys_ui_harness.py`` running with HARNESS_AI_BOXES set;
``pam`` needs ``scripts/pam_verify_ui_harness.py``. Writes ``<name>_<lang>.png``.
"""
import json
import sys
import time

from scripts.docs_screenshots import Browser

FAKE = {
    'uk': dict(first='Олена', last='Приклад', email='olena@example.com', user='olena.pryklad',
               note='Студентка-біологиня, 3 роки визначаю ссавців на фото з фотопасток '
                    'у Карпатах, проходила курс з акустичного обліку птахів.'),
    'en': dict(first='Olena', last='Example', email='olena@example.com', user='olena.example',
               note='Biology student, 3 years identifying mammals on camera-trap photos '
                    'in the Carpathians, took a course on acoustic bird surveys.'),
}


def _fill(b, sel, value):
    b.eval(f"""(() => {{ const e = document.querySelector({json.dumps(sel)});
        e.value = {json.dumps(value)}; e.dispatchEvent(new Event('input', {{bubbles: true}})); }})()""")


def register(out):
    b = Browser(1280, 900)
    try:
        for lang in ('uk', 'en'):
            f = FAKE[lang]
            b.goto(f'https://biomon.app/{lang}/register')
            b.shot(f'{out}/register-header_{lang}.png', 'header', pad=0)
            _fill(b, '#first_name', f['first'])
            _fill(b, '#last_name', f['last'])
            _fill(b, '#email', f['email'])
            _fill(b, '#username', f['user'])
            _fill(b, '#password', 'xxxxxxxxxx1')
            _fill(b, '#confirm_password', 'xxxxxxxxxx1')
            for cid in ('wants_ct', 'wants_pam', 'consent'):
                b.eval(f"document.getElementById('{cid}').checked = true")
            _fill(b, '#motivation', f['note'])
            b.shot_range(f'{out}/register-personal_{lang}.png', '#first_name', '#confirm_password')
            b.shot(f'{out}/register-modules_{lang}.png', 'form fieldset', pad=6)
            # Institutions: open the Roztochia group and tick one reserve as an example.
            b.eval("""(() => { const d = [...document.querySelectorAll('#institutions details')]
                .find(x => /RSNR/.test(x.textContent)); d.open = true;
                const c = [...d.querySelectorAll('input')].find(i => /RSNR/.test(i.parentNode.textContent));
                c.click(); })()""")
            b.shot(f'{out}/register-institutions_{lang}.png', 'form fieldset:nth-of-type(2)', pad=6)
            b.shot_range(f'{out}/register-motivation_{lang}.png', '#motivation', 'form button, form input[type=submit]',
                         label_above=True)
            b.goto(f'https://biomon.app/{lang}/login')
            b.shot(f'{out}/login_{lang}.png', 'main', pad=0)
    finally:
        b.close()


BADGE_JS = """window.__badge = (sel, n, dx = 0, dy = 0) => {
    const e = document.querySelector(sel); if (!e) return 'missing ' + sel;
    const r = e.getBoundingClientRect();
    const d = document.createElement('div'); d.className = '__badge'; d.textContent = n;
    Object.assign(d.style, {position: 'absolute', left: (r.left + scrollX - 14 + dx) + 'px',
        top: (r.top + scrollY - 14 + dy) + 'px', width: '28px', height: '28px', borderRadius: '50%',
        background: '#d62728', color: '#fff', font: 'bold 16px/28px Arial', textAlign: 'center',
        boxShadow: '0 0 0 2px #fff', zIndex: 99999});
    document.body.appendChild(d); return 'ok'; };
window.__clearBadges = () => document.querySelectorAll('.__badge').forEach(e => e.remove());"""


def _region(b, path, top_sel, bottom_sel, pad=10, left_sel=None, right_sel=None):
    r = b.eval(f"""(() => {{ const q = s => document.querySelector(s).getBoundingClientRect();
        const t = q({json.dumps(top_sel)}), z = q({json.dumps(bottom_sel)});
        const l = {json.dumps(left_sel)} ? q({json.dumps(left_sel)}).left : Math.min(t.left, z.left);
        const rr = {json.dumps(right_sel)} ? q({json.dumps(right_sel)}).right : Math.max(t.right, z.right);
        return [l + scrollX, t.top + scrollY, rr - l, z.bottom - t.top]; }})()""")
    x, y, w, h = r
    import base64
    data = b.cmd('Page.captureScreenshot', format='png', captureBeyondViewport=True,
                 clip={'x': max(0, x - pad), 'y': max(0, y - pad), 'width': w + 2 * pad,
                       'height': h + 2 * pad, 'scale': 1})['data']
    with open(path, 'wb') as fh:
        fh.write(base64.b64decode(data))
    print('saved', path)


def identify(out, base='http://127.0.0.1:5079'):
    b = Browser(1400, 1000)
    try:
        b.goto(base + '/__login', 3)
        for lang in ('uk', 'en'):
            b.eval("localStorage.removeItem('ct-ai-boxes')")
            b.goto(f'{base}/{lang}/camera-traps/identify', 4)
            b.eval(BADGE_JS)
            # Harness location name -> neutral code.
            b.eval("(() => { const e = document.getElementById('photo-info'); "
                   "e.innerHTML = e.innerHTML.replace(/Харнес/g, 'CT-17'); })()")
            for sel, n, dx, dy in [('.scope-filter-bar .select2-container', 1, 0, 0), ('#photo-display', 2, 30, 30),
                                   ('#next-btn', 3, 0, 0), ('#autoplay-controls', 4, 0, 0),
                                   ('#ai-prediction-badge', 5, 0, 0), ('#species-search', 6, 0, 0),
                                   ('.quantity-panel', 7, 0, 0), ('#submit-btn', 8, 0, 0),
                                   ('.tags-label', 9, 0, 0)]:
                print(b.eval(f"__badge({json.dumps(sel)}, {n}, {dx}, {dy})"))
            _region(b, f'{out}/identify-overview_{lang}.png', '.scope-filter-bar', '#comment-counter',
                    pad=16, left_sel='.scope-filter-bar', right_sel='.right-column')
            b.eval('__clearBadges()')
            _region(b, f'{out}/identify-panel_{lang}.png', '.action-buttons-container',
                    '.species-selection-panel', pad=8)
            # Several species: keep roe deer, add wild boar.
            b.eval("document.getElementById('add-species-btn').click()")
            time.sleep(0.5)
            b.eval("document.querySelector('input[name=species][value=\"3\"]').click()")
            time.sleep(0.3)
            _region(b, f'{out}/identify-multi_{lang}.png', '.action-buttons-container',
                    '.species-selection-panel', pad=8)
            # AI boxes on.
            b.eval("(() => { const c = document.getElementById('ai-boxes-toggle-input'); "
                   "if (!c.checked) c.click(); })()")
            time.sleep(1)
            _region(b, f'{out}/identify-aiboxes_{lang}.png', '#photo-display', '#autoplay-controls', pad=8)
            b.eval("document.getElementById('hotkeys-help').open = true")
            time.sleep(0.3)
            b.shot(f'{out}/identify-hotkeys_{lang}.png', '#hotkeys-help', pad=6)
    finally:
        b.close()


def pam(out, base='http://127.0.0.1:5085'):
    b = Browser(1400, 1000)
    try:
        b.goto(base + '/__login', 3)
        for lang in ('uk', 'en'):
            b.goto(f'{base}/{lang}/pam/verification/verify', 4)
            if not b.eval("$('.right-panel').is(':visible')"):
                b.eval("document.getElementById('load-segment-btn').click()")
                time.sleep(3)
            b.eval(BADGE_JS)
            for sel, n, dx, dy in [('.filters-panel', 1, 0, 0), ('#load-segment-btn', 2, 0, 0),
                                   ('.segment-info', 3, 0, 0), ('#spectrogram-image', 4, 0, 0),
                                   ('#audio-player', 5, 0, 0), ('.verification-current-species', 6, 0, 0),
                                   ('.verification-buttons', 7, 0, 0), ('#user-stats', 8, 0, 0)]:
                print(b.eval(f"__badge({json.dumps(sel)}, {n}, {dx}, {dy})"))
            _region(b, f'{out}/pam-verify-overview_{lang}.png', '.verification-layout', '.verification-layout', pad=18)
            b.eval('__clearBadges()')
            _region(b, f'{out}/pam-verify-buttons_{lang}.png', '.verification-current-species',
                    '#user-stats', pad=10)
    finally:
        b.close()


if __name__ == '__main__':
    fn = {'register': register, 'identify': identify, 'pam': pam}[sys.argv[1]]
    fn(sys.argv[2], *sys.argv[3:4])
