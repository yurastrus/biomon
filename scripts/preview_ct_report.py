"""Build a camera-trap report DOCX locally, without the web page (read-only).

Usage:
    venv/Scripts/python -m scripts.preview_ct_report <institution_id> <start> <end> [boundary_ref|path.kml|-] [uk|en] [single|multi|first year]

Reads ct_db (and geodata for a boundary ref) through the .env URLs, writes the
DOCX into logs/. Nothing is written to any database.
"""
import os
import sys
import time
from datetime import date

from app import create_app


def main():
    inst_id = int(sys.argv[1])
    start = date.fromisoformat(sys.argv[2])
    end = date.fromisoformat(sys.argv[3])
    boundary_arg = sys.argv[4].replace('-', '') if len(sys.argv) > 4 and sys.argv[4] == '-' else ''.join(sys.argv[4:5])
    lang = sys.argv[5] if len(sys.argv) > 5 else 'uk'
    mode = sys.argv[6] if len(sys.argv) > 6 else 'multi'
    app = create_app()
    with app.app_context():
        from app.camera_traps import report_ct, report_kit as rk, report_todo
        from app.camera_traps.database import get_ct_engine
        from app.camera_traps.routes import DOMESTIC_SPECIES_IDS
        from app.models import Institution
        inst = Institution.query.get(inst_id)
        boundary, name = None, None
        if boundary_arg.lower().endswith(('.kml', '.kmz')):
            with open(boundary_arg, 'rb') as fh:
                boundary, name = rk.parse_kml(fh.read()), os.path.basename(boundary_arg)
        elif boundary_arg:
            print('geodata available:', rk.geodata_available(app))
            boundary, name = rk.load_boundary(app, boundary_arg)
        t0 = time.time()
        with get_ct_engine().connect() as conn:
            report = report_ct.collect(conn, inst_id, start, end,
                                       exclude_species_ids=DOMESTIC_SPECIES_IDS)
            print('collect: %.1fs' % (time.time() - t0), report['facts'])
            comparison = None
            if mode != 'single':
                t0 = time.time()
                comparison = report_ct.collect_comparison(
                    conn, inst_id, start, end, report, exclude_species_ids=DOMESTIC_SPECIES_IDS,
                    first_year=int(mode) if mode.isdigit() else None)
                print('comparison: %.1fs' % (time.time() - t0), 'yes' if comparison else 'nothing to compare')
            t0 = time.time()
            report_ct.collect_not_found(conn, report, comparison, DOMESTIC_SPECIES_IDS)
            print('species not found: %.1fs, %d' % (time.time() - t0, len(report['not_found'])))
        os.makedirs('logs', exist_ok=True)
        out = f"logs/ct_report_{inst.code}_{start}_{end}_{'multiyear' if comparison else 'single'}_{lang}.docx"
        tiles = rk.TileFetcher(os.path.join(app.instance_path, 'report_tiles'),
                               'biomon-report/1.0 (+https://biomon.app)')
        t1 = time.time()
        report_ct.write_docx(report, out, lang=lang, institution_name=inst.name_uk,
                             start=start, end=end, boundary=boundary, boundary_name=name,
                             tiles=tiles, comparison=comparison, compare_requested=mode != 'single')
        print('docx: %.1fs, tiles failed: %s ->' % (time.time() - t1, tiles.failed), out)
        todo = f"logs/ct_todo_{inst.code}_{start}_{end}_{'multiyear' if comparison else 'single'}_{lang}.docx"
        report_todo.write_docx(report, todo, lang=lang, institution_name=inst.name_uk, start=start, end=end,
                               boundary=boundary, comparison=comparison)
        print('to do ->', todo)


if __name__ == '__main__':
    main()
