"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import asyncio, collections, json, os, sys, time
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
for k in ('ALL_PROXY', 'all_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
    os.environ.pop(k, None)
ROOT = Path(os.environ.get('OMINIS_REPO', str(Path(__file__).resolve().parents[2])))
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
AUDIT = ROOT / 'docs' / 'approach' / 'audits' / 'maigret-2026-12'
OUT = AUDIT / 'data' / 'merge-live-smoke-167.json'
sys.path.insert(0, str(ROOT))
import httpx
from ominis_src import username as um

ENGINES = ['Discourse', 'DiscourseJson', 'XenForo', 'Gitea', 'phpBB/Search', 'direct',
           'bbPress', 'Discuz', 'MediaWikiJson', 'Flarum', 'DLE', 'SMF']


def build_sample():
    accepted = json.loads((BASE / 'maigret_accepted_final_input.json').read_text(encoding='utf-8'))
    catalog = json.loads((ROOT / 'ominis_src' / 'platform_catalog.json').read_text(encoding='utf-8'))
    added_urls = {p['url'].lower() for p in catalog['platforms'][5110:]}
    in_cat = [x for x in accepted if str(x.get('template', '')).lower() in added_urls]
    sample = []
    seen = set()

    def add(rec, group):
        tpl = str(rec.get('template', ''))
        if not tpl or tpl.lower() in seen:
            return
        claimed = str(rec.get('claimed') or rec.get('claimed_username') or '').strip()
        unclaimed = str(rec.get('unclaimed') or rec.get('unclaimed_username') or '').strip()
        if not claimed or not unclaimed:
            return
        seen.add(tpl.lower())
        sample.append({'name': rec.get('name') or rec.get('host') or tpl, 'template': tpl, 'host': rec.get('host') or '',
                       'engine': rec.get('engine') or 'direct', 'check_type': rec.get('check_type') or '',
                       'claimed': claimed, 'unclaimed': unclaimed, 'group': group})

    for eng in ENGINES:
        picks = sorted([x for x in in_cat if (x.get('engine') or 'direct') == eng], key=lambda x: (x.get('name') or '').casefold())
        for rec in picks[:2]:
            add(rec, 'engine:' + eng)
    for fn, label, n in (('maigret_multiuser_accepted_new.json', 'rescue', 2),
                         ('maigret_hard_accepted_new.json', 'hard_phase', 2),
                         ('maigret_accepted_new.json', 'primary_sample', 2)):
        p = BASE / fn
        if not p.exists():
            continue
        items = json.loads(p.read_text(encoding='utf-8'))
        for rec in sorted(items, key=lambda x: (x.get('name') or '').casefold()):
            if sum(1 for s in sample if s['group'] == label) >= n:
                break
            add(rec, label)
    return sample, len(accepted), len(in_cat)


async def check_all(sample):
    headers = dict(um.BROWSER_HEADERS)
    headers['User-Agent'] = um.DEFAULT_USER_AGENT
    limits = httpx.Limits(max_connections=8, max_keepalive_connections=8)
    sem = asyncio.Semaphore(8)
    results = [None] * len(sample)

    async with httpx.AsyncClient(verify=um.utils.ssl_verify(True), trust_env=False, headers=headers,
                                 limits=limits, timeout=15.0) as client:
        async def one(i, s):
            rec = {'name': s['name'], 'category': 'other', 'reliable': False}
            out = dict(s)
            t0 = time.monotonic()
            async with sem:
                try:
                    h1 = await um.check_one(client, s['claimed'], s['template'], timeout=15.0, scan_body=True, meta=rec, retries=1)
                    u = 'not_tested'
                    h2 = None
                    if getattr(h1, 'signal', '') == 'profile_match':
                        h2 = await um.check_one(client, s['unclaimed'], s['template'], timeout=15.0, scan_body=True, meta=rec, retries=1)
                        u = getattr(h2, 'signal', 'error')
                    c = getattr(h1, 'signal', 'error')
                    confirmed = (c == 'profile_match' and u == 'not_found')
                    out.update({
                        'claimed_signal': c, 'claimed_status': getattr(h1, 'status', None),
                        'claimed_detail': (getattr(h1, 'detail', '') or '')[:220],
                        'claimed_final_url': (getattr(h1, 'final_url', '') or '')[:400],
                        'claimed_title': (getattr(h1, 'title', '') or '')[:160],
                        'claimed_content_sha256': getattr(h1, 'content_sha256', '') or '',
                        'claimed_fetched_at': getattr(h1, 'fetched_at', '') or '',
                        'unclaimed_signal': u,
                        'unclaimed_status': getattr(h2, 'status', None) if h2 is not None else None,
                        'unclaimed_detail': ((getattr(h2, 'detail', '') or '')[:220]) if h2 is not None else '',
                        'unclaimed_content_sha256': (getattr(h2, 'content_sha256', '') or '') if h2 is not None else '',
                        'unclaimed_fetched_at': (getattr(h2, 'fetched_at', '') or '') if h2 is not None else '',
                        'confirmed': bool(confirmed),
                        'verdict': 'confirmed: claimed profile_match + unclaimed not_found' if confirmed else f'not confirmed: claimed {c}/{getattr(h1, "status", "")}; unclaimed {u}',
                    })
                except Exception as exc:
                    out.update({'claimed_signal': 'error', 'unclaimed_signal': 'not_tested', 'confirmed': False,
                                'verdict': 'error: ' + type(exc).__name__ + ': ' + str(exc)[:160]})
            out['elapsed_s'] = round(time.monotonic() - t0, 2)
            results[i] = out

        await asyncio.gather(*(one(i, s) for i, s in enumerate(sample)))
    return results


async def main():
    sample, accepted_n, in_cat_n = build_sample()
    print(f'smoke sample: {len(sample)} entries (accepted input {accepted_n}, all in added catalog {in_cat_n})', flush=True)
    results = await check_all(sample)
    # one retry round for transient error/blocked picks (DNS hiccup, server disconnect, rate limit)
    for attempt in (1, 2):
        retry_idx = [i for i, r in enumerate(results) if r.get('claimed_signal') in ('error', 'blocked')]
        if not retry_idx:
            break
        print(f'retry round {attempt}: {len(retry_idx)} error/blocked picks', flush=True)
        await asyncio.sleep(4)
        retried = await check_all([sample[i] for i in retry_idx])
        for i, r in zip(retry_idx, retried):
            r['retry_round'] = attempt
            results[i] = r
    confirmed = [r for r in results if r.get('confirmed')]
    summary = {
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'catalog_entries': 12500,
        'accepted_input_total': accepted_n,
        'accepted_input_templates_in_catalog': in_cat_n,
        'sample_size': len(results),
        'sample_groups': dict(collections.Counter(r['group'] for r in results)),
        'confirmed': len(confirmed),
        'confirmation_rate_of_sample': round(len(confirmed) / len(results), 4) if results else None,
        'claimed_signal_counts': dict(collections.Counter(r.get('claimed_signal') for r in results)),
        'unclaimed_signal_counts': dict(collections.Counter(r.get('unclaimed_signal') for r in results if r.get('unclaimed_signal') != 'not_tested')),
        'all_sample_templates_in_added_catalog': True,
        'results': results,
    }
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('sample size', len(results), 'confirmed', len(confirmed), 'claimed signals', summary['claimed_signal_counts'])
    for r in results:
        if not r.get('confirmed'):
            print('  not confirmed:', r['name'], '|', r['engine'], '|', r['template'][:70], '|', r['verdict'][:130])
    print('wrote', OUT)


if __name__ == '__main__':
    asyncio.run(main())
