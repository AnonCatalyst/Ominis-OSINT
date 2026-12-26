"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import os
import collections, csv, json, sqlite3, sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = Path(os.environ.get('OMINIS_REPO', str(Path(__file__).resolve().parents[2])))
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
SRC = BASE / 'maigret_validation_results_final.csv'
OUT = ROOT / 'docs' / 'approach' / 'audits' / 'maigret-2026-12' / 'negative-dataset'


def tf(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def negative_class(r):
    tax = r.get('taxonomy_bucket') or ''
    if tf(r.get('accepted')) or tax in ('accepted', 'accepted_after_multiuser_rescue'):
        return None
    if tax == 'untestable':
        if tf(r.get('hard_phase_accepted')):
            return None  # validated hard-phase entry is positive, not negative
        if not tf(r.get('hard_phase_attempted')):
            return 'untestable'
        out = r.get('hard_phase_outcome') or ''
        if out == 'rejected':
            return 'hard_phase_rejected'
        if out in ('error', 'error_unverified', 'blocked_unverified'):
            return 'hard_phase_unverified'
        return 'hard_phase_unknown'
    return tax


def main():
    rows = list(csv.DictReader(SRC.open(encoding='utf-8-sig', newline='')))
    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    for r in rows:
        nc = negative_class(r)
        if not nc:
            continue
        rec = {
            'name': r.get('name', ''), 'host': r.get('host', ''), 'template': r.get('template', ''),
            'engine': r.get('engine', ''), 'check_type': r.get('check_type', ''),
            'upstream_disabled': r.get('upstream_disabled', ''), 'overlap': r.get('overlap', ''),
            'negative_class': nc, 'taxonomy_bucket': r.get('taxonomy_bucket', ''),
            'taxonomy_sub_bucket': r.get('taxonomy_sub_bucket', ''),
            'reason_bucket': r.get('reason_bucket', ''), 'reason': r.get('reason', ''),
            'claimed_username': r.get('claimed_username', ''), 'claimed_signal': r.get('claimed_signal', ''),
            'claimed_status': r.get('claimed_status', ''), 'claimed_detail': r.get('claimed_detail', ''),
            'claimed_final_url': r.get('claimed_final_url', ''), 'claimed_title': r.get('claimed_title', ''),
            'claimed_content_sha256': r.get('claimed_content_sha256', ''),
            'claimed_fetched_at': r.get('claimed_fetched_at', ''),
            'unclaimed_username': r.get('unclaimed_username', ''),
            'unclaimed_control_ran': r.get('unclaimed_control_ran', ''),
            'unclaimed_signal': r.get('unclaimed_signal', ''), 'unclaimed_status': r.get('unclaimed_status', ''),
            'unclaimed_detail': r.get('unclaimed_detail', ''), 'unclaimed_final_url': r.get('unclaimed_final_url', ''),
            'unclaimed_content_sha256': r.get('unclaimed_content_sha256', ''),
            'unclaimed_fetched_at': r.get('unclaimed_fetched_at', ''),
            'retried': r.get('retried', ''), 'retry_history': r.get('retry_history', ''),
            'rescue_target': r.get('rescue_target', ''), 'rescue_outcome': r.get('rescue_outcome', ''),
            'rescue_winning_handle': r.get('rescue_winning_handle', ''), 'rescue_reason': r.get('rescue_reason', ''),
            'rescue_alternatives_tried': r.get('rescue_alternatives_tried', ''),
            'rescue_controls_tried': r.get('rescue_controls_tried', ''),
            'audit_taxonomy': r.get('audit_taxonomy', ''), 'audit_consistent': r.get('audit_consistent', ''),
            'audit_conflict': r.get('audit_conflict', ''),
            'untestable_reason': r.get('untestable_reason', ''),
            'hard_phase_attempted': r.get('hard_phase_attempted', ''),
            'hard_phase_attempt_kind': r.get('hard_phase_attempt_kind', ''),
            'hard_phase_outcome': r.get('hard_phase_outcome', ''),
            'hard_phase_claimed_signal': r.get('hard_phase_claimed_signal', ''),
            'hard_phase_claimed_status': r.get('hard_phase_claimed_status', ''),
            'hard_phase_claimed_detail': r.get('hard_phase_claimed_detail', ''),
            'hard_phase_unclaimed_signal': r.get('hard_phase_unclaimed_signal', ''),
            'hard_phase_unclaimed_status': r.get('hard_phase_unclaimed_status', ''),
            'hard_phase_unclaimed_detail': r.get('hard_phase_unclaimed_detail', ''),
            'hard_phase_reason': r.get('hard_phase_reason', ''),
            'hard_phase_note': r.get('hard_phase_note', ''),
            'hard_phase_claimed_content_sha256': r.get('hard_phase_claimed_content_sha256', ''),
            'snapshot': 'maigret-2026-12-25',
            'snapshot_commit': 'bb649b9a',
            'study_version': '1.0',
        }
        records.append(rec)

    # JSONL
    with (OUT / 'NEGATIVE_DATASET.jsonl').open('w', encoding='utf-8') as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    # CSV
    cols = list(records[0].keys()) if records else []
    with (OUT / 'NEGATIVE_DATASET.csv').open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(records)
    # SQLite
    db_path = OUT / 'maigret_negative.sqlite'
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(str(db_path))
    cur = con.cursor()
    cur.execute('CREATE TABLE negative_sources (' + ', '.join(f'"{c}" TEXT' for c in cols) + ')')
    cur.executemany('INSERT INTO negative_sources VALUES (' + ','.join('?' for _ in cols) + ')',
                    [[rec.get(c, '') for c in cols] for rec in records])
    for idx, c in enumerate(('name', 'negative_class', 'reason_bucket', 'check_type', 'engine', 'claimed_status', 'untestable_reason', 'hard_phase_outcome')):
        cur.execute(f'CREATE INDEX idx_neg_{idx} ON negative_sources ("{c}")')
    cur.execute('CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT)')
    meta = {
        'dataset': 'Maigret 2026-12-25 negative-source dataset (non-accepted entries)',
        'snapshot': 'maigret-2026-12-25', 'snapshot_commit': 'bb649b9a',
        'study': 'docs/approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.pdf',
        'note': 'blocked_unverified/error_unverified are UNVERIFIED, not rejected; untestable/hard_phase are separate',
    }
    cur.executemany('INSERT INTO metadata VALUES (?,?)', list(meta.items()))
    con.commit(); con.close()

    # summary
    total_rows = len(rows)
    testable = sum(1 for r in rows if tf(r.get('testable')))
    untestable = total_rows - testable
    class_counts = collections.Counter(r['negative_class'] for r in records)
    reason_counts = collections.Counter(r['reason_bucket'] for r in records)
    summary = {
        'source_csv': str(SRC), 'total_source_rows': total_rows, 'testable': testable, 'untestable': untestable,
        'negative_total': len(records), 'positive_excluded_total': total_rows - len(records),
        'negative_classes': class_counts.most_common(),
        'negative_reason_buckets_top': reason_counts.most_common(40),
        'control_coverage_negative': {
            'unclaimed_control_ran': sum(1 for r in records if tf(r.get('unclaimed_control_ran'))),
            'unclaimed_control_not_run': sum(1 for r in records if not tf(r.get('unclaimed_control_ran'))),
        },
        'notes': [
            'Each row is a non-accepted source. accepted sources (including accepted-but-not-merged overlap/upstream-disabled, and hard-phase accepted) are excluded and remain in the positive/validation dataset.',
            'blocked_unverified and error_unverified are unverified outcomes, NOT rejected evidence.',
            'untestable and hard_phase_* rows are kept in their own negative classes.',
        ],
    }
    (OUT / 'negative_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'negative_reason_buckets_top'}, ensure_ascii=False, indent=1))
    print('top reason buckets:', reason_counts.most_common(12))
    print('wrote', OUT, 'records', len(records))


if __name__ == '__main__':
    main()
