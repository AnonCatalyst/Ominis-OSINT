"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import os
import collections, json, re, sys, urllib.parse
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = Path(os.environ.get('OMINIS_REPO', str(Path(__file__).resolve().parents[2])))
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
CATALOG = ROOT / 'ominis_src' / 'platform_catalog.json'
ACCEPTED = BASE / 'maigret_accepted_final_input.json'
if not ACCEPTED.exists():
    ACCEPTED = BASE / 'maigret_accepted_new.json'
WRITE = '--write' in sys.argv

catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
base_platforms = list(catalog['platforms'])
accepted = json.loads(ACCEPTED.read_text(encoding='utf-8'))

FORUM_ENGINES = {
    'phpBB/Search', 'phpBB', 'phpBB2/Search', 'Discourse', 'DiscourseJson', 'XenForo',
    'SMF', 'Invision', 'Flarum', 'DLE', 'uCoz', 'Discuz', 'MyBB', 'bbPress',
    'vBulletin', 'Lemmy', 'BuddyPress', 'NodeBB', 'Vanilla', 'Wordpress/Author',
    'MediaWiki', 'MediaWikiJson', 'MediaWikiJson/w', 'MediaWikiJson/wiki',
    'MediaWikiJson/mediawiki',
}
DEV_ENGINES = {'Gitea', 'GitLab'}
SOCIAL_ENGINES = {'Mastodon', 'Misskey'}
VIDEO_ENGINES = {'PeerTube'}

TAG_ORDER = [
    ('forum', 'forum'), ('discussion', 'forum'),
    ('social', 'social'), ('messaging', 'messaging'),
    ('dating', 'dating'), ('crypto', 'crypto'), ('blockchain', 'crypto'),
    ('gaming', 'gaming'), ('game', 'gaming'), ('music', 'music'),
    ('video', 'video'), ('streaming', 'video'), ('news', 'news'),
    ('finance', 'finance'), ('education', 'education'), ('science', 'education'),
    ('shop', 'shop'), ('shopping', 'shop'), ('marketplace', 'shop'),
    ('travel', 'travel'), ('fitness', 'fitness'), ('health', 'health'),
    ('blog', 'blog'), ('professional', 'professional'), ('business', 'professional'),
    ('creative', 'creative'), ('art', 'creative'), ('design', 'creative'),
    ('photography', 'creative'), ('knowledge', 'knowledge'), ('wiki', 'knowledge'),
    ('weather', 'weather'), ('legal', 'legal'), ('hacking', 'hacking'),
    ('security', 'hacking'), ('leak', 'leak'), ('russian', 'russian'),
    ('dev', 'dev'), ('coding', 'dev'), ('tech', 'dev'), ('programming', 'dev'),
]


def map_category(row):
    eng = row.get('engine') or ''
    tags = [str(t).lower() for t in (row.get('tags') or [])]
    if eng in FORUM_ENGINES:
        return 'forum'
    if eng in DEV_ENGINES:
        return 'dev'
    if eng in SOCIAL_ENGINES:
        return 'social'
    if eng in VIDEO_ENGINES:
        return 'video'
    tset = set(tags)
    for tag, cat in TAG_ORDER:
        if tag in tset:
            return cat
    return 'other'


existing_urls = {str(p.get('url') or '').strip().lower() for p in base_platforms}
existing_names = {str(p.get('name') or '').strip().casefold() for p in base_platforms}
added = []
skipped_dupe = 0
for r in accepted:
    url = str(r.get('template') or '').strip()
    if not url or '{u}' not in url or not url.startswith(('http://', 'https://')):
        skipped_dupe += 1
        continue
    key = url.lower()
    if key in existing_urls:
        skipped_dupe += 1
        continue
    name = re.sub(r'\s+', ' ', str(r.get('name') or '').strip())
    if not name:
        name = r.get('host') or 'Unknown'
    if name.casefold() in existing_names:
        name = f"{name} ({r.get('host') or 'site'})"
    n = 2
    base_name = name
    while name.casefold() in existing_names:
        name = f"{base_name} #{n}"; n += 1
    existing_names.add(name.casefold())
    existing_urls.add(key)
    added.append({
        'name': name[:120],
        'url': url,
        'category': map_category(r),
        'search_url': None,
        'group': 'surface',
        'reliable': False,
        # audit-only fields (kept out of the shipped schema)
        '_maigret_name': r.get('name'),
        '_host': r.get('host'),
        '_engine': r.get('engine') or '',
        '_check_type': r.get('check_type') or '',
        '_overlap': r.get('overlap') or '',
    })

# Keep the shipped catalog schema exact; record source in top-level metadata.
merged = base_platforms + [{k: v for k, v in a.items() if not k.startswith('_')} for a in added]

print('base catalog entries:', len(base_platforms))
print('accepted new entries input:', len(accepted))
print('added after dedupe:', len(added), 'skipped duplicates/invalid:', skipped_dupe)
print('merged total:', len(merged))
print('merged unique URL templates:', len({p['url'].lower() for p in merged}))
print('added categories:', collections.Counter(a['category'] for a in added).most_common())
print('added engines:', collections.Counter(a['_engine'] or 'direct' for a in added).most_common(12))
print('added check types:', collections.Counter(a['_check_type'] or '(engine/none)' for a in added).most_common())

if WRITE:
    catalog['source'] = (str(catalog.get('source') or '') +
                         ' + Maigret 2026-12-25 evidence-first validated subset')
    catalog['count'] = len(merged)
    catalog['platforms'] = merged
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    summary = {
        'base_catalog': len(base_platforms),
        'accepted_new': len(accepted),
        'added': len(added),
        'skipped': skipped_dupe,
        'merged_total': len(merged),
        'merged_unique_templates': len({p['url'].lower() for p in merged}),
        'added_categories': dict(collections.Counter(a['category'] for a in added)),
        'added_engines': dict(collections.Counter(a['_engine'] or 'direct' for a in added)),
        'added_check_types': dict(collections.Counter(a['_check_type'] or '(engine/none)' for a in added)),
    }
    (BASE / 'maigret_merge_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    (BASE / 'maigret_added_audit.json').write_text(json.dumps(added, ensure_ascii=False, indent=1), encoding='utf-8')
    print('WROTE', CATALOG)
