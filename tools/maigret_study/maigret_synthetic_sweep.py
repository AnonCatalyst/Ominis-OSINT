"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import asyncio, collections, hashlib, importlib.util, json, os, re, sys, time, types, urllib.parse
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
for k in ('ALL_PROXY', 'all_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
    os.environ.pop(k, None)
ROOT = Path(os.environ.get('OMINIS_REPO', str(Path(__file__).resolve().parents[2])))
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
import httpx
from ominis_src import username as um

# Load Maigret's error classifier without importing the full package.
_mp = BASE / 'maigret' / 'maigret'
_pkg = types.ModuleType('maigret'); _pkg.__path__ = [str(_mp)]; sys.modules['maigret'] = _pkg
_stub = types.ModuleType('maigret.result'); _stub.MaigretCheckResult = object; _stub.SiteResult = dict
sys.modules['maigret.result'] = _stub

def _load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

errors_mod = _load_mod('maigret.errors', _mp / 'errors.py')
error_detection = _load_mod('maigret.error_detection', _mp / 'error_detection.py')

DATA = BASE / 'maigret' / 'maigret' / 'resources' / 'data.json'
MANIFEST = BASE / 'maigret_manifest.json'
data = json.loads(DATA.read_text(encoding='utf-8'))
raw_sites = data['sites']; engines = data['engines']
manifest = {r['name']: r for r in json.loads(MANIFEST.read_text(encoding='utf-8'))}


def marker_in(marker, html_text, username):
    if username and '{username}' in marker:
        return marker.replace('{username}', username).lower() in html_text.lower()
    return marker in html_text


def resolve_effective(name):
    raw = raw_sites.get(name) or {}
    eff = {}
    eng = raw.get('engine')
    if eng and eng in engines:
        eff.update(engines[eng].get('site') or {})
    eff.update(raw)
    return eff


def build_probe(rec, handle):
    eff = resolve_effective(rec['name'])
    url_main = eff.get('urlMain') or ''
    subpath = eff.get('urlSubpath') or ''
    probe_t = eff.get('urlProbe') or eff.get('url') or ''
    t = probe_t.replace('{urlMain}', url_main).replace('{urlSubpath}', subpath).replace('{username}', urllib.parse.quote(handle, safe=''))
    t = re.sub(r'(?<!:)/{2,}', '/', t)
    if t.startswith('/'):
        main = url_main.rstrip('/')
        if main.startswith(('http://', 'https://')):
            t = main + t
    if not t.startswith(('http://', 'https://')):
        return '', eff, 'invalid_probe_url'
    regex = eff.get('regexCheck') or ''
    if regex:
        try:
            if not re.search(regex, handle):
                return '', eff, 'regex_check_rejects_synthetic_handle'
        except re.error:
            return '', eff, 'invalid_regex_check'
    return t, eff, ''


async def probe_site(client, rec, handle, timeout):
    t0 = time.monotonic()
    eff = resolve_effective(rec['name'])
    check_type = rec.get('check_type') or (eff.get('checkType') or ('status_code' if not rec.get('engine') else ''))
    base = {
        'name': rec['name'], 'host': rec['host'], 'template': rec['template'],
        'engine': rec['engine'], 'check_type': check_type, 'handle': handle,
    }
    probe_url, eff2, skip_reason = build_probe(rec, handle)
    if skip_reason:
        base.update({'outcome': 'skipped_' + skip_reason, 'skip_reason': skip_reason})
        return base
    base['probe_url'] = probe_url
    allow_redirects = check_type != 'response_url'
    try:
        async with client.stream('GET', probe_url, follow_redirects=allow_redirects, timeout=timeout) as resp:
            chunks = []
            total = 0
            async for chunk in resp.aiter_bytes():
                if total < 400_000:
                    chunks.append(chunk[: 400_000 - total])
                    total += len(chunks[-1])
            raw = b''.join(chunks)
            status = resp.status_code
            final_url = str(resp.url)
            encoding = resp.encoding or 'utf-8'
            try:
                html = raw.decode(encoding, errors='replace')
            except Exception:
                html = raw.decode('utf-8', errors='replace')
    except Exception as exc:
        base.update({
            'outcome': 'transport_error', 'error_kind': 'transport',
            'error_detail': (type(exc).__name__ + ': ' + str(exc))[:220],
            'elapsed_s': round(time.monotonic() - t0, 2),
        })
        return base

    fetched_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    # Page metadata and generic failure-signal telemetry (evidence-first receipts).
    def meta_content(prop):
        m = re.search(r'<meta[^>]+(?:property|name)=["\']' + re.escape(prop) + r'["\'][^>]*content=["\']([^"\']*)["\']', html, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']' + re.escape(prop) + r'["\']', html, re.I)
        return re.sub(r'\s+', ' ', m.group(1)).strip()[:220] if m else ''
    canonical_m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\']', html, re.I)
    canonical_link = canonical_m.group(1)[:300] if canonical_m else ''
    low_html = html[:400_000].lower()
    failure_flags = {
        'not_found': bool(re.search(r'not found|doesn.t exist|does not exist|no such (?:user|page|member)|page not found|no results found', low_html)),
        'sign_in': bool(re.search(r'sign in|log in|login|signin', low_html)),
        'just_a_moment': 'just a moment' in low_html,
        'captcha': bool(re.search(r'captcha|recaptcha|hcaptcha|cf-turnstile|challenge-platform', low_html)),
        'cloudflare': bool(re.search(r'cloudflare|attention required|cf-chl|checking your browser', low_html)),
        'access_denied': bool(re.search(r'access denied|forbidden|403 forbidden', low_html)),
        'error_page': bool(re.search(r'page not found|<title>[^<]*(?:404|error)[^<]*</title>', low_html[:4000])),
    }

    # Maigret error-page detection (site errors + common bot/captcha markers + HTTP statuses)
    err = None
    try:
        err = error_detection.detect_error_page(html, status, (eff2.get('errors') or {}), bool(eff2.get('ignore403')))
    except Exception:
        err = None

    pres_flags = eff2.get('presenseStrs') or []
    abs_flags = eff2.get('absenceStrs') or []
    presence_detected = False
    matched_presence = ''
    matched_absence = ''
    if html:
        if not pres_flags:
            presence_detected = True
        else:
            for m in pres_flags:
                try:
                    if marker_in(str(m), html, handle):
                        presence_detected = True
                        matched_presence = str(m)
                        break
                except Exception:
                    pass
        for m in abs_flags:
            try:
                if marker_in(str(m), html, handle):
                    matched_absence = str(m)
                    break
            except Exception:
                pass

    title_m = re.search(r'<title[^>]*>(.*?)</title>', html, re.S | re.I)
    title = re.sub(r'\s+', ' ', title_m.group(1)).strip()[:180] if title_m else ''
    title_l = title.casefold()
    body_l = html[:400_000].casefold()
    mention_body = handle.casefold() in body_l
    mention_title = handle.casefold() in title_l

    claimed = False
    if err is not None:
        outcome = 'unknown'
    else:
        if not check_type:
            check_type = 'status_code'
        if check_type == 'status_code':
            claimed = (200 <= status < 300)
        elif check_type == 'message':
            claimed = bool(presence_detected and not matched_absence)
        elif check_type == 'response_url':
            claimed = bool(200 <= status < 300 and presence_detected)
        else:
            outcome = 'unknown_check_type'
            base.update({'status': status, 'final_url': final_url[:500], 'check_type': check_type,
                         'outcome': outcome, 'elapsed_s': round(time.monotonic() - t0, 2)})
            return base
        outcome = 'claimed' if claimed else 'available'

    base.update({
        'outcome': outcome,
        'status': status, 'final_url': final_url[:500], 'title': title,
        'og_title': meta_content('og:title'), 'og_description': meta_content('og:description'),
        'canonical_link': canonical_link,
        'failure_flags': failure_flags,
        'handle_in_final_url': handle.casefold() in final_url.casefold(),
        'handle_in_canonical': handle.casefold() in canonical_link.casefold(),
        'fetched_at': fetched_at,
        'body_len': len(raw), 'content_sha256': hashlib.sha256(raw).hexdigest(),
        'maigret_outcome': outcome,
        'error_kind': getattr(err, 'type', '') if err is not None else '',
        'error_detail': getattr(err, 'desc', '') if err is not None else '',
        'presence_detected': bool(presence_detected),
        'matched_presence': matched_presence[:160],
        'matched_absence': matched_absence[:160],
        'withheld_absence': bool(matched_absence),
        'handle_in_body': mention_body,
        'handle_in_title': mention_title,
        'redirected': (final_url.split('?')[0].rstrip('/') != probe_url.split('?')[0].rstrip('/')),
        'elapsed_s': round(time.monotonic() - t0, 2),
    })
    return base


async def run(handle, pass_name, concurrency, timeout, limit=None):
    out_path = BASE / f'maigret_synthetic_{pass_name}.jsonl'
    progress_path = BASE / f'maigret_synthetic_{pass_name}.progress.txt'
    # Enabled sites only (Maigret's "live sites"): manifest excludes untestable; skip upstream-disabled here.
    records = [r for r in manifest.values() if not r['upstream_disabled']]
    if limit:
        records = records[:limit]
    done = set()
    if out_path.exists():
        for line in out_path.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line); done.add(o['name'])
            except Exception:
                pass
    todo = [r for r in records if r['name'] not in done]
    print(f'synthetic {pass_name} handle={handle}: total={len(records)} done={len(done)} todo={len(todo)} concurrency={concurrency} timeout={timeout}', flush=True)
    if not todo:
        return
    loop = asyncio.get_running_loop(); loop.set_exception_handler(lambda l, c: None)
    q = asyncio.Queue()
    for r in todo:
        q.put_nowait(r)
    lock = asyncio.Lock(); counts = collections.Counter(); start = time.monotonic(); completed = 0
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    headers = dict(um.BROWSER_HEADERS); headers['User-Agent'] = um.DEFAULT_USER_AGENT
    async with httpx.AsyncClient(verify=um.utils.ssl_verify(True), trust_env=False, headers=headers, limits=limits, timeout=timeout) as client:
        with out_path.open('a', encoding='utf-8') as fh:
            async def worker():
                nonlocal completed
                while True:
                    try:
                        rec = q.get_nowait()
                    except asyncio.QueueEmpty:
                        return
                    res = await probe_site(client, rec, handle, timeout)
                    async with lock:
                        fh.write(json.dumps(res, ensure_ascii=False) + '\n'); fh.flush()
                        completed += 1
                        counts[res.get('outcome', 'unknown')] += 1
                        if completed % 25 == 0 or completed == len(todo):
                            elapsed = time.monotonic() - start
                            rate = completed / elapsed if elapsed > 0 else 0
                            eta = (len(todo) - completed) / rate if rate > 0 else 0
                            msg = f'{pass_name}: {completed}/{len(todo)} (total {len(done)+completed}/{len(records)}) rate={rate:.1f}/s elapsed={elapsed/60:.1f}m eta={eta/60:.1f}m claimed={counts.get("claimed",0)} top={counts.most_common(7)}'
                            print(msg, flush=True)
                            try: progress_path.write_text(msg, encoding='utf-8')
                            except Exception: pass
                    q.task_done()
            workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
            await asyncio.gather(*workers)
    print(f'{pass_name}: finished {completed} in {(time.monotonic()-start)/60:.1f}m counts={counts.most_common()}', flush=True)


if __name__ == '__main__':
    handle = sys.argv[1] if len(sys.argv) > 1 else 'void_9f8a7b6c5d4e2a1b'
    pass_name = sys.argv[2] if len(sys.argv) > 2 else 'pass1'
    concurrency = int(sys.argv[3]) if len(sys.argv) > 3 else 50
    timeout = float(sys.argv[4]) if len(sys.argv) > 4 else 8.0
    limit = int(sys.argv[5]) if len(sys.argv) > 5 else None
    asyncio.run(run(handle, pass_name, concurrency, timeout, limit))
