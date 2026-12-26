"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import argparse, collections, hashlib, json, os, sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = Path(os.environ.get('OMINIS_REPO', str(Path(__file__).resolve().parents[2])))
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
AUDIT = ROOT / 'docs' / 'approach' / 'audits' / 'maigret-2026-12'
DATA = AUDIT / 'data'
sys.path.insert(0, str(ROOT))

EXPECTED_BASE_SHA = '6a752d78214a18f9ce2b787fe6a58ae46e30fe868060e341e506f3ca19680a37'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()

    backup_path = DATA / 'platform_catalog-base-5110.json'
    catalog_path = ROOT / 'ominis_src' / 'platform_catalog.json'
    base = json.loads(backup_path.read_text(encoding='utf-8'))
    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
    merge = json.loads((DATA / 'merge-summary.json').read_text(encoding='utf-8'))
    base_plats = base['platforms']
    merged_plats = catalog['platforms']
    added = merged_plats[len(base_plats):]
    base_urls = {p['url'].lower() for p in base_plats}
    added_urls = [p['url'].lower() for p in added]
    all_urls = [p['url'].lower() for p in merged_plats]
    schema_keys = {'name', 'url', 'category', 'search_url', 'group', 'reliable'}

    # accepted merge input (when present in the study workdir) — every input template must be in the catalog
    input_path = BASE / 'maigret_accepted_final_input.json'
    input_templates = []
    input_matched = None
    if input_path.exists():
        accepted_in = json.loads(input_path.read_text(encoding='utf-8'))
        input_templates = [str(x.get('template') or '').lower() for x in accepted_in]
        input_matched = len(set(input_templates) & set(added_urls))

    from ominis_src import username as um
    loaded = um.load_catalog()
    platforms_loaded = um.load_platforms()
    base_names = [p['name'].casefold() for p in base_plats]
    added_names = [p['name'].casefold() for p in added]
    merged_names = [p['name'].casefold() for p in merged_plats]
    base_name_dup = collections.Counter(base_names)
    merged_name_dup = collections.Counter(merged_names)
    base_dups = {k: v for k, v in base_name_dup.items() if v > 1}
    merged_dups = {k: v for k, v in merged_name_dup.items() if v > 1}
    catalog_unique_urls = len(set(p['url'] for p in merged_plats))
    # load_platforms() = unique exact catalog templates + legacy urls.txt templates not already in the catalog
    catalog_urls_exact = {p['url'] for p in merged_plats}
    legacy_extra = len([u for u in platforms_loaded if u not in catalog_urls_exact])
    legacy_file_len = len(um._read_template_file(um.DEFAULT_PLATFORMS))

    checks = {
        'base_backup_count': len(base_plats),
        'base_backup_sha256': hashlib.sha256(backup_path.read_bytes()).hexdigest(),
        'base_backup_sha_matches_expected': hashlib.sha256(backup_path.read_bytes()).hexdigest() == EXPECTED_BASE_SHA,
        'base_entries_preserved_exactly': merged_plats[:len(base_plats)] == base_plats,
        'catalog_count_field': catalog.get('count'),
        'merged_entries': len(merged_plats),
        'added_entries': len(added),
        'added_schema_valid': all(set(p) == schema_keys for p in added),
        'added_urls_http_with_u': all(str(p.get('url', '')).startswith(('http://', 'https://')) and '{u}' in str(p.get('url', '')) for p in added),
        'added_urls_unique': len(added_urls) == len(set(added_urls)),
        'added_urls_disjoint_from_base': not (set(added_urls) & base_urls),
        'merged_unique_url_templates': catalog_unique_urls,
        'base_pre_existing_duplicate_names': len(base_dups),
        'added_names_unique': len(added_names) == len(set(added_names)),
        'added_names_disjoint_from_base': not (set(added_names) & set(base_names)),
        'merged_duplicate_names_equal_base_pre_existing': merged_dups == base_dups,
        'loader_catalog_len': len(loaded),
        'loader_catalog_count': um.catalog_count(),
        'loader_load_platforms_len': len(platforms_loaded),
        'legacy_urls_txt_templates': legacy_file_len,
        'legacy_urls_txt_extra_not_in_catalog': legacy_extra,
        'merge_summary_base_catalog': merge.get('base_catalog'),
        'merge_summary_added': merge.get('added'),
        'merge_summary_merged_total': merge.get('merged_total'),
        'merge_summary_unique': merge.get('merged_unique_templates'),
        'merge_summary_skipped': merge.get('skipped'),
        'accepted_input_templates': len(input_templates),
        'accepted_input_templates_in_catalog': input_matched,
        'added_categories': dict(collections.Counter(p['category'] for p in added)),
    }
    boolean_checks = [
        checks['base_backup_sha_matches_expected'],
        checks['base_entries_preserved_exactly'],
        checks['added_schema_valid'],
        checks['added_urls_http_with_u'],
        checks['added_urls_unique'],
        checks['added_urls_disjoint_from_base'],
        checks['added_names_unique'],
        checks['added_names_disjoint_from_base'],
        checks['merged_duplicate_names_equal_base_pre_existing'],
        checks['base_backup_count'] == 5110,
        checks['catalog_count_field'] == checks['merged_entries'] == 12500,
        checks['added_entries'] == 7390,
        checks['merged_unique_url_templates'] == 12322,
        checks['loader_catalog_len'] == checks['loader_catalog_count'] == checks['merged_entries'],
        checks['loader_load_platforms_len'] == checks['merged_unique_url_templates'] + checks['legacy_urls_txt_extra_not_in_catalog'],
        checks['legacy_urls_txt_extra_not_in_catalog'] == checks['legacy_urls_txt_templates'] == 155,
        checks['loader_load_platforms_len'] == 12477,
        checks['merge_summary_base_catalog'] == 5110,
        checks['merge_summary_added'] == checks['added_entries'],
        checks['merge_summary_merged_total'] == checks['merged_entries'],
        checks['merge_summary_unique'] == checks['merged_unique_url_templates'],
        checks['merge_summary_skipped'] == 0,
    ]
    if input_matched is not None:
        boolean_checks.append(checks['accepted_input_templates'] == 7390 and input_matched == 7390)
    checks['ok'] = all(boolean_checks)
    checks['failed_checks'] = [k for k, v in checks.items() if isinstance(v, bool) and not v]
    print(json.dumps(checks, ensure_ascii=False, indent=1))
    if args.write:
        out = DATA / 'merge-integrity-167.json'
        out.write_text(json.dumps(checks, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print('wrote', out)
    if not checks['ok']:
        raise SystemExit('MERGE INTEGRITY CHECK FAILED')


if __name__ == '__main__':
    main()
