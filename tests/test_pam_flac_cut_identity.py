"""A segment cut from a FLAC recording must be the same clip as from its WAV.

The local archive is being converted from WAV to FLAC while pam_db keeps the
.wav names. This runs the real browser cutter (app/pam/static/js) in headless
Chrome on one noise recording stored both ways and checks that:

* both containers give byte-identical clips at the recording's own 24 kHz rate
  (no resampling to the sound card rate) at several offsets, including one that
  runs past the end of the file;
* those clips hold exactly the source samples, so the sound and spectrogram
  are the recording's own;
* a plan naming X.wav finds X.flac, both in a picked folder (indexFolder) and
  in an indexed archive (PamRecordingIndex).
"""
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import numpy as np
import pytest
import soundfile as sf

RATE = 24000
SECONDS = 12
CUTS = [(0.0, 5.0), (1.37, 5.0), (3.0, 3.0), (9.5, 5.0)]   # last one hits the end


def _recording():
    samples = np.random.default_rng(7).integers(-32768, 32768, RATE * SECONDS).astype('int16')
    samples[:4] = [32767, -32768, 1, -1]     # extremes survive the float round trip
    wav, flac = io.BytesIO(), io.BytesIO()
    sf.write(wav, samples, RATE, format='WAV', subtype='PCM_16')
    sf.write(flac, samples, RATE, format='FLAC', subtype='PCM_16')
    return samples, wav.getvalue(), flac.getvalue()


PAGE = r"""<!doctype html><meta charset="utf-8">
<script src="/segment_cutter.js"></script><script src="/recording_index.js"></script>
<script>
const CUTS = __CUTS__;
const NAME = 'STAVY_20250729_205202';
function post(path, value) { return fetch(path, {method: 'POST', body: value}); }
async function load(ext) {
    const blob = await (await fetch('/rec.' + ext)).blob();
    return new File([blob], NAME + '.' + ext);
}
function b64(buffer) {
    let text = '';
    const bytes = new Uint8Array(buffer);
    for (let i = 0; i < bytes.length; i += 0x8000) {
        text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    }
    return btoa(text);
}
async function write(dir, name, contents) {
    const writer = await (await dir.getFileHandle(name, {create: true})).createWritable();
    await writer.write(contents);
    await writer.close();
}
async function main() {
    const wav = await load('wav'), flac = await load('flac');
    const C = PamSegmentCutter;
    const out = {cuts: []};
    // Several cuts at once, as a real run does through its worker pool.
    const results = await Promise.all(CUTS.map(async ([start, dur]) => {
        const seg = {start_s: start};
        const [a, b] = await Promise.all([C.cut(wav, seg, dur, 0), C.cut(flac, seg, dur, 0)]);
        return [await a.arrayBuffer(), await b.arrayBuffer()];
    }));
    for (const [a, b] of results) out.cuts.push({wav: b64(a), flac: b64(b)});

    const segment = {recording_filename: NAME + '.wav', location_id: 9, start_s: 0};
    const picked = C.indexFolder([flac]);
    out.pickedFolder = picked.get(C.recordingKey(segment.recording_filename))?.name || null;
    out.preferWav = C.indexFolder([flac, wav]).get(C.recordingKey(NAME + '.wav')).name;

    const root = await navigator.storage.getDirectory();
    const folder = await root.getDirectoryHandle('recordings', {create: true});
    await write(folder, NAME + '.flac', flac);
    const locations = [{location_id: 9, lat: 49.9, lon: 23.7}];
    await write(folder, 'location.json', JSON.stringify({pam_version: 1, leaf: true, locations}));
    await write(root, '.pam-location-folders-v1.json',
        JSON.stringify({pam_version: 1, folders: [{path: ['recordings'], locations}]}));
    const found = await PamRecordingIndex.find(root, [segment], async () => ({}), () => {});
    out.indexed = found.files.get(PamRecordingIndex.key(segment))?.name || null;
    out.indexedMissing = found.missingCount;

    // A folder never indexed: its .flac names must resolve through the server
    // lookup, which the page sends exactly as they are on disk.
    const fresh = await root.getDirectoryHandle('fresh', {create: true});
    await write(fresh, 'SYCH_20240907_041302.flac', flac);
    const asked = [];
    const other = {recording_filename: 'SYCH_20240907_041302.wav', location_id: 12};
    const scanned = await PamRecordingIndex.find(root, [other], async names => {
        asked.push(...names);
        return Object.fromEntries(names.map(n => [n, {location_id: 12, lat: 49.9, lon: 23.7}]));
    }, () => {}, {searchArchive: true});
    out.lookupNames = asked;
    out.scanned = scanned.files.get(PamRecordingIndex.key(other))?.name || null;
    await post('/result', JSON.stringify(out));
}
main().catch(error => post('/result', JSON.stringify({error: String(error && error.stack || error)})));
</script>"""


def test_flac_and_wav_give_identical_segments(tmp_path):
    chrome = Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
    if not chrome.is_file():
        pytest.skip('Local Chrome is unavailable')
    samples, wav_bytes, flac_bytes = _recording()
    html = PAGE.replace('__CUTS__', json.dumps(CUTS))
    js = Path('app/pam/static/js')
    routes = {
        '/': (html.encode('utf-8'), 'text/html; charset=utf-8'),
        '/segment_cutter.js': ((js / 'segment_cutter.js').read_bytes(), 'text/javascript'),
        '/recording_index.js': ((js / 'recording_index.js').read_bytes(), 'text/javascript'),
        '/rec.wav': (wav_bytes, 'audio/wav'),
        '/rec.flac': (flac_bytes, 'audio/flac'),
    }
    finished = threading.Event()
    results = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            body, kind = routes.get(urlsplit(self.path).path, (b'', 'text/plain'))
            self.send_response(200 if body else 404)
            self.send_header('Content-Type', kind)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            results.append(self.rfile.read(int(self.headers['Content-Length'])).decode())
            self.send_response(200)
            self.end_headers()
            finished.set()

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    process = subprocess.Popen([
        str(chrome), '--headless', '--disable-gpu', '--no-first-run',
        '--autoplay-policy=no-user-gesture-required',
        '--user-data-dir=' + str(tmp_path / 'chrome'),
        f'http://127.0.0.1:{server.server_port}/',
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    try:
        assert finished.wait(30), 'Browser did not finish'
    finally:
        process.terminate()
        process.wait(timeout=10)
        server.shutdown()
        server.server_close()

    out = json.loads(results[0])
    assert 'error' not in out, out.get('error')
    for (start, dur), cut in zip(CUTS, out['cuts']):
        from_wav = base64.b64decode(cut['wav'])
        from_flac = base64.b64decode(cut['flac'])
        assert from_wav == from_flac, f'cut at {start}s differs between WAV and FLAC'
        data, rate = sf.read(io.BytesIO(from_flac), dtype='int16')
        assert rate == RATE                              # not resampled to 48 kHz
        first = int(start * RATE)
        expected = samples[first:min(first + int(dur * RATE), len(samples))]
        assert np.array_equal(data, expected), f'cut at {start}s is not the source audio'

    assert out['pickedFolder'] == 'STAVY_20250729_205202.flac'
    assert out['preferWav'] == 'STAVY_20250729_205202.wav'
    assert out['indexed'] == 'STAVY_20250729_205202.flac'
    assert out['indexedMissing'] == 0
    assert out['lookupNames'] == ['SYCH_20240907_041302.flac']
    assert out['scanned'] == 'SYCH_20240907_041302.flac'
