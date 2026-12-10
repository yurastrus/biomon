# SPDX-License-Identifier: AGPL-3.0-only
"""Speed check for every GET request the /identify page makes (read-only).

Replays the page's requests as a real user over a matrix of filters (scope,
AI filter, sort order, review mode, the prefetch's exclude_obs_id), takes the
median of a few runs per case, and compares it with a saved baseline. Exits 1
when any case regressed, so it can run after a deploy or from cron.

Why a script and not a pytest: query plans depend on the data. The 2026-12-10
regression (AI "empty" filter, 0.2 s -> 11 s for institution 18) came from
Postgres estimating a 95k-row list at one row; SQLite in the test suite cannot
show that. This runs on the server against the real ct_db and only reads.

Usage (server, /var/www/biomon; dev works too but .env points at prod):
    venv/bin/python -m scripts.probe_identify_speed azazellj --save-baseline
    venv/bin/python -m scripts.probe_identify_speed azazellj          # compare
    venv/bin/python -m scripts.probe_identify_speed azazellj --runs 5 --factor 1.5

A case regresses when its median exceeds both baseline x --factor and
baseline + --slack-ms. Any case slower than --max-ms is reported even with no
baseline. Baselines live in logs/identify_speed_baseline_<user>.json.
"""
import argparse
import json
import pathlib
import statistics
import sys
import time
from urllib.parse import urlencode

from sqlalchemy import event

from app import create_app
from app.models import User

ROOT = pathlib.Path(__file__).resolve().parent.parent
PREFIX = '/uk/camera-traps'
SORTS = ('priority_random', 'random', 'date_desc', 'date_asc',
         'photo_count_desc', 'photo_count_asc')
GROUP_FILTERS = ('-1', 'not_empty', 'animals')


def build_cases(client, scopes, n_species):
    """(name, path) for every request the page makes, over the filter matrix."""
    cases = [('page /identify', f'{PREFIX}/identify')]
    for scope in scopes:
        sp = {'scope_institution_id': scope} if scope else {}
        tag = f'inst={scope}' if scope else 'all'
        cases.append((f'ai-species {tag}', f'{PREFIX}/api/identify/ai-species?{urlencode(sp)}'))
        # Real species ids from the page's own list: the most frequent first.
        r = client.get(f'{PREFIX}/api/identify/ai-species?{urlencode(sp)}')
        items = (r.get_json() or {}).get('items', []) if r.status_code == 200 else []
        species = [str(i['id']) for i in items if int(i['id']) > 0][:n_species]
        for ai in ('',) + GROUP_FILTERS + tuple(species):
            ap = dict(sp, **({'ai_species_id': ai} if ai else {}))
            atag = f'{tag} ai={ai or "-"}'
            cases.append((f'stats {atag}', f'{PREFIX}/api/identification-stats?{urlencode(ap)}'))
            for sort in SORTS:
                cases.append((f'next {atag} {sort}',
                              f'{PREFIX}/api/next-observation-for-identification?'
                              f'{urlencode(dict(ap, sort_by=sort))}'))
            # The prefetch: same filters, "anything but the series on screen".
            cases.append((f'next {atag} prefetch',
                          f'{PREFIX}/api/next-observation-for-identification?'
                          f'{urlencode(dict(ap, sort_by="priority_random", exclude_obs_id=1))}'))
    return cases


def review_cases(scopes):
    cases = [('review-filters', f'{PREFIX}/api/review-filters')]
    for scope in scopes:
        sp = {'scope_institution_id': scope} if scope else {}
        tag = f'inst={scope}' if scope else 'all'
        cases.append((f'review next {tag}',
                      f'{PREFIX}/api/next-observation-for-identification?'
                      f'{urlencode(dict(sp, review="true"))}'))
        cases.append((f'review stats {tag}',
                      f'{PREFIX}/api/identification-stats?{urlencode(dict(sp, activity_only=1))}'))
    return cases


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('username')
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--species', type=int, default=3, help='AI species per scope (most frequent)')
    ap.add_argument('--scope', type=int, action='append',
                    help='institution id; default: none + every institution of the user')
    ap.add_argument('--factor', type=float, default=2.0)
    ap.add_argument('--slack-ms', type=float, default=300)
    ap.add_argument('--max-ms', type=float, default=3000)
    ap.add_argument('--save-baseline', action='store_true')
    ap.add_argument('--baseline', type=pathlib.Path)
    ap.add_argument('--only', help='run only cases whose name contains this text')
    args = ap.parse_args()

    baseline_path = args.baseline or ROOT / 'logs' / f'identify_speed_baseline_{args.username}.json'
    app = create_app()
    with app.app_context():
        user = User.query.filter_by(username=args.username).first()
        if user is None:
            sys.exit(f'no user {args.username}')
        from app.camera_traps.database import get_ct_engine
        engine = get_ct_engine()
        sql = []

        @event.listens_for(engine, 'before_cursor_execute')
        def _before(conn, cursor, statement, params, context, executemany):
            context._t0 = time.perf_counter()

        @event.listens_for(engine, 'after_cursor_execute')
        def _after(conn, cursor, statement, params, context, executemany):
            sql.append((time.perf_counter() - context._t0, ' '.join(statement.split())[:100]))

        client = app.test_client()
        with client.session_transaction() as s:
            s['_user_id'] = str(user.id)
            s['_fresh'] = True

        if args.scope:
            scopes = args.scope
        else:
            inst_ids = sorted(user.allowed_institution_ids('ct'))
            scopes = [None] + inst_ids

        cases = build_cases(client, scopes, args.species) + review_cases(scopes)
        if args.only:
            cases = [c for c in cases if args.only in c[0]]

        base = json.loads(baseline_path.read_text()) if baseline_path.exists() else {}
        results, bad = {}, []
        print(f'{len(cases)} cases x {args.runs} runs as {args.username} (scopes {scopes})')
        for name, path in cases:
            times, status, worst = [], None, (0, '')
            for _ in range(args.runs):
                sql.clear()
                t0 = time.perf_counter()
                r = client.get(path)
                times.append((time.perf_counter() - t0) * 1000)
                status = r.status_code
                if sql:
                    worst = max(worst, max(sql))
            med = statistics.median(times)
            results[name] = {'ms': round(med, 1), 'status': status, 'path': path}
            was = base.get(name, {}).get('ms')
            flag = ''
            if status >= 500:
                flag = f'HTTP {status}'
            elif was is not None and med > max(was * args.factor, was + args.slack_ms):
                flag = f'REGRESSION (was {was:.0f} ms)'
            elif med > args.max_ms:
                flag = f'SLOW (> {args.max_ms:.0f} ms)'
            if flag:
                bad.append((name, med, flag, worst))
            print(f'{med:8.0f} ms  {status}  {name:45s} {flag}')

        if bad:
            print(f'\n{len(bad)} problem case(s):')
            for name, med, flag, (dt, stmt) in bad:
                print(f'  {name}: {med:.0f} ms {flag}\n      slowest SQL {dt*1000:.0f} ms: {stmt}')
        if args.save_baseline:
            baseline_path.parent.mkdir(exist_ok=True)
            baseline_path.write_text(json.dumps(results, indent=1, ensure_ascii=False))
            print(f'\nbaseline saved: {baseline_path}')
        elif not base:
            print('\nno baseline yet: run with --save-baseline')
        sys.exit(1 if bad and not args.save_baseline else 0)


if __name__ == '__main__':
    main()
