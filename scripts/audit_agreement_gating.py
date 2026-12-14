# SPDX-License-Identifier: AGPL-3.0-only
"""What a person sees before signing: every parameter-free GET page, read only.

For each GET route whose only URL argument is ``lang_code`` the page is fetched
anonymously and as the given user. Prints the routes the user can open (200)
that an anonymous visitor cannot: these are the role- or login-gated pages to
review. Unsafe-looking endpoints (logout, delete, run, ...) are skipped.

    venv/bin/python -m scripts.audit_agreement_gating 111
"""
import sys

SKIP_WORDS = ('logout', 'delete', 'remove', 'cleanup', 'purge', 'run', 'start', 'reset',
              'download', 'export', 'stream', 'raw', 'thumb', 'static', 'media', 'confirm',
              'unsubscribe', 'csp', 'callback', 'oauth', 'tiles', 'proxy')


def main(user_id):
    from app import create_app
    app = create_app()
    rules = []
    for rule in app.url_map.iter_rules():
        if 'GET' not in rule.methods or set(rule.arguments) - {'lang_code'}:
            continue
        if any(w in rule.endpoint.lower() or w in rule.rule.lower() for w in SKIP_WORDS):
            continue
        rules.append(rule)

    def fetch(uid):
        out = {}
        client = app.test_client()
        if uid:
            with client.session_transaction(base_url='https://localhost') as sess:
                sess['_user_id'] = str(uid)
                sess['_fresh'] = True
        for rule in sorted(rules, key=lambda r: r.rule):
            url = rule.rule.replace('<lang_code>', 'uk')
            try:
                resp = client.get(url, base_url='https://localhost')
                out[rule.endpoint] = (url, resp.status_code)
            except Exception as e:  # noqa: BLE001
                out[rule.endpoint] = (url, f'ERR {type(e).__name__}')
        return out

    anon = fetch(None)
    user = fetch(user_id)
    print(f'{len(rules)} routes')
    for ep in sorted(user):
        url, st = user[ep]
        if st == 200 and anon.get(ep, (None, None))[1] != 200:
            print(f'OPEN  {anon[ep][1]!s:>4} -> 200  {url}  [{ep}]')


if __name__ == '__main__':
    main(int(sys.argv[1]))
