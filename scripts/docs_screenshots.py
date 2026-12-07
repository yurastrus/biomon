"""Screenshots for the docs guides (headless Chrome over CDP, stdlib only).

Drives a local headless Chrome through the DevTools protocol with a tiny
built-in WebSocket client, so no Playwright/Selenium is needed. Used for the
beginner guides (registration, CT photo verification, PAM audio verification,
2026-12-07); pages come from the public site (no login) or from the local UI
harnesses (fake data, no real database).

    venv/Scripts/python -m scripts.docs_screenshots shoot OUT.png URL [--width 1280]
        [--height 900] [--selector CSS] [--before-js JS] [--login URL] [--full]

``--login`` opens that URL first in the same browser (harness ``/__login``),
``--before-js`` runs JavaScript after load (fill a field, click a button; may
return a promise), ``--selector`` crops to one element, ``--full`` takes the
whole page. Never point it at a page that needs a real password.
"""
import argparse
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

CHROME_CANDIDATES = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    '/usr/bin/google-chrome', '/usr/bin/chromium',
]


class _WS:
    """Minimal client-side WebSocket (text frames, masking, no extensions)."""

    def __init__(self, url):
        assert url.startswith('ws://')
        hostport, path = url[5:].split('/', 1)
        host, port = hostport.split(':')
        self.sock = socket.create_connection((host, int(port)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f'GET /{path} HTTP/1.1\r\nHost: {hostport}\r\n'
                           'Upgrade: websocket\r\nConnection: Upgrade\r\n'
                           f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n')
                          .encode())
        buf = b''
        while b'\r\n\r\n' not in buf:
            buf += self.sock.recv(4096)
        if b' 101 ' not in buf.split(b'\r\n', 1)[0]:
            raise RuntimeError('WebSocket handshake failed: ' + buf[:200].decode('latin1'))
        self._rest = buf.split(b'\r\n\r\n', 1)[1]

    def _recv_exact(self, n):
        while len(self._rest) < n:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise ConnectionError('socket closed')
            self._rest += chunk
        out, self._rest = self._rest[:n], self._rest[n:]
        return out

    def send(self, text):
        data = text.encode()
        head = bytearray([0x81])
        n = len(data)
        if n < 126:
            head.append(0x80 | n)
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack('>H', n)
        else:
            head += bytes([0x80 | 127]) + struct.pack('>Q', n)
        mask = os.urandom(4)
        head += mask
        self.sock.sendall(bytes(head) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        parts = []
        while True:
            b1, b2 = self._recv_exact(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack('>H', self._recv_exact(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._recv_exact(8))[0]
            payload = self._recv_exact(n)
            parts.append(payload)
            if b1 & 0x80:
                return b''.join(parts).decode('utf-8', 'replace')


class Browser:
    def __init__(self, width=1280, height=900):
        exe = next((p for p in CHROME_CANDIDATES if os.path.exists(p)), None)
        if not exe:
            sys.exit('No Chrome/Edge found')
        self.profile = tempfile.mkdtemp(prefix='docs_shots_')
        port = 9333
        self.proc = subprocess.Popen(
            [exe, '--headless=new', f'--remote-debugging-port={port}',
             f'--user-data-dir={self.profile}', '--no-first-run', '--hide-scrollbars',
             '--mute-audio', f'--window-size={width},{height}', 'about:blank'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json'))
                page = next(t for t in tabs if t['type'] == 'page')
                break
            except Exception:
                time.sleep(0.2)
        else:
            sys.exit('Chrome did not start')
        self.ws = _WS(page['webSocketDebuggerUrl'].replace('localhost', '127.0.0.1'))
        self._id = 0
        self.cmd('Page.enable')
        self.cmd('Emulation.setDeviceMetricsOverride', width=width, height=height,
                 deviceScaleFactor=1, mobile=False)

    def cmd(self, method, **params):
        self._id += 1
        my = self._id
        self.ws.send(json.dumps({'id': my, 'method': method, 'params': params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get('id') == my:
                if 'error' in msg:
                    raise RuntimeError(f'{method}: {msg["error"]}')
                return msg.get('result', {})

    def goto(self, url, settle=1.5):
        self.cmd('Page.navigate', url=url)
        for _ in range(150):
            if self.eval('document.readyState') == 'complete':
                break
            time.sleep(0.2)
        time.sleep(settle)

    def eval(self, js):
        res = self.cmd('Runtime.evaluate', expression=js, awaitPromise=True,
                       returnByValue=True)
        if 'exceptionDetails' in res:
            raise RuntimeError(res['exceptionDetails'].get('text', 'JS error') + ': ' + js[:200])
        return res.get('result', {}).get('value')

    def shot(self, path, selector=None, full=False, pad=8):
        params = {'format': 'png'}
        if selector:
            r = self.eval(f"""(() => {{ const e = document.querySelector({json.dumps(selector)});
                e.scrollIntoView({{block: 'start'}});
                const b = e.getBoundingClientRect();
                return [b.left + scrollX, b.top + scrollY, b.width, b.height]; }})()""")
            x, y, w, h = r
            params['clip'] = {'x': max(0, x - pad), 'y': max(0, y - pad),
                              'width': w + 2 * pad, 'height': h + 2 * pad, 'scale': 1}
            params['captureBeyondViewport'] = True
        elif full:
            params['captureBeyondViewport'] = True
            m = self.cmd('Page.getLayoutMetrics')['cssContentSize']
            params['clip'] = {'x': 0, 'y': 0, 'width': m['width'], 'height': m['height'], 'scale': 1}
        data = self.cmd('Page.captureScreenshot', **params)['data']
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'wb') as fh:
            fh.write(base64.b64decode(data))
        print('saved', path)

    def shot_range(self, path, first, last, pad=14, label_above=True):
        """Crop from element ``first`` (with its label above) to element ``last``."""
        r = self.eval(f"""(() => {{
            const a = document.querySelector({json.dumps(first)});
            const z = document.querySelector({json.dumps(last)});
            const g = e => (e.closest('.form-group') || e).getBoundingClientRect();
            const A = {'g(a)' if label_above else 'a.getBoundingClientRect()'}, Z = g(z);
            const f = a.closest('form').getBoundingClientRect();
            return [f.left + scrollX, A.top + scrollY, f.width, Z.bottom - A.top]; }})()""")
        x, y, w, h = r
        data = self.cmd('Page.captureScreenshot', format='png', captureBeyondViewport=True,
                        clip={'x': max(0, x - pad), 'y': max(0, y - pad), 'width': w + 2 * pad,
                              'height': h + 2 * pad, 'scale': 1})['data']
        with open(path, 'wb') as fh:
            fh.write(base64.b64decode(data))
        print('saved', path)

    def close(self):
        try:
            self.cmd('Browser.close')
        except Exception:
            pass
        self.proc.wait(timeout=10)
        shutil.rmtree(self.profile, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('shoot')
    s.add_argument('out')
    s.add_argument('url')
    s.add_argument('--width', type=int, default=1280)
    s.add_argument('--height', type=int, default=900)
    s.add_argument('--selector')
    s.add_argument('--before-js')
    s.add_argument('--login')
    s.add_argument('--full', action='store_true')
    s.add_argument('--settle', type=float, default=1.5)
    a = ap.parse_args(argv)
    b = Browser(a.width, a.height)
    try:
        if a.login:
            b.goto(a.login)
        b.goto(a.url, a.settle)
        if a.before_js:
            b.eval(a.before_js)
            time.sleep(a.settle)
        b.shot(a.out, a.selector, a.full)
    finally:
        b.close()


if __name__ == '__main__':
    main()
