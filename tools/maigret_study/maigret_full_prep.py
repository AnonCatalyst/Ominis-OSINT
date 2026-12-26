"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import os
import json, collections, re, urllib.parse, sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = Path(os.environ.get('OMINIS_REPO', str(Path(__file__).resolve().parents[2])))
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
DATA = BASE / 'maigret' / 'maigret' / 'resources' / 'data.json'
OUT_MANIFEST = BASE / 'maigret_manifest.json'
OUT_UNTESTABLE = BASE / 'maigret_untestable.json'

data = json.loads(DATA.read_text(encoding='utf-8'))
sites = data['sites']; engines = data['engines']
ominis = json.loads((ROOT / 'ominis_src' / 'platform_catalog.json').read_text(encoding='utf-8'))['platforms']

SAFE = re.compile(r'^[A-Za-z0-9._-]+$')

def norm_url(u):
    if not u: return ''
    u = u.strip()
    if not u.startswith(('http://', 'https://')): return ''
    u = re.sub(r'(?<!:)/{2,}', '/', u)
    p = urllib.parse.urlsplit(u)
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path, p.query, ''))

def host_of(u):
    try:
        return urllib.parse.urlsplit(u).netloc.lower().split('@')[-1].split(':')[0]
    except Exception:
        return ''

def strip_www(h):
    return h[4:] if h.startswith('www.') else h

def dedupe_key(t):
    t = (t or '').strip().lower().replace('{username}', '{u}')
    return t.rstrip('/')

ominis_templates = {dedupe_key(p.get('url')) for p in ominis if p.get('url')}
ominis_hosts_nowww = {strip_www(host_of(p.get('url') or '')) for p in ominis}

manifest = []
untestable = []
seen_t = set(); seen_n = set()
for name, raw in sites.items():
    site = dict(raw)
    eff = {}
    eng = site.get('engine')
    if eng:
        e = engines.get(eng)
        if e:
            eff.update(e.get('site') or {})
    eff.update(site)
    template = eff.get('url') or ''
    url_main = eff.get('urlMain') or ''
    subpath = eff.get('urlSubpath') or ''
    resolved = re.sub(r'(?<!:)/{2,}', '/', template.replace('{urlMain}', url_main).replace('{urlSubpath}', subpath))
    claimed = str(site.get('usernameClaimed') or '').strip()
    unclaimed = str(site.get('usernameUnclaimed') or '').strip()
    rec = {
        'name': name,
        'url_main': url_main,
        'template': resolved.replace('{username}', '{u}') if '{username}' in resolved else '',
        'probe_template': resolved,
        'host': '',
        'engine': eng or '',
        'check_type': str(eff.get('checkType') or ('status_code' if not eng else '')).strip(),
        'has_presence': bool(eff.get('presenseStrs')),
        'has_absence': bool(eff.get('absenceStrs')),
        'has_probe': bool(eff.get('urlProbe')),
        'regex': str(eff.get('regexCheck') or ''),
        'protection': eff.get('protection') if isinstance(eff.get('protection'), list) else [],
        'tags': eff.get('tags') if isinstance(eff.get('tags'), list) else [],
        'claimed': claimed,
        'unclaimed': unclaimed,
        'upstream_disabled': bool(site.get('disabled')),
        'source': site.get('source') or '',
        'type': site.get('type') or 'username',
        'request_method': site.get('requestMethod') or '',
        'request_payload': site.get('requestPayload') or {},
        'get_params': eff.get('getParams') or {},
    }
    reason = ''
    if site.get('type') not in (None, '', 'username'):
        reason = 'unsupported_identifier_type'
    elif not template:
        reason = 'missing_template'
    elif '{username}' not in template:
        reason = 'no_username_placeholder'
    elif not resolved.startswith(('http://', 'https://')):
        reason = 'relative_url_without_main'
    elif not claimed or not unclaimed:
        reason = 'missing_test_usernames'
    elif not SAFE.fullmatch(claimed) or not SAFE.fullmatch(unclaimed):
        reason = 'test_handle_outside_ominis_charset'
    elif rec['request_method'] and rec['request_method'].upper() != 'GET':
        reason = 'non_get_request_method'
    elif rec['request_payload']:
        reason = 'request_payload_not_supported'
    elif rec['regex']:
        try:
            if not re.search(rec['regex'], claimed) or not re.search(rec['regex'], unclaimed):
                reason = 'regex_check_rejects_test_handle'
        except re.error:
            reason = 'invalid_regex_check'
    if not reason:
        test_url = resolved.replace('{username}', urllib.parse.quote(claimed, safe=''))
        probe = norm_url(test_url)
        host = host_of(probe)
        if not probe or not host:
            reason = 'invalid_url_after_substitution'
        else:
            rec['host'] = host
            rec['template'] = resolved.replace('{username}', '{u}')
    if reason:
        rec['untestable_reason'] = reason
        untestable.append(rec)
        continue
    # Overlap classification (for merge decision); validation still runs on all testable entries.
    tk = dedupe_key(resolved)
    nk = name.strip().casefold()
    if tk in ominis_templates:
        rec['overlap'] = 'overlap_template'
    elif strip_www(host) in ominis_hosts_nowww:
        rec['overlap'] = 'overlap_host'
    elif tk in seen_t or nk in seen_n:
        rec['overlap'] = 'duplicate_in_maigret'
    else:
        rec['overlap'] = 'new'
    seen_t.add(tk); seen_n.add(nk)
    rec['merge_eligible'] = (rec['overlap'] == 'new' and not rec['upstream_disabled'])
    manifest.append(rec)

OUT_MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
OUT_UNTESTABLE.write_text(json.dumps(untestable, ensure_ascii=False, indent=1), encoding='utf-8')
print('total site keys:', len(sites))
print('testable:', len(manifest), 'untestable:', len(untestable))
print('untestable reasons:', collections.Counter(u['untestable_reason'] for u in untestable).most_common())
print('overlap among testable:', collections.Counter(r['overlap'] for r in manifest).most_common())
print('upstream_disabled among testable:', sum(1 for r in manifest if r['upstream_disabled']))
print('merge_eligible (offline):', sum(1 for r in manifest if r['merge_eligible']))
print('by engine top:', collections.Counter(r['engine'] or 'direct' for r in manifest).most_common(12))
print('upstream disabled untestable:', sum(1 for u in untestable if u['upstream_disabled']))
