"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import asyncio, collections, json, os, re, sys, time, urllib.parse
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

MANIFEST = BASE / 'maigret_manifest.json'
INITIAL = BASE / 'maigret_validation_initial.jsonl'
RETRY = BASE / 'maigret_validation_retry.jsonl'
DATA = BASE / 'maigret' / 'maigret' / 'resources' / 'data.json'
OUT = BASE / 'maigret_multiuser_results.jsonl'
PROGRESS = BASE / 'maigret_multiuser_progress.txt'
ACCEPTED_OUT = BASE / 'maigret_multiuser_accepted_new.json'
SUMMARY_OUT = BASE / 'maigret_multiuser_summary.json'

SAFE = re.compile(r'^[A-Za-z0-9._-]+$')
ALT_POOL = ['admin', 'alex', 'adam', 'blue', 'Max', 'red', 'max', 'john', 'test', 'a00', 'ab1', 'Akar',
            'Mac', 'aa7', 'mac', 'green', 'Alex', 'administrator', 'god', 'Mat', 'Mark', 'David', 'May',
            'Mad', 'man', 'MAX', 'Mar', 'lee', 'sam', 'tom', 'dan', 'mike', 'chris', 'anna', 'maria']
SYNTH_POOL = ['void_9f8a7b6c5d4e2a1b', 'voidkq7x2m9z4v8p1', 'voidkqzxv', 'voidkq7x2m9z4v',
              'zzzzzzzzzzzzzzzzzzzz', '999999999999999', 'qwertyuiopasdfgh', 'void12345', 'voidtestuser',
              'noonewouldeverusethis7', 'noonewouldeverusethis77777']

catalog = json.loads((ROOT / 'ominis_src' / 'platform_catalog.json').read_text(encoding='utf-8'))['platforms']
ominis_templates = {str(p.get('url') or '').strip().lower() for p in catalog}


def host_of(u):
    try:
        return urllib.parse.urlsplit(u).netloc.lower().split('@')[-1].split(':')[0]
    except Exception:
        return ''


def strip_www(h):
    return h[4:] if h.startswith('www.') else h


ominis_hosts = {strip_www(host_of(p.get('url') or '')) for p in catalog}

data = json.loads(DATA.read_text(encoding='utf-8'))
raw_sites = data['sites']; engines = data['engines']


def effective(name):
    raw = dict(raw_sites.get(name) or {})
    eff = {}
    eng = raw.get('engine')
    if eng and eng in engines:
        eff.update(engines[eng].get('site') or {})
    eff.update(raw)
    return eff


def load_jsonl_map(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line)
                if o.get('name'):
                    out[o['name']] = o
            except Exception:
                pass
    return out


def matches(regex, handle):
    if not regex:
        return True
    try:
        return re.search(regex, handle) is not None
    except re.error:
        return False


def choose_alts(original, regex):
    alts = []
    seen = {original.casefold()}
    for h in ALT_POOL:
        if h.casefold() in seen:
            continue
        if not SAFE.fullmatch(h):
            continue
        if not matches(regex, h):
            continue
        seen.add(h.casefold()); alts.append(h)
        if len(alts) >= 2:
            break
    return alts


def choose_controls(original_unclaimed, regex, winning):
    controls = []
    seen = {winning.casefold()}
    for h in [original_unclaimed] + SYNTH_POOL:
        h = str(h or '').strip()
        if not h or h.casefold() in seen:
            continue
        if not SAFE.fullmatch(h) or not matches(regex, h):
            continue
        seen.add(h.casefold()); controls.append(h)
        if len(controls) >= 2:
            break
    return controls


def build_targets():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    initial = load_jsonl_map(INITIAL); retry = load_jsonl_map(RETRY)
    targets = []
    for rec in manifest:
        base = initial.get(rec['name'])
        if not base:
            continue
        cur = dict(base)
        if rec['name'] in retry:
            rr = retry[rec['name']]
            for k in ('claimed_signal', 'claimed_status', 'claimed_detail', 'claimed_final_url', 'claimed_title',
                      'unclaimed_signal', 'unclaimed_status', 'unclaimed_detail', 'unclaimed_final_url',
                      'outcome', 'accepted'):
                if k in rr:
                    cur[k] = rr.get(k)
        if cur.get('claimed_signal') not in ('not_found', 'weak_mention'):
            continue
        if cur.get('accepted'):
            continue
        eff = effective(rec['name'])
        regex = str(eff.get('regexCheck') or '')
        targets.append({
            'name': rec['name'], 'template': rec['template'], 'host': rec['host'], 'engine': rec['engine'],
            'check_type': rec['check_type'], 'upstream_disabled': rec['upstream_disabled'],
            'overlap': rec['overlap'], 'tags': rec.get('tags') or [],
            'original_claimed': rec['claimed'], 'original_unclaimed': rec['unclaimed'],
            'original_claimed_signal': cur.get('claimed_signal'), 'regex': regex,
            'alternatives': choose_alts(rec['claimed'], regex),
        })
    return targets


def short(v, n=240):
    return ('' if v is None else str(v))[:n]


async def check_target(client, t):
    t0 = time.monotonic()
    meta = {'name': t['name'], 'category': 'other', 'reliable': False}
    tried = []
    winning = None
    for h in t['alternatives']:
        try:
            hit = await um.check_one(client, h, t['template'], timeout=15.0, scan_body=True, meta=meta, retries=0)
        except Exception as exc:
            tried.append({'handle': h, 'signal': 'error', 'status': None, 'detail': type(exc).__name__ + ': ' + str(exc)[:160]})
            break
        item = {'handle': h, 'signal': hit.signal, 'status': hit.status, 'detail': short(hit.detail, 220),
                'final_url': short(hit.final_url, 400), 'title': short(hit.title, 160),
                'content_sha256': hit.content_sha256 or '', 'fetched_at': hit.fetched_at or ''}
        tried.append(item)
        if hit.signal == 'profile_match':
            winning = h
            break
        if hit.signal in ('blocked', 'error'):
            break
    result = {
        'name': t['name'], 'host': t['host'], 'template': t['template'], 'engine': t['engine'],
        'check_type': t['check_type'], 'upstream_disabled': t['upstream_disabled'], 'overlap': t['overlap'],
        'tags': t['tags'], 'original_claimed': t['original_claimed'], 'original_unclaimed': t['original_unclaimed'],
        'original_claimed_signal': t['original_claimed_signal'], 'alternatives_planned': t['alternatives'],
        'alternatives_tried': tried, 'winning_handle': winning or '',
        'controls_tried': [], 'accepted': False, 'outcome': 'no_alternate_match', 'reason': '',
        'elapsed_s': 0,
    }
    if not winning:
        if any(x['signal'] in ('blocked', 'error') for x in tried):
            result['outcome'] = 'rescue_blocked_or_error'
            result['reason'] = 'alternate handle check blocked/errored; template unverified for alternates'
        else:
            result['outcome'] = 'no_alternate_match'
            result['reason'] = 'tried ' + str(len(tried)) + ' additional claimed handle(s); none returned profile_match'
        result['elapsed_s'] = round(time.monotonic() - t0, 2)
        return result
    controls = choose_controls(t['original_unclaimed'], t['regex'], winning)
    ctrl_results = []
    for c in controls:
        try:
            hit = await um.check_one(client, c, t['template'], timeout=15.0, scan_body=True, meta=meta, retries=0)
            ctrl_results.append({'handle': c, 'signal': hit.signal, 'status': hit.status, 'detail': short(hit.detail, 220),
                                 'final_url': short(hit.final_url, 400), 'title': short(hit.title, 160),
                                 'content_sha256': hit.content_sha256 or '', 'fetched_at': hit.fetched_at or ''})
        except Exception as exc:
            ctrl_results.append({'handle': c, 'signal': 'error', 'status': None, 'detail': type(exc).__name__ + ': ' + str(exc)[:160]})
            break
    result['controls_tried'] = ctrl_results
    signals = [x['signal'] for x in ctrl_results]
    if ctrl_results and all(s == 'not_found' for s in signals) and len(ctrl_results) >= 1:
        result['accepted'] = True
        result['outcome'] = 'accepted_after_multiuser_rescue'
        result['reason'] = f"claimed handle {winning} returned profile_match; unclaimed controls ({', '.join(x['handle'] for x in ctrl_results)}) all returned not_found"
    elif any(s in ('profile_match', 'weak_mention') for s in signals):
        result['outcome'] = 'rejected_control_fired'
        result['reason'] = 'alternate claimed handle matched but an unclaimed control fired: ' + ', '.join(f"{x['handle']}={x['signal']}" for x in ctrl_results)
    else:
        result['outcome'] = 'unconfirmed_control_blocked_or_error'
        result['reason'] = 'alternate claimed handle matched but a control was blocked/errored: ' + ', '.join(f"{x['handle']}={x['signal']}" for x in ctrl_results)
    result['elapsed_s'] = round(time.monotonic() - t0, 2)
    return result


async def main():
    targets = build_targets()
    done = {}
    if OUT.exists():
        for line in OUT.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line); done[o['name']] = o
            except Exception:
                pass
    todo = [t for t in targets if t['name'] not in done]
    print(f'multiuser rescue: targets={len(targets)} done={len(done)} todo={len(todo)}', flush=True)
    if todo:
        conc = int(sys.argv[1]) if len(sys.argv) > 1 else 80
        timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
        q = asyncio.Queue()
        for t in todo:
            q.put_nowait(t)
        lock = asyncio.Lock(); counts = collections.Counter(); completed = 0; start = time.monotonic()
        limits = httpx.Limits(max_connections=conc, max_keepalive_connections=conc)
        headers = dict(um.BROWSER_HEADERS); headers['User-Agent'] = um.DEFAULT_USER_AGENT
        async with httpx.AsyncClient(verify=um.utils.ssl_verify(True), trust_env=False, headers=headers, limits=limits, timeout=timeout) as client:
            with OUT.open('a', encoding='utf-8') as fh:
                async def worker():
                    nonlocal completed
                    while True:
                        try:
                            t = q.get_nowait()
                        except asyncio.QueueEmpty:
                            return
                        res = await check_target(client, t)
                        async with lock:
                            fh.write(json.dumps(res, ensure_ascii=False) + '\n'); fh.flush()
                            completed += 1
                            counts[res['outcome']] += 1
                            if completed % 20 == 0 or completed == len(todo):
                                el = time.monotonic() - start
                                rate = completed / el if el > 0 else 0
                                eta = (len(todo) - completed) / rate if rate > 0 else 0
                                msg = f'multiuser: {completed}/{len(todo)} (total {len(done)+completed}/{len(targets)}) rate={rate:.1f}/s elapsed={el/60:.1f}m eta={eta/60:.1f}m top={counts.most_common(6)}'
                                print(msg, flush=True)
                                try: PROGRESS.write_text(msg, encoding='utf-8')
                                except Exception: pass
                        q.task_done()
                await asyncio.gather(*(worker() for _ in range(conc)))
    # summary + accepted list
    results = {}
    if OUT.exists():
        for line in OUT.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line); results[o['name']] = o
            except Exception:
                pass
    accepted_new = []
    for name, o in results.items():
        if not o.get('accepted'):
            continue
        tpl = o.get('template') or ''
        host = o.get('host') or host_of(tpl.replace('{u}', o.get('winning_handle') or 'x'))
        if tpl.lower() in ominis_templates or strip_www(host) in ominis_hosts or o.get('upstream_disabled'):
            continue
        accepted_new.append({
            'name': o['name'], 'template': tpl, 'host': host, 'engine': o.get('engine') or '',
            'check_type': o.get('check_type') or '', 'claimed': o.get('winning_handle') or '',
            'unclaimed': (o.get('controls_tried') or [{}])[0].get('handle', ''),
            'tags': o.get('tags') or [], 'protection': [], 'upstream_disabled': False,
            'overlap': 'new', 'merge_eligible': True, 'rescue_handle': o.get('winning_handle') or '',
            'rescue_reason': o.get('reason') or '',
        })
    ACCEPTED_OUT.write_text(json.dumps(accepted_new, ensure_ascii=False, indent=1), encoding='utf-8')
    summary = {
        'targets': len(targets), 'tested': len(results),
        'outcomes': dict(collections.Counter(o.get('outcome') for o in results.values())),
        'accepted_total_after_rescue': sum(1 for o in results.values() if o.get('accepted')),
        'accepted_new_merge_eligible': len(accepted_new),
        'alternatives_tried_histogram': dict(collections.Counter(len(o.get('alternatives_tried') or []) for o in results.values())),
        'controls_coverage': dict(collections.Counter(len(o.get('controls_tried') or []) for o in results.values() if o.get('winning_handle'))),
        'accepted_examples': [{'name': o['name'], 'handle': o.get('winning_handle'), 'template': o.get('template')} for o in results.values() if o.get('accepted')][:20],
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:2500])


if __name__ == '__main__':
    asyncio.run(main())
