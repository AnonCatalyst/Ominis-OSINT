"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import os
import collections, csv, json, re, sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
def tf(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def load_jsonl(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            try:
                o = json.loads(line)
                if o.get('name'):
                    out[o['name']] = o
            except Exception:
                pass
    return out


def load_json(path, default=None):
    p = Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default


def taxonomy_bucket(c, u):
    if c == 'profile_match':
        if u == 'not_found': return 'accepted'
        if u == 'profile_match': return 'rejected_unclaimed_profile_match'
        if u == 'weak_mention': return 'rejected_unclaimed_weak_mention'
        if u == 'blocked': return 'blocked_unverified'
        return 'error_unverified'
    if c == 'not_found': return 'rejected_claimed_not_found'
    if c == 'weak_mention': return 'rejected_claimed_weak_mention'
    if c == 'blocked': return 'blocked_unverified'
    return 'error_unverified'


def bucket_reason(row):
    """Same reason-bucket family as maigret_full_run.py (used for audit-reconciled rows)."""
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
    return 'Other: ' + o


def audit_reason_bucket(a):
    tax_ = a.get('audit_taxonomy') or ''
    c = a.get('audit_claimed_signal') or ''
    u = a.get('audit_unclaimed_signal') or ''
    cd = a.get('audit_claimed_detail') or ''
    ud = a.get('audit_unclaimed_detail') or ''
    if tax_ in ('blocked_unverified', 'error_unverified') and c == 'profile_match' and ud:
        d = ud
    else:
        d = cd or ud
    fake = {'outcome': tax_, 'claimed_detail': d, 'claimed_signal': c,
            'accepted': tax_ in ('accepted', 'accepted_after_multiuser_rescue')}
    return bucket_reason(fake)


EVIDENCE_KEYS = ('claimed_username', 'unclaimed_username', 'claimed_signal', 'claimed_status',
                 'claimed_detail', 'claimed_final_url', 'claimed_title', 'claimed_content_sha256', 'claimed_fetched_at',
                 'unclaimed_signal', 'unclaimed_status', 'unclaimed_detail', 'unclaimed_final_url', 'unclaimed_title',
                 'unclaimed_content_sha256', 'unclaimed_fetched_at')


def s_or_empty(v):
    return '' if v is None else str(v)


def main():
    base_csv = BASE / 'maigret_validation_results.csv'
    rows = list(csv.DictReader(base_csv.open(encoding='utf-8-sig', newline='')))
    for r in rows:
        r.setdefault('testable', 'False')
    primary_summary = load_json(BASE / 'maigret_validation_summary.json', {})
    multiuser = load_jsonl(BASE / 'maigret_multiuser_results.jsonl')
    multiuser_summary = load_json(BASE / 'maigret_multiuser_summary.json', {})
    audit = load_jsonl(BASE / 'maigret_audit_results.jsonl')
    audit_summary = load_json(BASE / 'maigret_audit_summary.json', {})
    hard = load_jsonl(BASE / 'maigret_hard_results.jsonl')
    hard_summary = load_json(BASE / 'maigret_hard_summary.json', {})
    hard_accepted_new = load_json(BASE / 'maigret_hard_accepted_new.json', [])
    accepted_primary_new = load_json(BASE / 'maigret_accepted_new.json', [])
    accepted_rescue_new = load_json(BASE / 'maigret_multiuser_accepted_new.json', [])
    dedup_stats = load_json(BASE / 'maigret_dedup_stats.json', {})
    manifest = {x['name']: x for x in load_json(BASE / 'maigret_manifest.json', [])}
    hard_accepted_new_names = {x['name'] for x in hard_accepted_new}

    # ------------------------------------------------------------------ rows
    final_tax = collections.Counter()
    pre_audit_tax = collections.Counter()
    testable_rows = 0
    untestable_rows = 0
    accepted_primary = 0
    accepted_rescue = 0
    audit_tested = 0
    audit_consistent = 0
    audit_gained_accepted = 0        # audited rows, pre-audit non-accepted -> audit accepted (not rescue-precedence)
    audit_gained_accepted_rescue = 0  # rescue-accepted rows whose original claimed handle audit-accepted too
    audit_lost_accepted = 0          # audited rows, pre-audit accepted -> audit non-accepted

    for r in rows:
        if not tf(r.get('testable')):
            untestable_rows += 1
            name = r.get('name', '')
            r['original_taxonomy_bucket'] = 'untestable'
            r['pre_audit_taxonomy_bucket'] = 'untestable'
            r['pre_rescue_taxonomy_bucket'] = 'untestable'
            r['hard_phase_attempted'] = 'False'
            r['hard_phase_outcome'] = ''
            r['hard_phase_accepted'] = 'False'
            r['hard_phase_merge_eligible'] = 'False'
            r['accepted_for_merge'] = 'False'
            r['stability_conflict'] = 'False'
            r['audit_consistent'] = ''
            r['audit_conflict'] = 'False'
            r['audit_taxonomy'] = ''
            r['unclaimed_not_found'] = 'False'
            r['accepted_both_checks'] = 'False'
            r['rescue_target'] = 'False'
            r['rescue_outcome'] = ''
            r['rescue_accepted'] = 'False'
            r['rescue_winning_handle'] = ''
            r['rescue_reason'] = ''
            r['rescue_alternatives_tried'] = ''
            r['rescue_controls_tried'] = ''
            h = hard.get(name)
            if h:
                r['hard_phase_attempted'] = 'True' if h.get('attempted') else 'False'
                r['hard_phase_outcome'] = h.get('outcome') or ''
                r['hard_phase_accepted'] = 'True' if h.get('accepted') else 'False'
                r['hard_phase_merge_eligible'] = 'True' if name in hard_accepted_new_names else 'False'
                r['hard_phase_attempt_kind'] = h.get('attempt_kind') or ''
                r['hard_phase_claimed_signal'] = h.get('claimed_signal') or ''
                r['hard_phase_claimed_status'] = s_or_empty(h.get('claimed_status'))
                r['hard_phase_claimed_detail'] = h.get('claimed_detail') or ''
                r['hard_phase_unclaimed_signal'] = h.get('unclaimed_signal') or ''
                r['hard_phase_unclaimed_status'] = s_or_empty(h.get('unclaimed_status'))
                r['hard_phase_unclaimed_detail'] = h.get('unclaimed_detail') or ''
                r['hard_phase_reason'] = h.get('reason') or ''
                r['hard_phase_claimed_content_sha256'] = h.get('claimed_content_sha256') or ''
                r['hard_phase_claimed_fetched_at'] = h.get('claimed_fetched_at') or ''
                r['hard_phase_unclaimed_content_sha256'] = h.get('unclaimed_content_sha256') or ''
                r['hard_phase_unclaimed_fetched_at'] = h.get('unclaimed_fetched_at') or ''
                r['hard_phase_note'] = h.get('note') or ''
                if h.get('accepted'):
                    r['claimed_profile_match'] = 'True'
                    r['unclaimed_control_ran'] = 'True'
                    r['unclaimed_not_found'] = 'True'
                    r['accepted_both_checks'] = 'True'
                r['accepted_for_merge'] = 'True' if (h.get('accepted') and name in hard_accepted_new_names) else 'False'
            final_tax['untestable'] += 1
            continue

        testable_rows += 1
        name = r.get('name', '')
        orig_tax = r.get('taxonomy_bucket') or taxonomy_bucket(r.get('claimed_signal'), r.get('unclaimed_signal'))
        r['original_taxonomy_bucket'] = orig_tax
        r['pre_audit_taxonomy_bucket'] = orig_tax
        r['pre_rescue_taxonomy_bucket'] = orig_tax
        pre = {k: (r.get(k) or '') for k in EVIDENCE_KEYS}

        # ---------------- audit reconciliation (latest observation for audited rows)
        a = audit.get(name)
        r['audit_consistent'] = ''
        r['audit_conflict'] = 'False'
        r['audit_taxonomy'] = ''
        if a:
            audit_tested += 1
            for k, v in a.items():
                if k.startswith('audit_'):
                    r[k] = s_or_empty(v)
            r['audit_consistent'] = 'True' if a.get('consistent') else 'False'
            r['audit_conflict'] = 'True' if not a.get('consistent') else 'False'
            if a.get('consistent'):
                audit_consistent += 1
            for k in EVIDENCE_KEYS:
                r['pre_audit_' + k] = pre[k]
            r['claimed_signal'] = a.get('audit_claimed_signal') or 'error'
            r['claimed_status'] = s_or_empty(a.get('audit_claimed_status'))
            r['claimed_detail'] = a.get('audit_claimed_detail') or ''
            r['claimed_final_url'] = a.get('audit_claimed_final_url') or ''
            r['claimed_title'] = a.get('audit_claimed_title') or ''
            r['claimed_content_sha256'] = a.get('audit_claimed_content_sha256') or ''
            r['claimed_fetched_at'] = a.get('audit_claimed_fetched_at') or ''
            r['unclaimed_signal'] = a.get('audit_unclaimed_signal') or 'not_tested'
            r['unclaimed_status'] = s_or_empty(a.get('audit_unclaimed_status'))
            r['unclaimed_detail'] = a.get('audit_unclaimed_detail') or ''
            r['unclaimed_final_url'] = a.get('audit_unclaimed_final_url') or ''
            r['unclaimed_title'] = a.get('audit_unclaimed_title') or ''
            r['unclaimed_content_sha256'] = a.get('audit_unclaimed_content_sha256') or ''
            r['unclaimed_fetched_at'] = a.get('audit_unclaimed_fetched_at') or ''
            r['taxonomy_bucket'] = a.get('audit_taxonomy') or orig_tax
            r['taxonomy_sub_bucket'] = r['taxonomy_bucket']
            r['outcome'] = r['taxonomy_bucket']
            r['reason_bucket'] = audit_reason_bucket(a)
            r['reason'] = a.get('audit_claimed_detail') or a.get('audit_unclaimed_detail') or ''

        # ---------------- multi-username rescue (separate bucket; takes precedence for its accepted rows)
        m = multiuser.get(name)
        r['rescue_target'] = 'False'; r['rescue_outcome'] = ''; r['rescue_accepted'] = 'False'
        r['rescue_winning_handle'] = ''; r['rescue_reason'] = ''; r['rescue_alternatives_tried'] = ''
        r['rescue_controls_tried'] = ''; r['rescue_controls_clean'] = ''
        if m:
            r['rescue_target'] = 'True'
            r['rescue_outcome'] = m.get('outcome') or ''
            r['rescue_accepted'] = 'True' if m.get('accepted') else 'False'
            r['rescue_winning_handle'] = m.get('winning_handle') or ''
            r['rescue_reason'] = m.get('reason') or ''
            alts = m.get('alternatives_tried') or []
            r['rescue_alternatives_tried'] = '; '.join(f"{x.get('handle')}={x.get('signal')}/{x.get('status')}" for x in alts)
            ctrls = m.get('controls_tried') or []
            r['rescue_controls_tried'] = '; '.join(f"{x.get('handle')}={x.get('signal')}/{x.get('status')}" for x in ctrls)
            if m.get('accepted'):
                accepted_rescue += 1
                # preserve the pre-audit original claimed evidence, then record the rescue-winning handle
                r['original_claimed_username'] = pre['claimed_username']
                r['original_claimed_signal'] = pre['claimed_signal']
                r['original_claimed_status'] = pre['claimed_status']
                r['original_claimed_detail'] = pre['claimed_detail']
                r['original_unclaimed_username'] = pre['unclaimed_username']
                r['original_unclaimed_signal'] = pre['unclaimed_signal']
                wins = [x for x in alts if x.get('handle') == m.get('winning_handle')]
                if wins:
                    w = wins[0]
                    r['claimed_username'] = w.get('handle') or ''
                    r['claimed_signal'] = w.get('signal') or ''
                    r['claimed_status'] = s_or_empty(w.get('status'))
                    r['claimed_detail'] = w.get('detail') or ''
                    r['claimed_final_url'] = w.get('final_url') or ''
                    r['claimed_title'] = w.get('title') or ''
                    r['claimed_content_sha256'] = w.get('content_sha256') or ''
                    r['claimed_fetched_at'] = w.get('fetched_at') or ''
                if ctrls:
                    c0 = ctrls[0]
                    r['unclaimed_username'] = c0.get('handle') or ''
                    r['unclaimed_signal'] = c0.get('signal') or ''
                    r['unclaimed_status'] = s_or_empty(c0.get('status'))
                    r['unclaimed_detail'] = c0.get('detail') or ''
                    r['unclaimed_final_url'] = c0.get('final_url') or ''
                    r['unclaimed_title'] = c0.get('title') or ''
                    r['unclaimed_content_sha256'] = c0.get('content_sha256') or ''
                    r['unclaimed_fetched_at'] = c0.get('fetched_at') or ''
                r['rescue_controls_clean'] = 'True' if (len(ctrls) == 2 and all(c.get('signal') == 'not_found' for c in ctrls)) else 'False'
                r['taxonomy_bucket'] = 'accepted_after_multiuser_rescue'
                r['taxonomy_sub_bucket'] = 'accepted_after_multiuser_rescue'
                r['outcome'] = 'accepted_after_multiuser_rescue'
                r['reason_bucket'] = ('Accepted after multi-username rescue: claimed handle '
                                      + str(m.get('winning_handle') or '') + ' returned profile_match; unclaimed controls all returned not_found')
                r['reason'] = m.get('reason') or ''

        # ---------------- labels for accepted rows
        if r['taxonomy_bucket'] == 'accepted' and not (m and m.get('accepted')):
            r['taxonomy_sub_bucket'] = 'accepted'
            r['outcome'] = 'accepted'
            r['reason_bucket'] = 'Accepted: claimed profile_match + unclaimed not_found'
            r['reason'] = 'Claimed handle profile_match; unclaimed control not_found.'

        # ---------------- explicit accepted split columns (from recorded evidence)
        cpm = (r.get('claimed_signal') == 'profile_match')
        ran = cpm and (r.get('unclaimed_signal') or 'not_tested') not in ('not_tested', '', 'None')
        unf = ran and (r.get('unclaimed_signal') == 'not_found')
        r['claimed_profile_match'] = 'True' if cpm else 'False'
        r['unclaimed_control_ran'] = 'True' if ran else 'False'
        r['unclaimed_not_found'] = 'True' if unf else 'False'
        r['accepted_both_checks'] = 'True' if (cpm and unf) else 'False'

        accepted = r['taxonomy_bucket'] in ('accepted', 'accepted_after_multiuser_rescue')
        r['accepted'] = 'True' if accepted else 'False'
        if accepted and r['taxonomy_bucket'] == 'accepted':
            accepted_primary += 1
        r['stability_conflict'] = 'False'
        r['accepted_for_merge'] = 'True' if (accepted and r.get('overlap') == 'new'
                                              and not tf(r.get('upstream_disabled'))) else 'False'
        final_tax[r['taxonomy_bucket']] += 1

        # pre-audit reconciled bucket (for reconciliation disclosure; rescue precedence applied)
        if m and m.get('accepted'):
            pre_audit_tax['accepted_after_multiuser_rescue'] += 1
        else:
            pre_audit_tax[orig_tax if orig_tax in (
                'accepted', 'rejected_claimed_not_found', 'rejected_claimed_weak_mention',
                'rejected_unclaimed_profile_match', 'rejected_unclaimed_weak_mention',
                'blocked_unverified', 'error_unverified') else taxonomy_bucket(r.get('pre_audit_claimed_signal', ''), r.get('pre_audit_unclaimed_signal', ''))] += 1
        if a:
            audit_tax_now = a.get('audit_taxonomy') or ''
            rescue_now = bool(m and m.get('accepted'))
            if orig_tax == 'accepted' and audit_tax_now != 'accepted':
                audit_lost_accepted += 1
            if orig_tax != 'accepted' and audit_tax_now == 'accepted':
                if rescue_now:
                    audit_gained_accepted_rescue += 1
                else:
                    audit_gained_accepted += 1

    # ------------------------------------------------------- counts and gates
    tax_sum = sum(v for k, v in final_tax.items() if k != 'untestable')
    closure_ok = (tax_sum == testable_rows == 29484 and untestable_rows == 646 and len(rows) == 30130)
    accepted_total = final_tax.get('accepted', 0) + final_tax.get('accepted_after_multiuser_rescue', 0)
    accepted_for_merge = [r for r in rows if tf(r.get('accepted_for_merge'))]
    testable_list = [r for r in rows if tf(r.get('testable'))]
    untestable_list = [r for r in rows if not tf(r.get('testable'))]

    # receipts / split gates on the final dataset
    accepted_rows = [r for r in testable_list if tf(r.get('accepted'))]
    missing_claim_receipt = [r for r in testable_list
                             if r.get('claimed_signal') in ('profile_match', 'not_found', 'weak_mention', 'blocked')
                             and not ((r.get('claimed_content_sha256') or '').strip() and (r.get('claimed_fetched_at') or '').strip())]
    accepted_missing_receipt = [r for r in accepted_rows
                                if not all((r.get(k) or '').strip() for k in (
                                    'claimed_content_sha256', 'claimed_fetched_at',
                                    'unclaimed_content_sha256', 'unclaimed_fetched_at'))]
    bad_split = [r for r in accepted_rows if not (r.get('claimed_profile_match') == 'True'
                                                  and r.get('unclaimed_control_ran') == 'True'
                                                  and r.get('unclaimed_not_found') == 'True'
                                                  and r.get('accepted_both_checks') == 'True')]
    print(f'gates: closure={closure_ok} missing_claim_receipt={len(missing_claim_receipt)} '
          f'accepted_missing_receipt={len(accepted_missing_receipt)} bad_split={len(bad_split)}')
    if missing_claim_receipt:
        print(' missing claim receipt sample:', [r['name'] for r in missing_claim_receipt[:15]])
    if accepted_missing_receipt:
        print(' accepted missing receipt sample:', [r['name'] for r in accepted_missing_receipt[:15]])
    if bad_split:
        print(' bad split sample:', [r['name'] for r in bad_split[:15]])

    # combined accepted-new list for the merge script (filter lists by final accepted_for_merge)
    merge_names = {r['name'] for r in accepted_for_merge}
    combined_accepted = []
    for src in (accepted_primary_new, accepted_rescue_new, hard_accepted_new):
        for x in src:
            if x.get('name') in merge_names:
                combined_accepted.append(x)
    present = {x.get('name') for x in combined_accepted}
    for r in accepted_for_merge:
        if r['name'] in present:
            continue
        man = manifest.get(r['name'], {})
        combined_accepted.append({
            'name': r['name'], 'template': r['template'], 'host': r['host'], 'engine': r['engine'],
            'check_type': r['check_type'], 'claimed': r.get('rescue_winning_handle') or r.get('claimed_username') or '',
            'unclaimed': r.get('unclaimed_username') or '', 'tags': man.get('tags') or [],
            'protection': man.get('protection') or [], 'upstream_disabled': False, 'overlap': 'new',
            'merge_eligible': True, 'stage': 'accepted_by_audit_recheck',
        })
        print(' safety-added accepted:', r['name'], r['template'])
    (BASE / 'maigret_accepted_final_input.json').write_text(json.dumps(combined_accepted, ensure_ascii=False, indent=1), encoding='utf-8')

    hard_rows = [r for r in untestable_list if tf(r.get('hard_phase_attempted'))]
    hard_accepted_names = [r['name'] for r in untestable_list if tf(r.get('hard_phase_accepted'))]
    hard_new_names = [r['name'] for r in untestable_list if tf(r.get('hard_phase_merge_eligible'))]
    hard_outcomes = collections.Counter(r.get('hard_phase_outcome') for r in hard_rows)

    # write final CSV
    base_cols = list(rows[0].keys()) if rows else []
    for r in rows:
        for k in r.keys():
            if k not in base_cols:
                base_cols.append(k)
    out_csv = BASE / 'maigret_validation_results_final.csv'
    with out_csv.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=base_cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in base_cols})

    accepted_primary_new_rows = [r for r in accepted_for_merge if tf(r.get('testable')) and r.get('taxonomy_bucket') == 'accepted']
    accepted_rescue_merge_rows = [r for r in accepted_for_merge if r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue']
    hard_merge_rows = [r for r in accepted_for_merge if not tf(r.get('testable'))]
    acceptance_split = {
        'testable_total': len(testable_list),
        'claimed_profile_match_total': sum(1 for r in testable_list if r.get('claimed_profile_match') == 'True'),
        'claimed_profile_match_accepted_primary': sum(1 for r in testable_list if r.get('claimed_profile_match') == 'True' and r.get('taxonomy_bucket') == 'accepted'),
        'claimed_profile_match_rescue_winning_handle': sum(1 for r in testable_list if r.get('claimed_profile_match') == 'True' and r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue'),
        'unclaimed_control_ran_total': sum(1 for r in testable_list if r.get('unclaimed_control_ran') == 'True'),
        'unclaimed_not_found_total_testable': sum(1 for r in testable_list if r.get('unclaimed_not_found') == 'True'),
        'accepted_both_checks_total': sum(1 for r in testable_list if r.get('accepted_both_checks') == 'True'),
        'accepted_primary_both_checks': sum(1 for r in testable_list if r.get('accepted_both_checks') == 'True' and r.get('taxonomy_bucket') == 'accepted'),
        'accepted_rescue_both_checks': sum(1 for r in testable_list if r.get('accepted_both_checks') == 'True' and r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue'),
        'unclaimed_control_not_run': sum(1 for r in testable_list if r.get('unclaimed_control_ran') != 'True'),
        'unclaimed_outcomes_among_claimed_profile_match': dict(collections.Counter(
            r.get('unclaimed_signal') or 'not_tested' for r in testable_list if r.get('claimed_profile_match') == 'True')),
        'hard_phase_accepted_both_checks': sum(1 for r in untestable_list if tf(r.get('hard_phase_accepted'))),
    }
    audit_transitions = collections.Counter(
        (o.get('original_taxonomy'), o.get('audit_taxonomy')) for o in audit.values() if not o.get('consistent'))
    audit_reconciliation = {
        'policy': ('latest observation wins: for the rows re-checked in the audit/receipt pass, the audit result '
                   '(fresh receipts) is the recorded final observation; the pre-audit bucket and evidence are preserved '
                   'in original_taxonomy_bucket / pre_audit_* and audit_* columns; every difference is counted here'),
        'targets': len(audit), 'tested': audit_tested, 'consistent': audit_consistent,
        'conflicts': audit_tested - audit_consistent,
        'pre_audit_taxonomy_counts': dict(pre_audit_tax),
        'final_taxonomy_counts': dict(final_tax),
        'gained_accepted_primary': audit_gained_accepted,
        'gained_accepted_rescue_precedence': audit_gained_accepted_rescue,
        'lost_accepted': audit_lost_accepted,
        'net_primary_accepted': accepted_primary - pre_audit_tax.get('accepted', 0),
        'transitions': [{'from': a, 'to': b, 'rows': n} for (a, b), n in audit_transitions.most_common()],
        'receipt_gate': {'missing_claim_receipt': len(missing_claim_receipt),
                         'accepted_missing_receipt': len(accepted_missing_receipt),
                         'bad_split': len(bad_split)},
    }
    summary = dict(primary_summary)
    summary.update({
        'testable': testable_rows, 'untestable': untestable_rows,
        'maigret_total_site_keys': len(rows),
        'dedup': dedup_stats,
        'taxonomy_counts': final_tax.most_common(),
        'accepted_total': accepted_total,
        'accepted_primary': accepted_primary,
        'accepted_after_multiuser_rescue': final_tax.get('accepted_after_multiuser_rescue', 0),
        'accepted_for_merge_total': len(accepted_for_merge),
        'accepted_for_merge_breakdown': {
            'primary_accepted_new': len(accepted_primary_new_rows),
            'multiuser_rescue_new': len(accepted_rescue_merge_rows),
            'hard_phase_new': len(hard_merge_rows),
            'input_lists': {'primary': len(accepted_primary_new), 'multiuser_rescue': len(accepted_rescue_new), 'hard_phase': len(hard_accepted_new)},
        },
        'stability_conflicts': 0,
        'accepted_new_merge_eligible': len(accepted_for_merge),
        'acceptance_split': acceptance_split,
        'audit_reconciliation': audit_reconciliation,
        'combined_accepted_input': len(combined_accepted),
        'multiuser_summary': multiuser_summary,
        'audit_summary': {k: v for k, v in audit_summary.items() if k != 'conflict_examples'},
        'hard_phase_summary': {
            'total_untestable': untestable_rows,
            'hard_phase_eligible': 645,
            'attempted': len(hard_rows),
            'structurally_untestable': untestable_rows - 645,
            'structurally_untestable_names': [r['name'] for r in untestable_list if not tf(r.get('hard_phase_attempted'))],
            'accepted_total': len(hard_accepted_names),
            'accepted_new_merge_eligible': len(hard_new_names),
            'outcomes': dict(hard_outcomes),
            'summary_file': hard_summary,
        },
        'closure': {
            'testable_plus_untestable': len(rows),
            'taxonomy_sum_testable': tax_sum,
            'untestable': untestable_rows,
            'hard_phase_attempted': len(hard_rows),
            'structurally_untestable': untestable_rows - 645,
            'closed': closure_ok,
        },
        'validation_results_final_csv': str(out_csv),
        'accepted_final_input_json': str(BASE / 'maigret_accepted_final_input.json'),
    })
    (BASE / 'maigret_validation_summary_final.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')

    print(json.dumps({k: summary[k] for k in (
        'testable', 'untestable', 'taxonomy_counts', 'accepted_total', 'accepted_primary',
        'accepted_after_multiuser_rescue', 'accepted_for_merge_total', 'accepted_for_merge_breakdown',
        'stability_conflicts', 'combined_accepted_input', 'hard_phase_summary', 'closure')}, ensure_ascii=False, indent=1))
    print('audit_reconciliation:', json.dumps({k: v for k, v in audit_reconciliation.items() if k not in ('transitions', 'pre_audit_taxonomy_counts', 'final_taxonomy_counts')}, ensure_ascii=False))
    if not closure_ok:
        raise SystemExit('FINAL CLOSURE GATE FAILED')
    if missing_claim_receipt or accepted_missing_receipt or bad_split:
        raise SystemExit('FINAL RECEIPT/SPLIT GATE FAILED')
    print('FINALIZE OK')


if __name__ == '__main__':
    main()
