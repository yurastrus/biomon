# SPDX-License-Identifier: AGPL-3.0-only
"""Recut server-made PAM clips so that 3 s come before the detection (2026-12-26).

Clips cut on the server until 2026-12-26 began with the detection, clips cut by hand are mostly
the bare 3 s. Every one becomes 3 s + detection + 3 s (less at the edges of the recording). Two steps:

  1. On the machine with the archive (reads the DB, writes only OUT):
       python -m scripts.recut_pam_segments_from_archive cut F:/1_Acoustic_recordings OUT
     writes OUT/<segment id>.flac and OUT/plan.csv (id, window_start_s).
  2. On the server, after copying OUT there:
       venv/bin/python -m scripts.recut_pam_segments_from_archive apply OUT            # dry run
       venv/bin/python -m scripts.recut_pam_segments_from_archive apply OUT --apply
     A clip is replaced only if it is still pending without a stored window and its audio is
     the same as in the new clip from the detection on (`same_audio`).
"""
import csv
import os
import shutil
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile as sf
from sqlalchemy import text

from app import create_app
from app.pam import audio_cut
from app.pam.utils import get_pam_engine

WANTED = """
    SELECT s.id, s.file_path, s.window_start_s, d.start_s, r.filename, s.location_name
    FROM segments s JOIN detections d USING (detection_id)
    JOIN recordings r ON r.recording_id = s.recording_id
    WHERE s.status = 'pending' AND s.window_start_s IS NULL
    ORDER BY r.filename, s.id
"""


def stem(name):
    return os.path.splitext(os.path.basename(name))[0].lower()


def cut(engine, archive, out):
    with engine.connect() as c:
        c.exec_driver_sql('SET TRANSACTION READ ONLY')
        rows = c.execute(text(WANTED)).fetchall()
    need, found = {stem(r.filename) for r in rows}, {}
    for folder, _dirs, files in os.walk(archive):
        for f in files:
            if stem(f) in need and f.lower().endswith(('.wav', '.flac')):
                found.setdefault(stem(f), []).append(os.path.join(folder, f))
    stats, plan = Counter(), []

    def one(r):
        paths = found.get(stem(r.filename))
        if not paths:
            return r, None, 'no original'
        begin, seconds, window = audio_cut.clip_window(r.start_s)
        dest = os.path.join(out, f'{r.id}.flac')
        try:
            if not os.path.exists(dest):                   # a second run continues the first
                audio_cut.cut_flac(paths[0], begin, seconds, dest)
            return r, window, 'cut'
        except Exception as exc:
            return r, None, f'failed: {type(exc).__name__}'

    with ThreadPoolExecutor(6) as pool:
        for n, (r, window, what) in enumerate(pool.map(one, rows), 1):
            stats[what] += 1
            if window is not None:
                plan.append((r.id, window))
            elif what == 'no original':
                stats[f'  no original: {r.location_name}'] += 1
            if n % 4000 == 0:
                print(n, 'of', len(rows), flush=True)
    with open(os.path.join(out, 'plan.csv'), 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows([('id', 'window_start_s'), *plan])
    print(dict(stats), 'of', len(rows))


MIN_CORRELATION = 0.999


def same_audio(old, new, window):
    """'exact', 'close' or '' (different). The old clip begins with the detection, so it must equal
    the new one from there on. Clips decoded by a browser may differ by rounding, or hold one
    channel of two: 'close' = no lag and correlation over MIN_CORRELATION."""
    a, ra = sf.read(old, dtype='int16', always_2d=True)
    b, rb = sf.read(new, dtype='int16', always_2d=True)
    b = b[int(round(window * rb)):]
    n = min(len(a), len(b))
    # At least 2 s in common, except for a detection cut short by the end of the recording.
    if ra != rb or n == 0 or (n < 2 * ra and n < len(a)):
        return ''
    a, b = a[:n], b[:n]
    if a.shape == b.shape and np.array_equal(a, b):
        return 'exact'
    x = a.mean(axis=1, dtype='float64')
    x -= x.mean()
    for y in [b.mean(axis=1, dtype='float64'), *b.T.astype('float64')]:
        y = y - y.mean()
        norm = np.sqrt((x @ x) * (y @ y))
        if norm > 0 and x @ y / norm > MIN_CORRELATION:
            return 'close'
    return ''


def readable(path):
    try:
        sf.read(path, dtype='int16')
        return True
    except sf.LibsndfileError:
        return False


def compare(old, new, window):
    try:
        return same_audio(old, new, window)
    except sf.LibsndfileError:
        return 'unreadable old' if readable(new) else 'unreadable new'


def replace(engine, out, apply, spectrogram_of):
    with open(os.path.join(out, 'plan.csv'), encoding='utf-8') as f:
        plan = {int(r['id']): float(r['window_start_s']) for r in csv.DictReader(f)}
    with engine.connect() as c:
        rows = {r.id: r for r in c.execute(text(WANTED))}
    stats = Counter()
    for sid, window in plan.items():
        r, new = rows.get(sid), os.path.join(out, f'{sid}.flac')
        if r is None:
            stats['no longer pending or already recut'] += 1
        elif not (os.path.exists(r.file_path) and os.path.exists(new)):
            stats['file missing'] += 1
        elif (same := compare(r.file_path, new, window)).startswith('unreadable'):
            stats[f'{same}, kept'] += 1
            print(same, sid, r.file_path)
        elif not same:
            stats['audio differs, kept'] += 1
            print('differs', sid, r.file_path)
        elif not apply:
            stats[f'would replace ({same})'] += 1
        else:
            tmp = r.file_path + '.part'
            shutil.copyfile(new, tmp)
            with engine.begin() as c:                      # the row and the file change together
                done = c.execute(text("UPDATE segments SET window_start_s = :w WHERE id = :i AND status = 'pending' "
                                      "AND window_start_s IS NULL"), {'w': window, 'i': sid}).rowcount
                if done:
                    os.replace(tmp, r.file_path)
            if not done:
                os.remove(tmp)
                stats['no longer pending or already recut'] += 1
                continue
            png = spectrogram_of(r.file_path)
            if os.path.exists(png):                        # the cached picture of the old clip
                os.remove(png)
                stats['spectrograms dropped'] += 1
            stats['replaced'] += 1
    print(dict(stats), 'of', len(plan))


def main():
    mode, args = sys.argv[1], [a for a in sys.argv[2:] if a != '--apply']
    app = create_app()
    with app.app_context():
        if mode == 'cut':
            os.makedirs(args[1], exist_ok=True)
            cut(get_pam_engine(), args[0], args[1])
        elif mode == 'apply':
            replace(get_pam_engine(), args[0], '--apply' in sys.argv,
                    lambda p: os.path.splitext(p)[0] + '.png')
        else:
            sys.exit(__doc__)


if __name__ == '__main__':
    main()
