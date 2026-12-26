"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import asyncio, collections, json, os, re, sys, time, urllib.parse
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

DATA = BASE / 'maigret' / 'maigret' / 'resources' / 'data.json'
UNTESTABLE = BASE / 'maigret_untestable.json'
OUT = BASE / 'maigret_hard_results.jsonl'
PROGRESS = BASE / 'maigret_hard_progress.txt'
ACCEPTED_OUT = BASE / 'maigret_hard_accepted_new.json'

data = json.loads(DATA.read_text(encoding='utf-8'))
raw_sites = data['sites']; engines = data['engines']
untestable = json.loads(UNTESTABLE.read_text(encoding='utf-8'))
catalog = json.loads((ROOT / 'ominis_src' / 'platform_catalog.json').read_text(encoding='utf-8'))['platforms']

SAFE = re.compile(r'^[A-Za-z0-9._-]+$')
REPLACEMENT_UNCLAIMED = {
    'Nextcloud Forum': 'voidkq7x2m9z4v8p1',
    'Tuna': 'voidkq7x2m9z4v8p1',
    'Realmeye': 'voidkqzxv',
    'BinarySearch': 'voidkq7x2m9z4v',
}
# regex-compliant unclaimed fallbacks by entry name (verified against each regex below)
REGEX_COMPLIANT = {
    'Nextcloud Forum': re.compile(r'^(?![.-])[a-zA-Z0-9_.-]{3,20}$'),
    'Tuna': re.compile(r'^[a-z0-9]{4,40}$'),
    'Realmeye': re.compile(r'^[a-zA-Z]+$'),
    'BinarySearch': re.compile(r'^[a-zA-Z0-9-_]{1,15}$'),
}

_orig_profile_url = um.profile_url


def quoted_profile_url(base, username):
    """Ominis profile_url with percent-encoding of the substituted handle.

    ASCII usernames are unchanged; unicode/spaces/punctuation are encoded so
    the HTTP request is valid. Evidence matching still compares the raw handle
    against the returned page.
    """
    base = base.strip()
    if not base:
        raise ValueError('empty platform URL')
    q = urllib.parse.quote(username, safe='')
    if '{username}' in base:
        return base.replace('{username}', q)
    if '{u}' in base:
        return base.replace('{u}', q)
    return _orig_profile_url(base, username)


def host_of(u):
    try:
        return urllib.parse.urlsplit(u).netloc.lower().split('@')[-1].split(':')[0]
    except Exception:
        return ''


def strip_www(h):
    return h[4:] if h.startswith('www.') else h


ominis_templates = {str(p.get('url') or '').strip().lower() for p in catalog}
ominis_hosts = {strip_www(host_of(p.get('url') or '')) for p in catalog}


def resolve_eff(name):
    raw = dict(raw_sites.get(name) or {})
    eff = {}
    eng = raw.get('engine')
    if eng and eng in engines:
        eff.update(engines[eng].get('site') or {})
    eff.update(raw)
    return eff


def build_attempt(rec):
    reason = rec.get('untestable_reason') or ''
    name = rec['name']
    eff = resolve_eff(name)
    url_main = eff.get('urlMain') or ''
    subpath = eff.get('urlSubpath') or ''
    template = eff.get('url') or ''
    t = re.sub(r'(?<!:)/{2,}', '/', template.replace('{urlMain}', url_main).replace('{urlSubpath}', subpath))
    claimed = str(eff.get('usernameClaimed') or '').strip()
    unclaimed = str(eff.get('usernameUnclaimed') or '').strip()
    attempt_kind = reason
    probe_template = ''
    note = ''
    if reason == 'test_handle_outside_ominis_charset':
        probe_template = t.replace('{username}', '{u}')
        note = 'percent-encoded handle URL; raw handle used for page evidence matching'
    elif reason == 'unsupported_identifier_type':
        if t.startswith(('http://', 'https://')) and '{username}' in t:
            probe_template = t.replace('{username}', '{u}')
            note = f"tested supplied identifier-type handle (Maigret type={eff.get('type') or rec.get('type') or ''})"
        else:
            note = 'no HTTP(S) template with username placeholder'
    elif reason == 'non_get_request_method':
        if t.startswith(('http://', 'https://')) and '{username}' in t:
            probe_template = t.replace('{username}', '{u}')
            note = f"GET fallback attempted for Maigret requestMethod={eff.get('requestMethod') or rec.get('request_method') or ''}"
        else:
            note = 'no GET-usable HTTP(S) template'
    elif reason == 'relative_url_without_main':
        if '{username}' in t and t.startswith('{username}.'):
            probe_template = 'https://' + t.replace('{username}', '{u}')
            note = 'prefixed https:// to relative domain template'
        else:
            note = 'relative template without a resolvable host'
    elif reason == 'no_username_placeholder':
        if t.startswith(('http://', 'https://')):
            probe_template = t.rstrip('/') + '/{u}'
            note = 'fallback path append attempted (template had no username placeholder)'
        else:
            note = 'no placeable template'
    elif reason == 'regex_check_rejects_test_handle':
        if t.startswith(('http://', 'https://')) and '{username}' in t:
            probe_template = t.replace('{username}', '{u}')
            rg = eff.get('regexCheck') or rec.get('regex') or ''
            new_unclaimed = REPLACEMENT_UNCLAIMED.get(name, 'voidkq7x2m9z4v8p1')
            try:
                ok = re.search(rg, new_unclaimed) is not None if rg else True
            except re.error:
                ok = False
            if ok:
                unclaimed = new_unclaimed
                note = f"kept supplied claimed handle; regenerated regex-compliant unclaimed handle {new_unclaimed} (regex={rg})"
            else:
                note = 'could not generate regex-compliant unclaimed handle'
        else:
            note = 'no resolvable template'
    elif reason == 'missing_test_usernames':
        note = 'Maigret entry supplies no claimed/unclaimed test usernames; positive validation impossible'
    else:
        note = 'unknown untestable reason'
    return {
        'name': name, 'reason': reason, 'attempt_kind': attempt_kind,
        'probe_template': probe_template, 'claimed': claimed, 'unclaimed': unclaimed,
        'engine': eff.get('engine') or rec.get('engine') or '',
        'check_type': str(eff.get('checkType') or rec.get('check_type') or ('status_code' if not eff.get('engine') else '')),
        'upstream_disabled': bool(eff.get('disabled')),
        'tags': eff.get('tags') if isinstance(eff.get('tags'), list) else [],
        'host': host_of(probe_template.replace('{u}', urllib.parse.quote(claimed or 'x', safe=''))) if probe_template else '',
        'note': note,
    }


def classify_accept(h1, h2):
    """Return (accepted, reason, outcome) using the same taxonomy as the primary pass.

    blocked/errored checks are UNVERIFIED, never folded into rejected.
    """
    c = getattr(h1, 'signal', 'error')
    if c == 'blocked':
        return False, f'claimed blocked/{getattr(h1, "status", "")}: {getattr(h1, "detail", "")}', 'blocked_unverified'
    if c == 'error':
        return False, f'claimed error/{getattr(h1, "status", "")}: {getattr(h1, "detail", "")}', 'error_unverified'
    if c != 'profile_match':
        return False, f'claimed {c}/{getattr(h1, "status", "")}: {getattr(h1, "detail", "")}', 'rejected'
    if h2 is None:
        return False, 'unclaimed check not run', 'error_unverified'
    u = getattr(h2, 'signal', 'error')
    if u == 'not_found':
        return True, 'claimed profile_match; unclaimed not_found', 'accepted'
    if u == 'blocked':
        return False, f'unclaimed blocked/{getattr(h2, "status", "")}: {getattr(h2, "detail", "")}', 'blocked_unverified'
    if u == 'error':
        return False, f'unclaimed error/{getattr(h2, "status", "")}: {getattr(h2, "detail", "")}', 'error_unverified'
    return False, f'unclaimed {u}/{getattr(h2, "status", "")}: {getattr(h2, "detail", "")}', 'rejected'


async def check_one(client, att):
    rec = {'name': att['name'], 'category': 'other', 'reliable': False}
    t0 = time.monotonic()
    if not att['probe_template'] or not att['claimed']:
        return dict(att, attempted=False, outcome='not_attempted', accepted=False, reason=att['note'], elapsed_s=0)
    try:
        h1 = await um.check_one(client, att['claimed'], att['probe_template'], timeout=15.0, scan_body=True, meta=rec, retries=1)
        h2 = None
        if getattr(h1, 'signal', '') == 'profile_match' and att['unclaimed']:
            h2 = await um.check_one(client, att['unclaimed'], att['probe_template'], timeout=15.0, scan_body=True, meta=rec, retries=1)
        accepted, reason, outcome = classify_accept(h1, h2)
        return dict(att, attempted=True,
                    probe_url_claimed=getattr(h1, 'final_url', ''),
                    claimed_signal=getattr(h1, 'signal', 'error'), claimed_status=getattr(h1, 'status', None),
                    claimed_detail=(getattr(h1, 'detail', '') or '')[:260],
                    claimed_title=(getattr(h1, 'title', '') or '')[:180],
                    claimed_final_url=(getattr(h1, 'final_url', '') or '')[:500],
                    claimed_content_sha256=getattr(h1, 'content_sha256', ''),
                    claimed_fetched_at=getattr(h1, 'fetched_at', '') or '',
                    unclaimed_signal=getattr(h2, 'signal', 'not_tested') if h2 is not None else 'not_tested',
                    unclaimed_status=getattr(h2, 'status', None) if h2 is not None else None,
                    unclaimed_detail=((getattr(h2, 'detail', '') or '')[:260]) if h2 is not None else '',
                    unclaimed_final_url=((getattr(h2, 'final_url', '') or '')[:500]) if h2 is not None else '',
                    unclaimed_content_sha256=(getattr(h2, 'content_sha256', '') if h2 is not None else ''),
                    unclaimed_fetched_at=(getattr(h2, 'fetched_at', '') or '') if h2 is not None else '',
                    outcome=outcome, accepted=bool(accepted),
                    reason=reason, elapsed_s=round(time.monotonic() - t0, 2))
    except Exception as exc:
        return dict(att, attempted=True, claimed_signal='error', outcome='error_unverified',
                    accepted=False, reason=type(exc).__name__ + ': ' + str(exc)[:200],
                    elapsed_s=round(time.monotonic() - t0, 2))


async def main():
    attempts = [build_attempt(r) for r in untestable]
    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line); done.add(o['name'])
            except Exception:
                pass
    todo = [a for a in attempts if a['name'] not in done]
    print(f'hard-phase: total untestable={len(attempts)} done={len(done)} todo={len(todo)}', flush=True)
    if todo:
        conc = 24
        limits = httpx.Limits(max_connections=conc, max_keepalive_connections=conc)
        headers = dict(um.BROWSER_HEADERS); headers['User-Agent'] = um.DEFAULT_USER_AGENT
        q = asyncio.Queue()
        for a in todo:
            q.put_nowait(a)
        lock = asyncio.Lock(); counts = collections.Counter(); completed = 0; start = time.monotonic()
        old = um.profile_url
        um.profile_url = quoted_profile_url
        try:
            async with httpx.AsyncClient(verify=um.utils.ssl_verify(True), trust_env=False, headers=headers, limits=limits, timeout=15.0) as client:
                with OUT.open('a', encoding='utf-8') as fh:
                    async def worker():
                        nonlocal completed
                        while True:
                            try:
                                att = q.get_nowait()
                            except asyncio.QueueEmpty:
                                return
                            res = await check_one(client, att)
                            async with lock:
                                fh.write(json.dumps(res, ensure_ascii=False) + '\n'); fh.flush()
                                completed += 1
                                counts[res.get('outcome', '?')] += 1
                                if completed % 10 == 0 or completed == len(todo):
                                    msg = f'hard-phase: {completed}/{len(todo)} outcomes={counts.most_common()}'
                                    print(msg, flush=True)
                                    try: PROGRESS.write_text(msg, encoding='utf-8')
                                    except Exception: pass
                            q.task_done()
                    await asyncio.gather(*(worker() for _ in range(conc)))
        finally:
            um.profile_url = old
    # build accepted list for merge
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
        tpl = o.get('probe_template') or ''
        host = o.get('host') or ''
        overlap = 'new'
        if tpl.lower() in ominis_templates:
            overlap = 'overlap_template'
        elif strip_www(host) in ominis_hosts:
            overlap = 'overlap_host'
        if overlap != 'new' or o.get('upstream_disabled'):
            continue
        accepted_new.append({
            'name': o['name'], 'template': tpl, 'host': host, 'engine': o.get('engine') or '',
            'check_type': o.get('check_type') or '', 'claimed': o.get('claimed') or '',
            'unclaimed': o.get('unclaimed') or '', 'tags': o.get('tags') or [],
            'protection': [], 'upstream_disabled': False, 'overlap': overlap, 'merge_eligible': True,
            'hard_phase_reason': o.get('reason') or '', 'hard_phase_attempt': o.get('attempt_kind') or '',
        })
    ACCEPTED_OUT.write_text(json.dumps(accepted_new, ensure_ascii=False, indent=1), encoding='utf-8')
    summary = {
        'total_untestable_entries': len(attempts),
        'by_reason': dict(collections.Counter(a['reason'] for a in attempts)),
        'attempted': sum(1 for o in results.values() if o.get('attempted')),
        'accepted_total': sum(1 for o in results.values() if o.get('accepted')),
        'accepted_new_merge_eligible': len(accepted_new),
        'outcomes': dict(collections.Counter(o.get('outcome') for o in results.values())),
        'by_reason_results': {r: dict(collections.Counter(o.get('outcome') for o in results.values() if o.get('attempt_kind') == r)) for r in sorted({a['reason'] for a in attempts})},
    }
    (BASE / 'maigret_hard_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    asyncio.run(main())
