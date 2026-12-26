"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import os
import collections, csv, json, sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
PASSES = [('pass1', 'void_9f8a7b6c5d4e2a1b'), ('pass2', 'usr_x7k2m9q4z8v1')]


def load(path):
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


passes = {p: load(BASE / f'maigret_synthetic_{p}.jsonl') for p, _ in PASSES}
summary = {'handles': dict(PASSES), 'passes': {}}
for p, handle in PASSES:
    rows = list(passes[p].values())
    outcomes = collections.Counter(r.get('outcome') for r in rows)
    definitive = [r for r in rows if r.get('outcome') in ('claimed', 'available')]
    claimed = [r for r in definitive if r.get('outcome') == 'claimed']
    by_type = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        by_type[r.get('check_type') or '(none)'][r.get('outcome')] += 1
    by_type_def = {}
    for t, c in by_type.items():
        denom = c.get('claimed', 0) + c.get('available', 0)
        by_type_def[t] = {'claimed': c.get('claimed', 0), 'available': c.get('available', 0),
                          'definitive': denom, 'fp_rate': (c.get('claimed', 0) / denom) if denom else None,
                          'unknown': c.get('unknown', 0), 'transport_error': c.get('transport_error', 0),
                          'skipped_regex': c.get('skipped_regex_check_rejects_synthetic_handle', 0)}
    by_engine = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        by_engine[r.get('engine') or 'direct'][r.get('outcome')] += 1
    eng_def = {}
    for e, c in by_engine.items():
        denom = c.get('claimed', 0) + c.get('available', 0)
        eng_def[e] = {'claimed': c.get('claimed', 0), 'available': c.get('available', 0),
                      'definitive': denom, 'fp_rate': (c.get('claimed', 0) / denom) if denom else None,
                      'total': sum(c.values())}
    error_kinds = collections.Counter(r.get('error_kind') for r in rows if r.get('outcome') == 'unknown')
    notes = collections.Counter()
    for r in claimed:
        notes['handle_in_body' if r.get('handle_in_body') else 'handle_not_in_body'] += 1
        notes['absence_matched' if r.get('withheld_absence') else 'no_absence_match'] += 1
        notes['status_2xx' if r.get('status') and 200 <= int(r['status']) < 300 else 'status_non_2xx'] += 1
    samples = []
    for r in sorted(claimed, key=lambda x: (x.get('check_type') or '', x.get('name') or ''))[:40]:
        samples.append({k: r.get(k) for k in ('name', 'host', 'template', 'probe_url', 'engine', 'check_type',
                                               'status', 'final_url', 'title', 'matched_presence', 'matched_absence',
                                               'handle_in_body', 'handle_in_title', 'body_len')})
    summary['passes'][p] = {
        'handle': handle,
        'total_rows': len(rows),
        'outcomes': outcomes.most_common(),
        'definitive_total': len(definitive),
        'claimed_total': len(claimed),
        'fp_rate_definitive': (len(claimed) / len(definitive)) if definitive else None,
        'by_check_type': dict(sorted(by_type_def.items())),
        'by_engine': dict(sorted(eng_def.items(), key=lambda kv: (-kv[1]['claimed'], -kv[1]['total']))),
        'error_kinds': error_kinds.most_common(),
        'claimed_notes': dict(notes),
        'samples': samples,
    }

# persistent across both passes
if all(passes[p] for p, _ in PASSES):
    both = [n for n in passes['pass1'] if n in passes['pass2']]
    claimed_both = [n for n in both if passes['pass1'][n].get('outcome') == 'claimed' and passes['pass2'][n].get('outcome') == 'claimed']
    claimed_any = [n for n in both if passes['pass1'][n].get('outcome') == 'claimed' or passes['pass2'][n].get('outcome') == 'claimed']
    def_both = [n for n in both if passes['pass1'][n].get('outcome') in ('claimed', 'available') and passes['pass2'][n].get('outcome') in ('claimed', 'available')]
    summary['cross_pass'] = {
        'sites_both_passes': len(both),
        'definitive_both_passes': len(def_both),
        'claimed_both_passes': len(claimed_both),
        'claimed_either_pass': len(claimed_any),
        'persistent_fp_rate': (len(claimed_both) / len(def_both)) if def_both else None,
        'persistent_examples': [{'name': n, 'host': passes['pass1'][n].get('host'), 'check_type': passes['pass1'][n].get('check_type'), 'engine': passes['pass1'][n].get('engine'), 'template': passes['pass1'][n].get('template'), 'title1': passes['pass1'][n].get('title'), 'title2': passes['pass2'][n].get('title'), 'status1': passes['pass1'][n].get('status'), 'status2': passes['pass2'][n].get('status'), 'matched1': passes['pass1'][n].get('matched_presence'), 'matched2': passes['pass2'][n].get('matched_presence')} for n in sorted(claimed_both)[:40]],
    }
    # CSV combined per-site
    csv_path = BASE / 'maigret_synthetic_combined.csv'
    cols = ['name', 'host', 'template', 'engine', 'check_type', 'pass1_outcome', 'pass1_status', 'pass1_error_kind', 'pass1_title', 'pass1_matched_presence', 'pass2_outcome', 'pass2_status', 'pass2_error_kind', 'pass2_title', 'pass2_matched_presence']
    with csv_path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader()
        for n in sorted(set(passes['pass1']) | set(passes['pass2'])):
            a = passes['pass1'].get(n, {}); b = passes['pass2'].get(n, {})
            base = a or b
            w.writerow({'name': n, 'host': base.get('host', ''), 'template': base.get('template', ''),
                        'engine': base.get('engine', ''), 'check_type': base.get('check_type', ''),
                        'pass1_outcome': a.get('outcome', ''), 'pass1_status': a.get('status', ''),
                        'pass1_error_kind': a.get('error_kind', ''), 'pass1_title': a.get('title', ''),
                        'pass1_matched_presence': a.get('matched_presence', ''),
                        'pass2_outcome': b.get('outcome', ''), 'pass2_status': b.get('status', ''),
                        'pass2_error_kind': b.get('error_kind', ''), 'pass2_title': b.get('title', ''),
                        'pass2_matched_presence': b.get('matched_presence', '')})
    summary['combined_csv'] = str(csv_path)

(BASE / 'maigret_synthetic_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({k: summary[k] for k in summary if k != 'passes'}, ensure_ascii=False, indent=1)[:4000])
for p, _ in PASSES:
    s = summary['passes'][p]
    print('---', p, 'rows', s['total_rows'], 'outcomes', s['outcomes'])
    print('  definitive', s['definitive_total'], 'claimed', s['claimed_total'], 'fp_rate', s['fp_rate_definitive'])
    print('  by_check_type:', s['by_check_type'])
