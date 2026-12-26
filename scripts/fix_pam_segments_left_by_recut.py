# SPDX-License-Identifier: AGPL-3.0-only
"""The 21 pending PAM clips that recut_pam_segments_from_archive left alone (one-off, 2026-12-26).

    python -m scripts.fix_pam_segments_left_by_recut cut F:/1_Acoustic_recordings OUT    # reads the DB
    venv/bin/python -m scripts.fix_pam_segments_left_by_recut apply OUT [--apply]        # on the server

RELINK: the clip holds another detection of the same species in the same recording than the one it
was linked to; it gets the detection whose sound it holds (checked against the audio), then the new clip.
RECUT: cut again at the linked detection. Votes stay as they are.
"""
import os
import shutil
import sys

from sqlalchemy import text

from app import create_app
from app.pam import audio_cut
from app.pam.utils import get_pam_engine
from scripts.recut_pam_segments_from_archive import compare, readable, stem

# segment id: (linked detection, the detection it really holds)
RELINK = {4713: (779366, 779369), 4738: (1404444, 1404510), 4792: (1828747, 1828768), 4825: (1200749, 1200756),
          4883: (4682998, 4682999), 4925: (1463556, 1463557), 4932: (1516665, 1516666), 5017: (1305010, 1305012),
          5421: (1813325, 1813326), 5426: (1845909, 1845916), 5467: (1941330, 1941353), 5843: (4919235, 4919242)}
RECUT = {5456: 'sound from 210 s, where no detection of the species exists',
         29066: 'cut 3.5 s late', 29142: 'cut 3.5 s late', 32515: 'correlation 0.991',
         20742: 'damaged', 20709: 'damaged', 20708: 'damaged', 21269: 'damaged', 20743: 'damaged'}
BACKUP = '/home/yura/backups/manual/pam_segments_left_by_recut_20261226'

SEGMENT = text("""
    SELECT s.id, s.file_path, s.status, s.window_start_s, s.detection_id, s.recording_id, s.species_id,
           s.confidence_level, s.start_s AS seg_start, r.filename,
           t.detection_id AS target, t.start_s, t.confidence
    FROM segments s JOIN recordings r USING (recording_id)
    JOIN detections t ON t.detection_id = :target AND t.recording_id = s.recording_id AND t.species_id = s.species_id
    WHERE s.id = :i""")


def segments(conn):
    for sid in [*RELINK, *RECUT]:
        target = RELINK[sid][1] if sid in RELINK else conn.execute(
            text('SELECT detection_id FROM segments WHERE id = :i'), {'i': sid}).scalar()
        row = conn.execute(SEGMENT, {'i': sid, 'target': target}).one()
        assert row.status == 'pending' and row.window_start_s is None, sid
        if sid in RELINK:
            assert row.detection_id == RELINK[sid][0], sid
            assert abs(row.confidence - row.confidence_level) < 0.001, sid
        yield row


def cut(engine, archive, out):
    with engine.connect() as c:
        c.exec_driver_sql('SET TRANSACTION READ ONLY')
        rows = list(segments(c))
    need, found = {stem(r.filename.replace('\\', '/')) for r in rows}, {}
    for folder, _dirs, files in os.walk(archive):
        for f in files:
            if stem(f) in need and f.lower().endswith(('.wav', '.flac')):
                found.setdefault(stem(f), os.path.join(folder, f))
    for r in rows:
        begin, seconds, window = audio_cut.clip_window(r.start_s)
        audio_cut.cut_flac(found[stem(r.filename.replace('\\', '/'))], begin, seconds, os.path.join(out, f'{r.id}.flac'))
        print('cut', r.id, 'detection at', r.start_s, 'window', window)


def apply_all(engine, out, apply):
    with engine.connect() as c:
        rows = list(segments(c))
    for r in rows:
        new = os.path.join(out, f'{r.id}.flac')
        window = audio_cut.clip_window(r.start_s)[2]
        same = compare(r.file_path, new, window)
        ok = readable(new) and (same in ('exact', 'close') if r.id in RELINK else
                                (same == 'unreadable old') == (RECUT[r.id] == 'damaged'))
        print(r.id, 'relink %s -> %s' % (r.detection_id, r.target) if r.id in RELINK else RECUT[r.id],
              '| start', r.seg_start, '->', r.start_s, '| audio:', same or 'differs', '|', 'ok' if ok else 'SKIPPED')
        if not (ok and apply):
            continue
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(r.file_path, os.path.join(BACKUP, f'{r.id}__{os.path.basename(r.file_path)}'))
        tmp = r.file_path + '.part'
        shutil.copyfile(new, tmp)
        with engine.begin() as c:                          # the row and the file change together
            done = c.execute(text(
                "UPDATE segments SET detection_id = :t, start_s = :s, window_start_s = :w WHERE id = :i "
                "AND status = 'pending' AND window_start_s IS NULL AND detection_id = :old"),
                {'t': r.target, 's': r.start_s, 'w': window, 'i': r.id, 'old': r.detection_id}).rowcount
            assert done == 1, r.id
            os.replace(tmp, r.file_path)
        png = os.path.splitext(r.file_path)[0] + '.png'
        if os.path.exists(png):
            os.remove(png)
        print('  done')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--apply']
    with create_app().app_context():
        if args[0] == 'cut':
            os.makedirs(args[2], exist_ok=True)
            cut(get_pam_engine(), args[1], args[2])
        else:
            apply_all(get_pam_engine(), args[1], '--apply' in sys.argv)
