"""Guard against the empty select2 chip on multi-select filters.

A blank ``{id: '', text: ''}`` option rebuilt into a ``<select multiple>``
via ``select2({data: ...})`` stays selected; once the user picks a real
value it shows as an empty, closable chip (seen on /pam/overview,
"Біотопи" and "Локації"). The blank option may only be added when the
element is not multiple.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'app'
BLANK_OPTION = re.compile(r"\{\s*id:\s*(''|\"\")\s*,\s*text:\s*(''|\"\")\s*\}")


def test_blank_select2_option_is_guarded_by_multiple_check():
    offenders = []
    for path in list(ROOT.rglob('*.html')) + list(ROOT.rglob('*.js')):
        for lineno, line in enumerate(path.read_text(encoding='utf-8', errors='ignore').splitlines(), 1):
            if BLANK_OPTION.search(line) and "prop('multiple')" not in line:
                offenders.append(f'{path.relative_to(ROOT)}:{lineno}')
    assert not offenders, 'blank select2 option without a multiple guard: ' + ', '.join(offenders)


def test_pam_overview_skips_blank_option_for_multi_selects():
    html = (ROOT / 'pam' / 'templates' / 'pam_overview.html').read_text(encoding='utf-8')
    assert "el.prop('multiple') ? [] : [{ id: '', text: '' }]" in html


def test_multi_select_rebuilders_add_no_blank_option():
    """The institution scope (pam_overview, pam_species_detailed) and the
    biotope/location rebuild in pam_species_detailed fill multi-selects only."""
    scope = (ROOT / 'pam' / 'static' / 'js' / 'dashboard_scope.js').read_text(encoding='utf-8')
    detailed = (ROOT / 'pam' / 'templates' / 'pam_species_detailed.html').read_text(encoding='utf-8')
    assert "new Option('', '')" not in scope
    assert "new Option('', ''" not in detailed
