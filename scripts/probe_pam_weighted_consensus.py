# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only probe: how would the CT weighted closing rule behave on PAM votes?

PAM verification is binary per segment (a BirdNET clip of ONE species):
1 = yes, 0 = no, 2 = don't know. Current rule (trigger update_segment_stats):
>= 2 yes/no votes and >= 2/3 one way closes the segment.

This script grades every yes/no vote against the other people of the segment
(per user x species, the same idea as camera_traps.consensus.grade_votes),
turns the record into a weight confirmed / (n + k), and simulates
"close when |weighted yes - weighted no| >= threshold and the side has a head
majority" against the current statuses. Nothing is written.

    venv/Scripts/python -m scripts.probe_pam_weighted_consensus
"""
import os
from collections import Counter, defaultdict

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))


def grade(by_seg):
    """{(user, species): [n, confirmed, n_yes, conf_yes, n_no, conf_no]}"""
    rec = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for (species, votes) in by_seg.values():
        if len(votes) < 2:
            continue
        for u, v in votes.items():
            others = [w for o, w in votes.items() if o != u]
            yes = sum(others)
            no = len(others) - yes
            if yes == no:
                continue
            truth = 1 if yes > no else 0
            r = rec[(u, species)]
            r[0] += 1
            r[1] += v == truth
            if v == 1:
                r[2] += 1
                r[3] += v == truth
            else:
                r[4] += 1
                r[5] += v == truth
    return rec


def simulate(by_seg, rec, k, threshold, ai=None, ai_factor=0.0):
    out = {}
    for seg, (species, votes) in by_seg.items():
        if not votes:
            out[seg] = None
            continue
        pts = {0: 0.0, 1: 0.0}
        heads = Counter(votes.values())
        for u, v in votes.items():
            n, c = rec.get((u, species), (0, 0))[:2]
            pts[v] += c / (n + k) if n else 0.0
        if ai is not None and ai_factor:
            pts[1] += ai_factor * (ai.get(seg) or 0.0)
        lead_side = 1 if pts[1] >= pts[0] else 0
        lead = abs(pts[1] - pts[0])
        if lead >= threshold - 1e-9 and heads[lead_side] * 2 > len(votes):
            out[seg] = lead_side
        else:
            out[seg] = None
    return out


def main():
    eng = create_engine(os.environ['PAM_DATABASE_URL'])
    with eng.connect() as conn:
        conn.execute(text('SET TRANSACTION READ ONLY'))
        print('== segments by status')
        for row in conn.execute(text(
                'SELECT status, COUNT(*) FROM segments GROUP BY 1 ORDER BY 2 DESC')):
            print('  ', *row)
        print('== votes by result')
        for row in conn.execute(text(
                'SELECT verification_result, COUNT(*), COUNT(DISTINCT user_id) '
                'FROM segment_verifications GROUP BY 1 ORDER BY 1')):
            print('  ', *row)

        rows = conn.execute(text("""
            SELECT sv.segment_id, s.species_id, s.status, s.confidence_level,
                   sv.user_id, sv.verification_result
            FROM segment_verifications sv JOIN segments s ON s.id = sv.segment_id
            WHERE sv.verification_result IN (0, 1)
        """)).fetchall()
        species_names = dict(conn.execute(text(
            'SELECT species_id, common_name_uk FROM species')).fetchall())

    by_seg, status, conf = {}, {}, {}
    for seg, sp, st, cl, u, v in rows:
        by_seg.setdefault(seg, (sp, {}))[1][u] = v
        status[seg] = st
        conf[seg] = float(cl) if cl is not None else None

    print('== yes/no voters per segment')
    dist = Counter(len(v) for _, v in by_seg.values())
    for n in sorted(dist):
        print(f'   {n} voters: {dist[n]}')

    disagree = sum(1 for _, v in by_seg.values() if len(set(v.values())) > 1)
    print(f'== segments with a split vote: {disagree} of '
          f'{sum(1 for _, v in by_seg.values() if len(v) > 1)} multi-voter')

    rec = grade(by_seg)
    per_user = defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0])
    for (u, _sp), r in rec.items():
        p = per_user[u]
        for i in range(6):
            p[i] += r[i]
        p[6] += 1
    raw_votes = Counter(u for _, v in by_seg.values() for u in v)
    print('== people (graded votes): user n_votes graded agree% yes:agree% no:agree% species')
    for u, p in sorted(per_user.items(), key=lambda kv: -kv[1][0]):
        pct = lambda a, b: f'{100 * a / b:5.1f}' if b else '   - '
        print(f'   {u:>5} {raw_votes[u]:>6} {p[0]:>6} {pct(p[1], p[0])} '
              f'{pct(p[3], p[2])} ({p[2]}) {pct(p[5], p[4])} ({p[4]}) {p[6]}')

    sp_graded = Counter()
    for (u, sp), r in rec.items():
        sp_graded[sp] += r[0]
    print('== top species by graded votes (species: graded votes, people)')
    sp_people = Counter(sp for (u, sp) in rec)
    for sp, n in sp_graded.most_common(15):
        print(f'   {species_names.get(sp, sp)}: {n}, {sp_people[sp]}')

    print('== BirdNET confidence vs consensus (completed, by 0.05 bin): bin n yes%')
    bins = defaultdict(lambda: [0, 0])
    for seg, (sp, votes) in by_seg.items():
        if status[seg] != 'completed' or conf[seg] is None:
            continue
        yes = sum(votes.values())
        b = round(int(conf[seg] * 20) / 20, 2)
        bins[b][0] += 1
        bins[b][1] += yes * 3 >= len(votes) * 2
    for b in sorted(bins):
        n, y = bins[b]
        print(f'   {b:.2f} {n:>6} {100 * y / n:5.1f}')

    def current(seg):
        sp, votes = by_seg[seg]
        n = len(votes)
        y = sum(votes.values())
        if n >= 2 and y * 3 >= n * 2:
            return 1
        if n >= 2 and y * 3 <= n:
            return 0
        return None

    cur = {seg: current(seg) for seg in by_seg}
    print('== simulation: k threshold ai | closed_now closed_new same flipped '
          'newly_closed reopened single_voter_closes')
    for k in (5, 10):
        for thr in (0.75, 0.99, 1.0, 1.25, 1.49, 1.5):
            for ai_f in (0.0, 0.5):
                sim = simulate(by_seg, rec, k, thr, conf, ai_f)
                same = sum(1 for s in by_seg if cur[s] is not None and sim[s] == cur[s])
                flip = sum(1 for s in by_seg if cur[s] is not None and sim[s] is not None
                           and sim[s] != cur[s])
                new = sum(1 for s in by_seg if cur[s] is None and sim[s] is not None)
                reop = sum(1 for s in by_seg if cur[s] is not None and sim[s] is None)
                single = sum(1 for s in by_seg if len(by_seg[s][1]) == 1 and sim[s] is not None)
                print(f'   k={k:<2} T={thr:<4} ai={ai_f} | '
                      f'{sum(v is not None for v in cur.values()):>6} '
                      f'{sum(v is not None for v in sim.values()):>6} {same:>6} '
                      f'{flip:>4} {new:>5} {reop:>6} {single:>5}')


if __name__ == '__main__':
    main()
