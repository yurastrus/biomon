"""Build a Camtrap DP package locally, without the web page (read-only).

Usage:
    venv/Scripts/python -m scripts.preview_camtrap_dp <institution_id|all> <start> <end> [export_mode] [filter_type]

Reads ct_db through the .env URLs (which point at PROD: nothing is written),
writes the zip into logs/ and prints row counts and timings. Validate it with
frictionless (`frictionless validate <unzipped>/datapackage.json`).
"""
import os
import sys
import time

from app import create_app


def main():
    inst_arg, start, end = sys.argv[1], sys.argv[2], sys.argv[3]
    export_mode = sys.argv[4] if len(sys.argv) > 4 else 'consensus'
    filter_type = sys.argv[5] if len(sys.argv) > 5 else 'all'
    app = create_app()
    with app.app_context():
        from app.camera_traps.camtrap_dp import fetch_and_build
        from app.models import Institution
        inst_ids, institutions, code = None, [], 'all'
        if inst_arg != 'all':
            inst = Institution.query.get(int(inst_arg))
            inst_ids = [inst.id]
            institutions = [{'name': inst.name_en or inst.name_uk, 'code': inst.code}]
            code = inst.code or str(inst.id)
        filters = {'start_date': start, 'end_date': end, 'institution_ids': inst_ids,
                   'export_mode': export_mode, 'filter_type': filter_type,
                   'institution_code': code, 'qc_exclude': []}
        meta = {'institutions': institutions, 'contact_name': 'Preview script',
                'site_url': 'https://biomon.app'}
        os.makedirs('logs', exist_ok=True)
        path = f'logs/camtrap-dp_{code}_{start}_{end}_{export_mode}.zip'
        t0 = time.time()
        with open(path, 'wb') as out:
            counts = fetch_and_build(
                out, filters, meta,
                lambda pid: f'https://biomon.app/uk/camera-traps/photo-file/{pid}/raw')
        print('%.1fs' % (time.time() - t0), counts, '->', path,
              '%.1f MB' % (os.path.getsize(path) / 1e6))


if __name__ == '__main__':
    main()
