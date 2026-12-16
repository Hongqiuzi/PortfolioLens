"""Verify the published ZIP on x64 Windows. No administrator access required.

Run: python scripts/windows_smoke.py FULL_COMMIT_SHA
Use Python 3.10+ and Chrome or Edge. In CI the job supplies its exact commit.
The launcher downloads its own uv, Python and packages inside a temporary
workspace. BROWSER records the launch URL; headless Chrome/Edge renders it.
The second process simulates a feed outage, not a system-wide network change.
"""
import hashlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import ZipFile

RELEASE = sys.argv[1] if len(sys.argv) == 2 else ''
HOME = 'http://127.0.0.1:8000/'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def download(work):
    url = f'https://github.com/Hongqiuzi/PortfolioLens/archive/{RELEASE}.zip'
    archive = work / 'source.zip'
    with urlopen(url, timeout=60) as response:
        archive.write_bytes(response.read())
    print(f'ZIP {RELEASE}; SHA-256 {hashlib.sha256(archive.read_bytes()).hexdigest()}')
    with ZipFile(archive) as bundle:
        require(bundle.comment == RELEASE.encode(), 'Unexpected GitHub ZIP revision')
        bundle.extractall(work)
    project = work / f'PortfolioLens-{RELEASE}'
    require(not any((project / d).exists() for d in ('.runtime', '.venv')), 'Not a cold start')
    return project


def browser():
    for key in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        for exe in ('Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'):
            if key in os.environ and (path := Path(os.environ[key]) / exe).is_file():
                return path
    raise RuntimeError('Chrome or Edge is required for this browser smoke test')


def render(exe, profile, url):
    result = subprocess.run(
        [exe, '--headless', '--disable-gpu', '--no-first-run', '--disable-background-networking',
         f'--user-data-dir={profile}', '--virtual-time-budget=12000', '--dump-dom', url],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=70,
    )
    dom = result.stdout.decode('utf-8')
    require('<html lang="en"' in dom and 'data-topic="AI chips"' in dom, 'Missing English presets')
    status = re.search(r'id="feed-status"[^>]*>([^<]+)', dom)
    require(status and 'Rules ranking' in status.group(1), 'No completed English rules brief')
    print(status.group(1))
    return status.group(1)


@contextmanager
def launch(project, env, phase):
    work = project.parent
    marker = work / f'{phase}.url'
    env = dict(env, PL_TEST_MARKER=str(marker), BROWSER=f'python "{Path(__file__).resolve().as_posix()}" --record %s')
    start = time.monotonic()
    with (work / f'{phase}.log').open('w+b') as log:
        proc = subprocess.Popen(
            ['cmd.exe', '/d', '/c', 'Start_PortfolioLens.cmd'], cwd=project, env=env,
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            while not marker.exists():
                require(proc.poll() is None, f'{phase} launcher exited before opening a browser')
                require(time.monotonic() - start < 300, f'{phase} startup timeout')
                time.sleep(0.25)
            url = marker.read_text(encoding='ascii')
            require(url == HOME, 'Unexpected launch URL')
            with urlopen(url, timeout=10) as response:
                require(b'lang="en"' in response.read(), 'English home did not open')
            print(f'{phase} URL and HTTP OK after {time.monotonic() - start:.1f}s')
            yield url
        finally:
            # Never stop an existing instance or close an unrelated browser.
            if proc.poll() is None:
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], check=True, timeout=15,
                               stdout=subprocess.DEVNULL)
                proc.wait(timeout=10)
            log.seek(0)
            print(log.read().decode('utf-8', errors='replace')[-3000:])


def check(work):
    print(platform.platform(), platform.machine())
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 8000))  # fail before launch if another listener owns this port
    exe = browser()
    project = download(work)
    env = dict(os.environ, UV_CACHE_DIR=str(work / 'uv-cache'), UV_PYTHON_INSTALL_DIR=str(work / 'python'),
               UV_PYTHON_PREFERENCE='only-managed', NO_PROXY='localhost,127.0.0.1', PYTHONUTF8='1')
    for key in ('PORTFOLIOLENS_CACHE_DIR', 'UV_PROJECT_ENVIRONMENT', 'VIRTUAL_ENV'):
        env.pop(key, None)
    with launch(project, env, 'cold') as url:
        status = render(exe, work / 'first-browser', url)
        require(status.startswith('Fetched '), 'First run unexpectedly served a saved snapshot')
        cache = project / '.runtime/briefs/en'
        files = list(cache.glob('*.json'))
        require(len(files) == 1, 'No populated default brief was saved; check live source access')
        saved = json.loads(files[0].read_text(encoding='utf-8'))['brief']
        require(saved['topic'] == 'AI & technology' and 0 < len(saved['items']) <= 5, 'Wrong snapshot')
        print(f"Cold: {saved['status']}; {len(saved['items'])} cards from {len(saved['sources'])} providers")

    # A reserved, non-listening loopback port rejects this child process's external requests.
    with socket.socket() as closed:
        closed.bind(('127.0.0.1', 0))
        proxy = f'http://127.0.0.1:{closed.getsockname()[1]}'
        env.update(HTTPS_PROXY=proxy, HTTP_PROXY=proxy, UV_HTTP_RETRIES='0')
        with launch(project, env, 'restart') as url:
            status = render(exe, work / 'second-browser', url)
            require('Cached snapshot, not live' in status and re.search(r'As of .*\d{4}.* ET', status),
                    'Stale banner or visible snapshot date missing')
            with urlopen(url + 'brief?lang=en', timeout=30) as response:
                old = json.load(response)
            require(old['cached'] and old['cached_at'] == old['fetched_at'] == saved['fetched_at']
                    and old['items'] == saved['items'], 'Snapshot date or event list changed')
            require(old['source_health'] and all(s['state'] == 'failed' for s in old['source_health']),
                    'RSS connections were not all blocked')
            try:
                urlopen(url + 'brief?lang=en&topic=NVDA', timeout=30)
            except HTTPError as error:
                unknown = json.load(error)
                require(error.code == 503 and not unknown['items'] and not unknown['cached'],
                        'Unseen watch leaked another watch’s cache')
            else:
                raise RuntimeError('Expected 503 without a snapshot')
            print('Verified: saved cards, original timestamp, all feeds failed, unsaved watch empty.')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--record']:
        target = Path(os.environ['PL_TEST_MARKER'])
        staging = target.with_suffix('.tmp')
        staging.write_text(sys.argv[2], encoding='ascii')
        staging.replace(target)
    else:
        require(re.fullmatch('[0-9a-f]{40}', RELEASE), 'Pass the full trusted PortfolioLens commit SHA')
        require(sys.platform == 'win32' and platform.machine().upper() == 'AMD64', 'Requires x64 Windows')
        with tempfile.TemporaryDirectory(prefix='PL 测试 ', ignore_cleanup_errors=True) as folder:
            check(Path(folder))
