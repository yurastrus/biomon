"""Frames of one series must come out the same size.

browser-image-compression with a `maxSizeMB` cap shrinks width and height by
5 % per retry until the file fits, so detailed frames of one camera ended up
960, 866 or 822 px wide and the /identify autoplay jumped. The uploaders now
compress with a fixed quality and no byte cap, and #photo-display fills its
column so already-stored mixed sizes render identically.
"""
import re
from pathlib import Path

CT = Path(__file__).resolve().parent.parent / 'app' / 'camera_traps'
UPLOADERS = ['upload.html', 'upload_fast.html']


def _compression_options(template):
    text = (CT / 'templates' / template).read_text(encoding='utf-8')
    m = re.search(r'imageCompression\([^,]+,\s*\{(.*?)\}\s*\)', text, re.S)
    assert m, f'imageCompression call not found in {template}'
    return m.group(1)


def test_uploaders_have_no_byte_cap():
    for template in UPLOADERS:
        opts = re.sub(r'//[^\n]*', '', _compression_options(template))
        assert 'maxSizeMB' not in opts, template
        assert 'maxWidthOrHeight: 960' in opts, template
        assert 'initialQuality' in opts, template


def test_photo_display_fills_column():
    css = (CT / 'static' / 'css' / 'camera_traps.css').read_text(encoding='utf-8')
    rule = re.search(r'#photo-display\s*\{(.*?)\}', css, re.S).group(1)
    assert re.search(r'(?<![-\w])width:\s*100%', rule)
    assert 'object-fit: contain' in rule
