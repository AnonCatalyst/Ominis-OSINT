"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import asyncio, collections, csv, json, os, sys, time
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

CSV_IN = BASE / 'maigret_validation_results.csv'
OUT = BASE / 'maigret_audit_results.jsonl'
PROGRESS = BASE / 'maigret_audit_progress.txt'


def tf(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def short(v, n=240):
    return ('' if v is None else str(v))[:n]


def taxonomy_from_signals(c, u):
    if c == 'profile_match':
        if u == 'not_found': return 'accepted'
        if u == 'profile_match': return 'rejected_unclaimed_profile_match'
        if u == 'weak_mention': return 'rejected_unclaimed_weak_mention'
        if u == 'blocked': return 'blocked_unverified'
        return 'error_unverified'
    if c == 'not_found': return 'rejected_claimed_not_found'
    if c == 'weak_mention': return 'rejected_claimed_weak_mention'
    if c == 'blocked': return 'blocked_unverified'
    if c == 'error': return 'error_unverified'
    return 'error_unverified'


def select_targets():
    rows = list(csv.DictReader(CSV_IN.open(encoding='utf-8-sig', newline='')))
    targets = []
    for r in rows:
        if not tf(r.get('testable')):
            continue
        if (r.get('claimed_fetched_at') or '').strip() and (r.get('claimed_content_sha256') or '').strip():
            continue
        # error-unverified rows may have no receipt because no response; audit
        # them anyway only if they have a template + claimed handle.
        if not (r.get('template') or '').strip() or not (r.get('claimed_username') or '').strip():
            continue
        targets.append({k: r.get(k, '') for k in (
            'name', 'host', 'template', 'engine', 'check_type', 'upstream_disabled',
            'claimed_username', 'unclaimed_username', 'claimed_signal', 'unclaimed_signal',
            'taxonomy_bucket')})
    return targets


async def audit_one(client, t):
    meta = {'name': t['name'], 'category': 'other', 'reliable': False}
    t0 = time.monotonic()
    orig_tax = t.get('taxonomy_bucket') or taxonomy_from_signals(t['claimed_signal'], t.get('unclaimed_signal') or 'not_tested')
    try:
        h1 = await um.check_one(client, t['claimed_username'], t['template'], timeout=15.0, scan_body=True, meta=meta, retries=1)
    except Exception as exc:
        return {
            'name': t['name'], 'host': t['host'], 'template': t['template'], 'engine': t['engine'],
            'check_type': t['check_type'], 'audit_claimed_username': t['claimed_username'],
            'audit_claimed_signal': 'error', 'audit_claimed_status': None,
            'audit_claimed_detail': type(exc).__name__ + ': ' + str(exc)[:200],
            'audit_unclaimed_signal': 'not_tested', 'audit_taxonomy': 'error_unverified',
            'audit_accepted': False, 'original_taxonomy': orig_tax, 'consistent': orig_tax == 'error_unverified',
            'elapsed_s': round(time.monotonic() - t0, 2),
        }
    h2 = None
    if getattr(h1, 'signal', '') == 'profile_match':
        try:
            h2 = await um.check_one(client, t['unclaimed_username'], t['template'], timeout=15.0, scan_body=True, meta=meta, retries=1)
        except Exception as exc:
            h2 = None
            # synthesize error outcome for unclaimed
            audit_tax = 'error_unverified'
            accepted = False
            u_sig, u_status, u_detail, u_url, u_hash, u_fetched = 'error', None, type(exc).__name__ + ': ' + str(exc)[:200], '', '', ''
            return {
                'name': t['name'], 'host': t['host'], 'template': t['template'], 'engine': t['engine'],
                'check_type': t['check_type'], 'audit_claimed_username': t['claimed_username'],
                'audit_claimed_signal': h1.signal, 'audit_claimed_status': h1.status,
                'audit_claimed_detail': short(h1.detail, 240), 'audit_claimed_title': short(h1.title, 180),
                'audit_claimed_final_url': short(h1.final_url, 500), 'audit_claimed_description': short(h1.description, 240),
                'audit_claimed_content_sha256': h1.content_sha256 or '', 'audit_claimed_fetched_at': h1.fetched_at or '',
                'audit_unclaimed_username': t['unclaimed_username'], 'audit_unclaimed_signal': u_sig,
                'audit_unclaimed_status': u_status, 'audit_unclaimed_detail': u_detail,
                'audit_taxonomy': audit_tax, 'audit_accepted': accepted, 'original_taxonomy': orig_tax,
                'consistent': orig_tax == audit_tax, 'elapsed_s': round(time.monotonic() - t0, 2),
            }
    c = getattr(h1, 'signal', 'error')
    u = getattr(h2, 'signal', 'not_tested') if h2 is not None else 'not_tested'
    audit_tax = taxonomy_from_signals(c, u)
    return {
        'name': t['name'], 'host': t['host'], 'template': t['template'], 'engine': t['engine'],
        'check_type': t['check_type'], 'audit_claimed_username': t['claimed_username'],
        'audit_claimed_signal': c, 'audit_claimed_status': getattr(h1, 'status', None),
        'audit_claimed_detail': short(getattr(h1, 'detail', ''), 240),
        'audit_claimed_title': short(getattr(h1, 'title', ''), 180),
        'audit_claimed_final_url': short(getattr(h1, 'final_url', ''), 500),
        'audit_claimed_description': short(getattr(h1, 'description', ''), 240),
        'audit_claimed_content_sha256': getattr(h1, 'content_sha256', '') or '',
        'audit_claimed_fetched_at': getattr(h1, 'fetched_at', '') or '',
        'audit_unclaimed_username': t['unclaimed_username'], 'audit_unclaimed_signal': u,
        'audit_unclaimed_status': getattr(h2, 'status', None) if h2 is not None else None,
        'audit_unclaimed_detail': short(getattr(h2, 'detail', ''), 240) if h2 is not None else '',
        'audit_unclaimed_final_url': short(getattr(h2, 'final_url', ''), 500) if h2 is not None else '',
        'audit_unclaimed_title': short(getattr(h2, 'title', ''), 180) if h2 is not None else '',
        'audit_unclaimed_content_sha256': (getattr(h2, 'content_sha256', '') or '') if h2 is not None else '',
        'audit_unclaimed_fetched_at': (getattr(h2, 'fetched_at', '') or '') if h2 is not None else '',
        'audit_taxonomy': audit_tax, 'audit_accepted': audit_tax == 'accepted',
        'original_taxonomy': orig_tax, 'consistent': orig_tax == audit_tax,
        'elapsed_s': round(time.monotonic() - t0, 2),
    }


async def main():
    targets = select_targets()
    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line); done.add(o['name'])
            except Exception:
                pass
    todo = [t for t in targets if t['name'] not in done]
    print(f'audit receipts: targets={len(targets)} done={len(done)} todo={len(todo)}', flush=True)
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
                        res = await audit_one(client, t)
                        async with lock:
                            fh.write(json.dumps(res, ensure_ascii=False) + '\n'); fh.flush()
                            completed += 1
                            counts[res.get('audit_taxonomy', '?')] += 1
                            if completed % 25 == 0 or completed == len(todo):
                                el = time.monotonic() - start
                                rate = completed / el if el > 0 else 0
                                eta = (len(todo) - completed) / rate if rate > 0 else 0
                                msg = f'audit: {completed}/{len(todo)} (total {len(done)+completed}/{len(targets)}) rate={rate:.1f}/s elapsed={el/60:.1f}m eta={eta/60:.1f}m top={counts.most_common(6)}'
                                print(msg, flush=True)
                                try: PROGRESS.write_text(msg, encoding='utf-8')
                                except Exception: pass
                        q.task_done()
                await asyncio.gather(*(worker() for _ in range(conc)))
    # summary
    results = {}
    if OUT.exists():
        for line in OUT.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line); results[o['name']] = o
            except Exception:
                pass
    consistent = sum(1 for o in results.values() if o.get('consistent'))
    conflicts = [o for o in results.values() if not o.get('consistent')]
    summary = {
        'targets': len(targets), 'tested': len(results), 'consistent': consistent,
        'conflicts': len(conflicts), 'audit_taxonomy_counts': dict(collections.Counter(o.get('audit_taxonomy') for o in results.values())),
        'original_taxonomy_counts': dict(collections.Counter(o.get('original_taxonomy') for o in results.values())),
        'conflict_examples': [{'name': o['name'], 'original': o.get('original_taxonomy'), 'audit': o.get('audit_taxonomy'),
                               'audit_claimed_signal': o.get('audit_claimed_signal'), 'audit_claimed_status': o.get('audit_claimed_status'),
                               'audit_detail': o.get('audit_claimed_detail')} for o in conflicts[:60]],
        'conflicts_to_accepted': [o['name'] for o in conflicts if o.get('audit_accepted')],
        'accepted_conflicts_away': [o['name'] for o in conflicts if o.get('original_taxonomy') == 'accepted' and not o.get('audit_accepted')],
    }
    (BASE / 'maigret_audit_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'conflict_examples'}, ensure_ascii=False, indent=1)[:3000])


if __name__ == '__main__':
    asyncio.run(main())
