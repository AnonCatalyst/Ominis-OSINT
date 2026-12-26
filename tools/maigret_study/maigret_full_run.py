"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import asyncio, collections, csv, json, os, re, sys, time, urllib.parse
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
PROGRESS = BASE / 'maigret_validation_progress.txt'
PHASE1_DONE = BASE / 'maigret_validation_phase1.done'
RETRY_DONE = BASE / 'maigret_validation_retry.done'


def load_done(path):
    done = set()
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                obj = json.loads(line)
                if obj.get('name'):
                    done.add(obj['name'])
            except Exception:
                pass
    return done


def short(value, n=260):
    text = '' if value is None else str(value)
    return text[:n]


def trunc(s, n):
    s = '' if s is None else str(s)
    return s if len(s) <= n else s[: n - 1] + '…'


def classify(rec, h1, h2):
    """Return (outcome, reason, accepted) for one claimed/unclaimed pair."""
    c = getattr(h1, 'signal', 'error')
    u = getattr(h2, 'signal', 'not_tested') if h2 is not None else 'not_tested'
    if c == 'profile_match':
        if h2 is None:
            return 'rejected_protocol', 'unclaimed check was not run', False
        if u == 'not_found':
            return 'accepted', 'claimed profile_match; unclaimed not_found', True
        if u in ('blocked', 'error'):
            return f'transient_unclaimed_{u}', 'claimed matched but unclaimed check was ' + u, False
        if u == 'profile_match':
            return 'rejected_unclaimed_profile_match', 'claimed and unclaimed handles both matched (soft-404/echo pattern)', False
        if u == 'weak_mention':
            return 'rejected_unclaimed_weak_mention', 'unclaimed handle produced a weak mention', False
        return f'rejected_unclaimed_{u}', 'unclaimed handle returned ' + str(u), False
    if c in ('blocked', 'error'):
        return f'transient_claimed_{c}', 'claimed check was ' + str(c), False
    return f'rejected_claimed_{c}', short(getattr(h1, 'detail', ''), 220), False


def result_record(rec, h1, h2, elapsed, stage):
    outcome, reason, accepted = classify(rec, h1, h2)
    return {
        'name': rec['name'],
        'host': rec['host'],
        'template': rec['template'],
        'engine': rec['engine'],
        'check_type': rec['check_type'],
        'upstream_disabled': rec['upstream_disabled'],
        'overlap': rec['overlap'],
        'merge_eligible': rec['merge_eligible'],
        'stage': stage,
        'claimed_username': rec['claimed'],
        'unclaimed_username': rec['unclaimed'],
        'claimed_signal': getattr(h1, 'signal', 'error'),
        'claimed_status': getattr(h1, 'status', None),
        'claimed_detail': short(getattr(h1, 'detail', ''), 240),
        'claimed_final_url': short(getattr(h1, 'final_url', ''), 500),
        'claimed_title': short(getattr(h1, 'title', ''), 180),
        'claimed_description': short(getattr(h1, 'description', ''), 240),
        'claimed_content_sha256': getattr(h1, 'content_sha256', '') or '',
        'claimed_fetched_at': getattr(h1, 'fetched_at', '') or '',
        'claimed_match': getattr(h1, 'match', '') or '',
        'unclaimed_signal': getattr(h2, 'signal', 'not_tested') if h2 is not None else 'not_tested',
        'unclaimed_status': getattr(h2, 'status', None) if h2 is not None else None,
        'unclaimed_detail': short(getattr(h2, 'detail', ''), 240) if h2 is not None else '',
        'unclaimed_final_url': short(getattr(h2, 'final_url', ''), 500) if h2 is not None else '',
        'unclaimed_description': short(getattr(h2, 'description', ''), 240) if h2 is not None else '',
        'unclaimed_content_sha256': (getattr(h2, 'content_sha256', '') or '') if h2 is not None else '',
        'unclaimed_fetched_at': (getattr(h2, 'fetched_at', '') or '') if h2 is not None else '',
        'unclaimed_match': (getattr(h2, 'match', '') or '') if h2 is not None else '',
        'outcome': outcome,
        'reason': reason,
        'accepted': bool(accepted),
        'elapsed_s': round(elapsed, 2),
    }


def make_meta(rec):
    return {'name': rec['name'], 'category': 'other', 'reliable': False}


async def check_candidate(client, rec, timeout, retries):
    meta = make_meta(rec)
    t0 = time.monotonic()
    try:
        h1 = await um.check_one(client, rec['claimed'], rec['template'], timeout=timeout,
                                scan_body=True, meta=meta, retries=retries)
    except Exception as exc:
        return {
            'name': rec['name'], 'host': rec['host'], 'template': rec['template'],
            'engine': rec['engine'], 'check_type': rec['check_type'],
            'upstream_disabled': rec['upstream_disabled'], 'overlap': rec['overlap'],
            'merge_eligible': rec['merge_eligible'],
            'claimed_username': rec['claimed'], 'unclaimed_username': rec['unclaimed'],
            'claimed_signal': 'error', 'claimed_status': None,
            'claimed_detail': 'check_one exception: ' + type(exc).__name__ + ': ' + short(str(exc), 180),
            'claimed_final_url': '', 'claimed_title': '', 'claimed_match': '',
            'unclaimed_signal': 'not_tested', 'unclaimed_status': None, 'unclaimed_detail': '',
            'unclaimed_final_url': '', 'unclaimed_match': '',
            'outcome': 'transient_claimed_error', 'reason': 'check_one exception',
            'accepted': False, 'elapsed_s': round(time.monotonic() - t0, 2),
        }
    h2 = None
    if getattr(h1, 'signal', '') == 'profile_match':
        try:
            h2 = await um.check_one(client, rec['unclaimed'], rec['template'], timeout=timeout,
                                    scan_body=True, meta=meta, retries=retries)
        except Exception as exc:
            return {
                'name': rec['name'], 'host': rec['host'], 'template': rec['template'],
                'engine': rec['engine'], 'check_type': rec['check_type'],
                'upstream_disabled': rec['upstream_disabled'], 'overlap': rec['overlap'],
                'merge_eligible': rec['merge_eligible'],
                'claimed_username': rec['claimed'], 'unclaimed_username': rec['unclaimed'],
                'claimed_signal': h1.signal, 'claimed_status': h1.status,
                'claimed_detail': short(h1.detail, 240), 'claimed_final_url': short(h1.final_url, 500),
                'claimed_title': short(h1.title, 180), 'claimed_match': h1.match or '',
                'unclaimed_signal': 'error', 'unclaimed_status': None,
                'unclaimed_detail': 'check_one exception: ' + type(exc).__name__ + ': ' + short(str(exc), 180),
                'unclaimed_final_url': '', 'unclaimed_match': '',
                'outcome': 'transient_unclaimed_error', 'reason': 'unclaimed check_one exception',
                'accepted': False, 'elapsed_s': round(time.monotonic() - t0, 2),
            }
    return result_record(rec, h1, h2, time.monotonic() - t0, 'initial')


def write_progress(text):
    try:
        PROGRESS.write_text(text, encoding='utf-8')
    except Exception:
        pass


async def run_phase(records, out_path, done_path, concurrency, timeout, retries, label):
    done = load_done(out_path)
    todo = [r for r in records if r['name'] not in done]
    total = len(records)
    print(f'{label}: total={total} already_done={len(done)} todo={len(todo)} concurrency={concurrency} timeout={timeout}', flush=True)
    write_progress(f'{label}: starting done={len(done)}/{total} todo={len(todo)}')
    if not todo:
        return
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(lambda l, c: None)
    q = asyncio.Queue()
    for r in todo:
        q.put_nowait(r)
    lock = asyncio.Lock()
    counts = collections.Counter()
    start = time.monotonic()
    completed = 0

    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    headers = dict(um.BROWSER_HEADERS)
    headers['User-Agent'] = um.DEFAULT_USER_AGENT
    async with httpx.AsyncClient(verify=um.utils.ssl_verify(True), trust_env=False, headers=headers,
                                 limits=limits, timeout=timeout) as client:
        with out_path.open('a', encoding='utf-8') as fh:
            async def worker():
                nonlocal completed
                while True:
                    try:
                        rec = q.get_nowait()
                    except asyncio.QueueEmpty:
                        return
                    res = await check_candidate(client, rec, timeout, retries)
                    async with lock:
                        fh.write(json.dumps(res, ensure_ascii=False) + '\n')
                        fh.flush()
                        completed += 1
                        counts[res['outcome']] += 1
                        if completed % 25 == 0 or completed == len(todo):
                            elapsed = time.monotonic() - start
                            rate = completed / elapsed if elapsed > 0 else 0
                            remaining = len(todo) - completed
                            eta = remaining / rate if rate > 0 else 0
                            acc = sum(v for k, v in counts.items() if k == 'accepted')
                            msg = (f'{label}: {completed}/{len(todo)} this run (total done {len(done)+completed}/{total}) '
                                   f'rate={rate:.1f}/s elapsed={elapsed/60:.1f}m eta={eta/60:.1f}m accepted={acc} top={counts.most_common(6)}')
                            print(msg, flush=True)
                            write_progress(msg)
                    q.task_done()
            workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
            await asyncio.gather(*workers)
    elapsed = time.monotonic() - start
    print(f'{label}: finished {completed} in {elapsed/60:.1f}m counts={counts.most_common()}', flush=True)
    write_progress(f'{label}: finished {completed} in {elapsed/60:.1f}m counts={counts.most_common()}')


def load_jsonl(path):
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


def is_transient(o):
    """Retry every transient bucket: claimed/unclaimed error OR blocked.

    Per the report gates, blocked and error outcomes are re-run in the retry
    pass; anything still blocked/errored after retry is reported as
    blocked_unverified / error_unverified (never folded into 'rejected').
    """
    c = o.get('claimed_signal'); u = o.get('unclaimed_signal')
    if c in ('blocked', 'error'):
        return True
    if c == 'profile_match' and u in ('blocked', 'error'):
        return True
    return False


def bucket_reason(row):
    o = row.get('outcome') or ''
    d = str(row.get('claimed_detail') or '').strip()
    dl = d.lower()
    if row.get('accepted'):
        return 'Accepted: claimed profile_match + unclaimed not_found'
    if o == 'rejected_claimed_not_found':
        m = re.search(r'returned http (\d+)', dl)
        if m:
            return f'HTTP {m.group(1)} on claimed handle'
        if 'soft 404' in dl or 'soft-404' in dl:
            return 'HTTP 200 soft-404 / missing-page wording'
        if 'login' in dl:
            return 'Login wall / login form (rejected non-profile page)'
        if 'search results' in dl:
            return 'Search results page (rejected non-profile page)'
        if 'redirected to a login/search/utility' in dl:
            return 'Redirected to login/search/utility page'
        if 'javascript' in dl or 'app shell' in dl or 'unsupported-browser' in dl:
            return 'JavaScript/app shell without rendered profile content'
        if 'placeholder' in dl:
            return 'Placeholder/template page'
        if 'generic hosted template' in dl:
            return 'Generic hosted template (no structural evidence)'
        if 'rate limit' in dl or 'maintenance' in dl or 'error page' in dl:
            return 'Rate limit/maintenance/error page (rejected non-profile)'
        if 'parked' in dl:
            return 'Parked/placeholder domain'
        if 'embed' in dl or 'canonical' in dl:
            return 'Embedded missing/utility page'
        if 'no profile evidence' in dl:
            return 'HTTP 200 page with no handle-bound profile evidence'
        if 'rejected non-profile' in dl:
            return 'Other rejected non-profile page'
        return 'Other no-profile-evidence response'
    if o == 'rejected_claimed_weak_mention':
        if 'metadata' in dl:
            return 'HTTP 200 metadata-only echo (weak_mention)'
        if 'visible page text' in dl or 'incidental' in dl:
            return 'HTTP 200 incidental visible mention only (weak_mention)'
        return 'HTTP 200 weak mention only (weak_mention)'
    if 'blocked' in o or row.get('claimed_signal') == 'blocked':
        if 'captcha' in dl:
            return 'Blocked: CAPTCHA challenge'
        if 'bot-protection' in dl or 'bot protection' in dl or 'cloudflare' in dl or 'javascript challenge' in dl:
            return 'Blocked: bot-protection/JS challenge'
        m = re.search(r'http (\d+)', dl)
        if m:
            return f'Blocked: HTTP {m.group(1)} access denied/login/rate limit'
        if 'rate limit' in dl:
            return 'Blocked: rate limited'
        return 'Blocked: ' + d[:80]
    if 'error' in o or row.get('claimed_signal') == 'error':
        if 'timeout' in dl or 'timed out' in dl:
            return 'Error/timeout: request timed out'
        if 'certificate' in dl or 'ssl' in dl:
            return 'Error: TLS/SSL certificate failure'
        if 'getaddrinfo' in dl or 'name or service' in dl:
            return 'Error: DNS resolution failure'
        if '503' in dl:
            return 'Error: HTTP 503 service unavailable'
        if 'connect' in dl or 'connection' in dl:
            return 'Error: connection failure'
        return 'Error: other network/HTTP failure'
    if o == 'rejected_unclaimed_profile_match':
        return 'Rejected: unclaimed handle also matched (soft-404/echo pattern)'
    if o == 'rejected_unclaimed_weak_mention':
        return 'Rejected: unclaimed handle weak_mention'
    if 'unclaimed_blocked' in o:
        return 'Rejected/unconfirmed: unclaimed check blocked'
    if 'unclaimed_error' in o:
        return 'Rejected/unconfirmed: unclaimed check error/timeout'
    if o == 'rejected_protocol':
        return 'Rejected: protocol error'
    return 'Other: ' + o


TAXONOMY_DEFS = [
    ("accepted", "Claimed handle = profile_match AND unclaimed control = not_found; both checks ran. Acceptance requires both conditions."),
    ("rejected_claimed_not_found", "Claimed handle fetch showed no handle-bound profile evidence (non-200/404/soft-404/login/search/app-shell/placeholder or 200 without profile evidence)."),
    ("rejected_claimed_weak_mention", "Claimed handle fetch returned HTTP 200 but only a metadata-only or incidental weak_mention (not a profile)."),
    ("rejected_unclaimed_profile_match", "Claimed handle = profile_match, but the unclaimed control ALSO matched (echo/soft-404 template pattern); rejected."),
    ("rejected_unclaimed_weak_mention", "Claimed handle = profile_match, but the unclaimed control returned weak_mention; unconfirmed and rejected."),
    ("blocked_unverified", "Claimed or unclaimed check hit WAF/CAPTCHA/login/401/403/407/429/999 or bot protection after retry; UNVERIFIED, not counted as rejected."),
    ("error_unverified", "Claimed or unclaimed check hit timeout/TLS/DNS/connection/5xx after retry; UNVERIFIED, not counted as rejected."),
]


def taxonomy_bucket(r):
    c = r.get('claimed_signal')
    u = r.get('unclaimed_signal')
    if c == 'profile_match':
        if u == 'not_found':
            return 'accepted'
        if u == 'profile_match':
            return 'rejected_unclaimed_profile_match'
        if u == 'weak_mention':
            return 'rejected_unclaimed_weak_mention'
        if u == 'blocked':
            return 'blocked_unverified'
        return 'error_unverified'
    if c == 'not_found':
        return 'rejected_claimed_not_found'
    if c == 'weak_mention':
        return 'rejected_claimed_weak_mention'
    if c == 'blocked':
        return 'blocked_unverified'
    if c == 'error':
        return 'error_unverified'
    return 'error_unverified'


def taxonomy_sub_bucket(r):
    c = r.get('claimed_signal')
    u = r.get('unclaimed_signal')
    base = taxonomy_bucket(r)
    if base == 'blocked_unverified':
        return 'blocked_unverified_unclaimed' if c == 'profile_match' else 'blocked_unverified_claimed'
    if base == 'error_unverified':
        return 'error_unverified_unclaimed' if c == 'profile_match' else 'error_unverified_claimed'
    return base


def do_summary():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    untestable = json.loads((BASE / 'maigret_untestable.json').read_text(encoding='utf-8'))
    dedup_path = BASE / 'maigret_dedup_stats.json'
    dedup_stats = json.loads(dedup_path.read_text(encoding='utf-8')) if dedup_path.exists() else {}
    initial = load_jsonl(INITIAL)
    retry = load_jsonl(RETRY)
    missing = [r['name'] for r in manifest if r['name'] not in initial]
    if missing:
        raise SystemExit(f'INCOMPLETE: {len(missing)} manifest entries have no primary result (e.g. {missing[:5]})')
    final_rows = []
    retry_delta = collections.Counter()
    retry_initial_buckets = collections.Counter()
    retry_final_buckets = collections.Counter()
    retried_count = 0
    for rec in manifest:
        name = rec['name']
        base = dict(initial[name])
        initial_tax = taxonomy_bucket(base)
        row = dict(base)
        row['retried'] = False
        row['retry_history'] = ''
        if name in retry:
            rr = retry[name]
            retried_count += 1
            row['retry_history'] = f"initial={base.get('outcome')}; retry={rr.get('outcome')}"
            row['initial_outcome'] = base.get('outcome')
            row['initial_claimed_signal'] = base.get('claimed_signal')
            row['initial_unclaimed_signal'] = base.get('unclaimed_signal')
            for k in ('claimed_signal', 'claimed_status', 'claimed_detail', 'claimed_final_url', 'claimed_title',
                      'claimed_match', 'claimed_description', 'claimed_content_sha256', 'claimed_fetched_at',
                      'unclaimed_signal', 'unclaimed_status', 'unclaimed_detail', 'unclaimed_final_url',
                      'unclaimed_match', 'unclaimed_description', 'unclaimed_content_sha256', 'unclaimed_fetched_at',
                      'outcome', 'reason', 'accepted', 'elapsed_s'):
                if k in rr:
                    row[k] = rr.get(k)
            row['retried'] = True
        row['name'] = rec['name']; row['host'] = rec['host']; row['template'] = rec['template']
        row['engine'] = rec['engine']; row['check_type'] = rec['check_type']
        row['upstream_disabled'] = rec['upstream_disabled']; row['overlap'] = rec['overlap']
        row['merge_eligible'] = rec['merge_eligible']; row['tags'] = rec['tags']
        row['protection'] = rec['protection']; row['claimed_username'] = rec['claimed']; row['unclaimed_username'] = rec['unclaimed']
        row['taxonomy_bucket'] = taxonomy_bucket(row)
        row['taxonomy_sub_bucket'] = taxonomy_sub_bucket(row)
        row['accepted'] = row['taxonomy_bucket'] == 'accepted'
        row['claimed_profile_match'] = row.get('claimed_signal') == 'profile_match'
        row['unclaimed_control_ran'] = row.get('unclaimed_signal') not in (None, '', 'not_tested')
        if row['retried']:
            final_tax = row['taxonomy_bucket']
            retry_delta[(initial_tax, final_tax)] += 1
            retry_initial_buckets[initial_tax] += 1
            retry_final_buckets[final_tax] += 1
        final_rows.append(row)

    if len(final_rows) + len(untestable) != len(manifest) + len(untestable):
        raise SystemExit('row count mismatch')
    if len(final_rows) != 29484 or len(manifest) + len(untestable) != 30130:
        print(f'WARNING: expected 29484 testable + 646 untestable = 30130; got {len(final_rows)} + {len(untestable)}')

    # CSV of all testable results incl untestable rows
    csv_path = BASE / 'maigret_validation_results.csv'
    cols = ['name', 'host', 'template', 'engine', 'check_type', 'upstream_disabled', 'overlap', 'merge_eligible',
            'testable', 'untestable_reason', 'claimed_username', 'unclaimed_username',
            'claimed_signal', 'claimed_status', 'unclaimed_signal', 'unclaimed_status',
            'claimed_profile_match', 'unclaimed_control_ran',
            'outcome', 'taxonomy_bucket', 'taxonomy_sub_bucket', 'reason_bucket', 'reason', 'accepted', 'accepted_for_merge',
            'retried', 'retry_history', 'claimed_detail', 'claimed_final_url', 'claimed_title',
            'unclaimed_detail', 'unclaimed_final_url', 'unclaimed_title',
            'claimed_content_sha256', 'claimed_fetched_at', 'unclaimed_content_sha256', 'unclaimed_fetched_at']
    accepted_rows = []
    bucket_counts = collections.Counter()
    taxonomy_counts = collections.Counter()
    taxonomy_sub = collections.Counter()
    with csv_path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in final_rows:
            r['accepted_for_merge'] = bool(r.get('accepted') and r.get('merge_eligible'))
            r['testable'] = True
            r['untestable_reason'] = ''
            r['reason_bucket'] = bucket_reason(r)
            if r['accepted'] and not r['accepted_for_merge']:
                r['reason_bucket'] = ('Accepted (not merged): already covered by Ominis catalog'
                                      if r.get('overlap') != 'new' else
                                      'Accepted (not merged): disabled upstream in Maigret')
            bucket_counts[r['reason_bucket']] += 1
            taxonomy_counts[r['taxonomy_bucket']] += 1
            taxonomy_sub[r['taxonomy_sub_bucket']] += 1
            w.writerow({k: r.get(k, '') for k in cols})
            if r['accepted_for_merge']:
                accepted_rows.append(r)
        untestable_buckets = collections.Counter()
        for u in untestable:
            b = 'Not testable: ' + u['untestable_reason']
            bucket_counts[b] += 1
            untestable_buckets[u['untestable_reason']] += 1
            w.writerow({'name': u['name'], 'host': u.get('host', ''), 'template': u.get('template', ''),
                        'engine': u.get('engine', ''), 'check_type': u.get('check_type', ''),
                        'upstream_disabled': u['upstream_disabled'], 'overlap': '', 'merge_eligible': False,
                        'testable': False, 'untestable_reason': u['untestable_reason'], 'reason_bucket': b,
                        'taxonomy_bucket': 'untestable', 'taxonomy_sub_bucket': 'untestable_' + u['untestable_reason'],
                        'claimed_username': u.get('claimed', ''), 'unclaimed_username': u.get('unclaimed', ''),
                        'accepted': False, 'accepted_for_merge': False, 'retried': False})
    (BASE / 'maigret_accepted_new.json').write_text(json.dumps(accepted_rows, ensure_ascii=False, indent=1), encoding='utf-8')

    final_outcomes = collections.Counter(r.get('outcome') for r in final_rows)
    init_outcomes = collections.Counter(r.get('initial_outcome', r.get('outcome')) for r in final_rows)
    accepted_all = [r for r in final_rows if r.get('accepted')]
    claimed_pm = [r for r in final_rows if r.get('claimed_profile_match')]
    unclaimed_ran = [r for r in final_rows if r.get('unclaimed_control_ran')]
    unclaimed_outcomes = collections.Counter(r.get('unclaimed_signal') for r in claimed_pm)
    by_engine = collections.defaultdict(lambda: collections.Counter())
    for r in final_rows:
        by_engine[r.get('engine') or 'direct'][r.get('taxonomy_bucket')] += 1

    retry_moved_accepted = sum(v for (a, b), v in retry_delta.items() if b == 'accepted')
    retry_moved_rejected = sum(v for (a, b), v in retry_delta.items() if b.startswith('rejected_'))
    retry_stayed_blocked = sum(v for (a, b), v in retry_delta.items() if b == 'blocked_unverified')
    retry_stayed_error = sum(v for (a, b), v in retry_delta.items() if b == 'error_unverified')
    closure_total = len(final_rows) + len(untestable)
    closure_ok = (closure_total == 30130 and sum(taxonomy_counts.values()) == len(final_rows) and sum(untestable_buckets.values()) == len(untestable))

    summary = {
        'maigret_total_site_keys': closure_total,
        'testable': len(final_rows),
        'untestable': len(untestable),
        'dedup': dedup_stats,
        'untestable_reasons': untestable_buckets.most_common(),
        'taxonomy_definitions': TAXONOMY_DEFS,
        'taxonomy_counts': taxonomy_counts.most_common(),
        'taxonomy_subcounts': taxonomy_sub.most_common(),
        'outcome_counts': final_outcomes.most_common(),
        'initial_outcomes': init_outcomes.most_common(),
        'final_reason_buckets': bucket_counts.most_common(),
        'retry_delta': [[a, b, v] for (a, b), v in sorted(retry_delta.items(), key=lambda kv: (-kv[1], kv[0]))],
        'retry_summary': {
            'retried': retried_count,
            'initial_buckets_of_retried': dict(retry_initial_buckets),
            'final_buckets_of_retried': dict(retry_final_buckets),
            'moved_to_accepted': retry_moved_accepted,
            'moved_to_rejected': retry_moved_rejected,
            'stayed_blocked_unverified': retry_stayed_blocked,
            'stayed_error_unverified': retry_stayed_error,
        },
        'control_coverage': {
            'testable_total': len(final_rows),
            'claimed_profile_match_total': len(claimed_pm),
            'claimed_profile_match_pct_testable': len(claimed_pm) / len(final_rows) if final_rows else None,
            'unclaimed_control_ran': len(unclaimed_ran),
            'unclaimed_control_not_run': len(final_rows) - len(unclaimed_ran),
            'unclaimed_control_coverage_pct_testable': len(unclaimed_ran) / len(final_rows) if final_rows else None,
            'unclaimed_outcomes_among_claimed_profile_match': dict(unclaimed_outcomes),
            'accepted_both_checks': sum(1 for r in claimed_pm if r.get('unclaimed_signal') == 'not_found'),
        },
        'accepted_total': len(accepted_all),
        'accepted_overlap': sum(1 for r in accepted_all if r.get('overlap') != 'new'),
        'accepted_upstream_disabled': sum(1 for r in accepted_all if r.get('upstream_disabled')),
        'accepted_new_merge_eligible': len(accepted_rows),
        'accepted_new_by_engine': collections.Counter(r.get('engine') or 'direct' for r in accepted_rows).most_common(),
        'accepted_new_by_check_type': collections.Counter(r.get('check_type') or '(engine/none)' for r in accepted_rows).most_common(),
        'accepted_new_unique_hosts': len({r['host'] for r in accepted_rows}),
        'upstream_disabled_testable': sum(1 for r in manifest if r['upstream_disabled']),
        'upstream_disabled_untestable': sum(1 for u in untestable if u['upstream_disabled']),
        'overlap_testable': collections.Counter(r['overlap'] for r in manifest).most_common(),
        'merge_eligible_offline': sum(1 for r in manifest if r['merge_eligible']),
        'retried': retried_count,
        'retry_rescued': retry_moved_accepted,
        'closure': {'testable_plus_untestable': closure_total, 'taxonomy_sum': sum(taxonomy_counts.values()),
                    'untestable_sum': sum(untestable_buckets.values()), 'closed': closure_ok},
        'results_csv': str(csv_path),
        'accepted_json': str(BASE / 'maigret_accepted_new.json'),
    }
    (BASE / 'maigret_validation_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if not closure_ok:
        raise SystemExit('CLOSURE GATE FAILED')


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'phase1'
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    if mode == 'phase1':
        conc = int(sys.argv[2]) if len(sys.argv) > 2 else 40
        to = float(sys.argv[3]) if len(sys.argv) > 3 else 10.0
        asyncio.run(run_phase(manifest, INITIAL, PHASE1_DONE, concurrency=conc, timeout=to, retries=0, label='phase1'))
        PHASE1_DONE.write_text('done\n', encoding='utf-8')
    elif mode == 'retry':
        initial = load_jsonl(INITIAL)
        transient = [r for r in manifest if r['name'] in initial and is_transient(initial[r['name']])]
        print(f'retry candidates: {len(transient)}')
        rconc = int(sys.argv[2]) if len(sys.argv) > 2 else 24
        rto = float(sys.argv[3]) if len(sys.argv) > 3 else 12.0
        asyncio.run(run_phase(transient, RETRY, RETRY_DONE, concurrency=rconc, timeout=rto, retries=1, label='retry'))
        RETRY_DONE.write_text('done\n', encoding='utf-8')
    elif mode == 'summary':
        do_summary()
    else:
        raise SystemExit('unknown mode')


if __name__ == '__main__':
    main()
