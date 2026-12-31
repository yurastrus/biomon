"""Build a PAM report DOCX locally, without the web page (read-only).

Usage:
    venv/Scripts/python -m scripts.preview_pam_report <institution_id> <start> <end> [boundary_ref|path.kml] [uk|en] [threshold] [min_detections] [verified] [compare] [blur]

Reads pam_db (and geodata for a boundary ref) through the .env URLs, writes the
DOCX into logs/. Admin view: every species, bats included.
"""
import os
import sys
import time
from datetime import date

from sqlalchemy import text

from app import create_app


def main():
    inst_id = int(sys.argv[1])
    start = date.fromisoformat(sys.argv[2])
    end = date.fromisoformat(sys.argv[3])
    boundary_arg = sys.argv[4] if len(sys.argv) > 4 else ''
    lang = sys.argv[5] if len(sys.argv) > 5 else 'uk'
    threshold = float(sys.argv[6]) if len(sys.argv) > 6 else 0.95
    min_det = int(sys.argv[7]) if len(sys.argv) > 7 else 5
    verified, compare, blur = (w in sys.argv[8:] for w in ('verified', 'compare', 'blur'))
    app = create_app()
    with app.app_context():
        from app.pam import report_kit as rk, report_pam
        from app.pam.utils import get_pam_engine
        boundary, name = None, None
        if boundary_arg.lower().endswith(('.kml', '.kmz')):
            with open(boundary_arg, 'rb') as fh:
                boundary, name = rk.parse_kml(fh.read()), os.path.basename(boundary_arg)
        elif boundary_arg:
            boundary, name = rk.load_boundary(app, boundary_arg)
        t0 = time.time()
        with get_pam_engine().connect() as conn:
            inst = conn.execute(text('SELECT code, name_uk FROM institutions WHERE id = :i'),
                                {'i': inst_id}).first()
            report = report_pam.collect(conn, inst_id, start, end, threshold=threshold,
                                        min_detections=min_det, verified_only=verified,
                                        compare=compare, exact_coords=not blur)
        print('collect: %.1fs' % (time.time() - t0), report['facts'])
        out = f"logs/pam_report_{inst.code}_{start}_{end}_{lang}{'_verified' if verified else ''}{'_compare' if compare else ''}.docx"
        tiles = rk.TileFetcher(os.path.join(app.instance_path, 'report_tiles'),
                               'biomon-report/1.0 (+https://biomon.app)')
        t1 = time.time()
        report_pam.write_docx(report, out, lang=lang, institution_name=inst.name_uk, start=start,
                              end=end, boundary=boundary, boundary_name=name, tiles=tiles,
                              threshold=threshold)
        print('docx: %.1fs ->' % (time.time() - t1), out)
        from app.pam import report_todo
        t2 = time.time()
        with get_pam_engine().connect() as conn:
            todo = report_todo.collect(conn, report, *report_pam._inst_condition(inst_id), start, end)
        todo_out = out.replace('pam_report_', 'pam_todo_')
        report_todo.write_docx(todo, todo_out, lang=lang, institution_name=inst.name_uk, start=start, end=end)
        print('to do: %.1fs ->' % (time.time() - t2), todo_out)


if __name__ == '__main__':
    main()
