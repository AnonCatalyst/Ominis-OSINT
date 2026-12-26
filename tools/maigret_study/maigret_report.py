"""Maigret 2026-12 falsification study harness (published copy).

Paths are overridable: MAIGRET_STUDY_DIR (working directory with the cloned
maigret repo and intermediate outputs; default .maigret-study-work in the repo
root) and OMINIS_REPO (Ominis repository root; default repository of this file).
See tools/maigret_study/README.md for the reproduction order.
"""
import os
import base64, collections, csv, html, json, re, subprocess, sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = Path(os.environ.get('OMINIS_REPO', str(Path(__file__).resolve().parents[2])))
BASE = Path(os.environ.get('MAIGRET_STUDY_DIR', str(Path(__file__).resolve().parents[2] / '.maigret-study-work')))
BASE.mkdir(parents=True, exist_ok=True)
OUTDIR = ROOT / 'docs' / 'approach' / 'audits' / 'maigret-2026-12'
NEGDIR = OUTDIR / 'negative-dataset'
BUILD = BASE / 'maigret_report_build'
CHROME = Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
VER = '1.6.7'
REPORT_VERSION = '1.2'
REPORT_DATE = '2026-12-25'
SNAPSHOT_COMMIT = 'bb649b9a'
SNAPSHOT_DATE = '2026-12-25'
ICON_PATH = ROOT / 'docs' / 'screenshots' / 'ominis-osint-icon.png'
ICON_URI = ('data:image/png;base64,' + base64.b64encode(ICON_PATH.read_bytes()).decode('ascii')) if ICON_PATH.exists() else ''
BRAND_ORG = 'WinterGate Intelligence Collective (WIC)'
BRAND_AUTHOR = 'AnonCatalyst'


def esc(x):
    return html.escape('' if x is None else str(x))


def fmt(n):
    try:
        return f'{int(n):,}'
    except Exception:
        return str(n)


def pct(a, b, digits=1):
    return f'{(a / b * 100):.{digits}f}%' if b else 'n/a'


def tf(v):
    return str(v).strip().lower() in ('true', '1', 'yes')


def load_json(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default


def load_jsonl(p):
    out = {}
    p = Path(p)
    if p.exists():
        for line in p.read_text(encoding='utf-8').splitlines():
            try:
                o = json.loads(line)
                if o.get('name'):
                    out[o['name']] = o
            except Exception:
                pass
    return out


# ------------------------------------------------------------------ inputs
S = load_json(BASE / 'maigret_validation_summary_final.json')
SYN = load_json(BASE / 'maigret_synthetic_summary.json', {})
MERGE = load_json(BASE / 'maigret_merge_summary.json', {})
AUD = load_json(BASE / 'maigret_audit_summary.json', {})
HARD = load_json(BASE / 'maigret_hard_summary.json', {})
MU = load_json(BASE / 'maigret_multiuser_summary.json', {})
NEG = load_json(NEGDIR / 'negative_summary.json', {})
AUDIT_ROWS = load_jsonl(BASE / 'maigret_audit_results.jsonl')
rows = list(csv.DictReader((BASE / 'maigret_validation_results_final.csv').open(encoding='utf-8-sig', newline='')))

TOTAL = len(rows)
testable = [r for r in rows if tf(r.get('testable'))]
untestable = [r for r in rows if not tf(r.get('testable'))]
TESTABLE = len(testable)
UNTESTABLE = len(untestable)
assert TOTAL == 30130 and TESTABLE == 29484 and UNTESTABLE == 646, (TOTAL, TESTABLE, UNTESTABLE)

tax = collections.Counter(r.get('taxonomy_bucket') for r in testable)
accepted_primary = tax.get('accepted', 0)
accepted_rescue = tax.get('accepted_after_multiuser_rescue', 0)
accepted_total = accepted_primary + accepted_rescue
REJ_BUCKETS = ['rejected_claimed_not_found', 'rejected_claimed_weak_mention',
               'rejected_unclaimed_profile_match', 'rejected_unclaimed_weak_mention']
rejected_subtotal = sum(tax.get(b, 0) for b in REJ_BUCKETS)
blocked_n = tax.get('blocked_unverified', 0)
error_n = tax.get('error_unverified', 0)
unverified_subtotal = blocked_n + error_n
assert accepted_total + rejected_subtotal + unverified_subtotal == TESTABLE, 'taxonomy closure failed'
assert sum(tax.values()) == TESTABLE
assert {k: v for k, v in S.get('taxonomy_counts', []) if k != 'untestable'} == dict(tax)

accepted_rows = [r for r in testable if tf(r.get('accepted'))]
acc_primary_rows = [r for r in accepted_rows if r.get('taxonomy_bucket') == 'accepted']
acc_rescue_rows = [r for r in accepted_rows if r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue']
acc_merge = [r for r in rows if tf(r.get('accepted_for_merge'))]
acc_merge_primary = [r for r in acc_merge if tf(r.get('testable')) and r.get('taxonomy_bucket') == 'accepted']
acc_merge_rescue = [r for r in acc_merge if r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue']
acc_merge_hard = [r for r in acc_merge if not tf(r.get('testable'))]

# hard phase
hard_attempted = [r for r in untestable if tf(r.get('hard_phase_attempted'))]
hard_not_attempted = [r for r in untestable if not tf(r.get('hard_phase_attempted'))]
hard_accepted_rows = [r for r in untestable if tf(r.get('hard_phase_accepted'))]
hard_new_rows = [r for r in untestable if tf(r.get('hard_phase_merge_eligible'))]
hard_outcomes = collections.Counter(r.get('hard_phase_outcome') or '' for r in hard_attempted)
untestable_reasons = collections.Counter(r.get('untestable_reason') or 'unknown' for r in untestable)
assert len(hard_attempted) + len(hard_not_attempted) == UNTESTABLE
assert len(hard_attempted) == 645 and len(hard_not_attempted) == 1
assert len(acc_merge) == sum(1 for _ in acc_merge)
accepted_for_merge_total = len(acc_merge)
assert accepted_for_merge_total == len(acc_merge_primary) + len(acc_merge_rescue) + len(acc_merge_hard)

# accepted split columns
def true_count(rs, col):
    return sum(1 for r in rs if tf(r.get(col)))


claimed_pm_total = true_count(testable, 'claimed_profile_match')
control_ran_total = true_count(testable, 'unclaimed_control_ran')
unclaimed_nf_total = true_count(testable, 'unclaimed_not_found')
both_checks_total = true_count(testable, 'accepted_both_checks')
control_not_run = TESTABLE - control_ran_total
unclaimed_outcomes = collections.Counter(
    (r.get('unclaimed_signal') or 'not_tested') for r in testable if tf(r.get('claimed_profile_match')))
assert true_count(accepted_rows, 'accepted_both_checks') == accepted_total
assert control_ran_total == claimed_pm_total
assert unclaimed_nf_total == accepted_total

# merge non-merge reasons among accepted
def non_merge_reason(r):
    if tf(r.get('upstream_disabled')):
        return 'upstream_disabled'
    if (r.get('overlap') or 'new') != 'new':
        return 'overlap'
    return 'other'


nm_primary = collections.Counter(non_merge_reason(r) for r in acc_primary_rows if not tf(r.get('accepted_for_merge')))
nm_rescue = collections.Counter(non_merge_reason(r) for r in acc_rescue_rows if not tf(r.get('accepted_for_merge')))

# rejected reason buckets (final)
reason_counts = collections.Counter(r.get('reason_bucket') or 'Unknown' for r in testable if not tf(r.get('accepted')))

# check type / engine stats (final rows)
type_stats = collections.defaultdict(collections.Counter)
eng_stats = collections.defaultdict(collections.Counter)
for r in testable:
    t = r.get('check_type') or '(engine/none)'
    e = r.get('engine') or 'direct'
    acc = tf(r.get('accepted'))
    for d, key in ((type_stats, t), (eng_stats, e)):
        d[key]['total'] += 1
        d[key]['accepted'] += 1 if acc else 0
        d[key]['claimed_pm'] += 1 if tf(r.get('claimed_profile_match')) else 0
        d[key]['rejected'] += 1 if (r.get('taxonomy_bucket') or '').startswith('rejected_') else 0
        d[key]['blocked'] += 1 if r.get('taxonomy_bucket') == 'blocked_unverified' else 0
        d[key]['error'] += 1 if r.get('taxonomy_bucket') == 'error_unverified' else 0
        d[key]['rescue'] += 1 if r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue' else 0

# receipts / audit
missing_claim_receipt = [
    r for r in testable
    if r.get('claimed_signal') in ('profile_match', 'not_found', 'weak_mention', 'blocked')
    and not ((r.get('claimed_content_sha256') or '').strip() and (r.get('claimed_fetched_at') or '').strip())]
accepted_missing_receipt = [
    r for r in accepted_rows
    if not all((r.get(k) or '').strip() for k in ('claimed_content_sha256', 'claimed_fetched_at',
                                                   'unclaimed_content_sha256', 'unclaimed_fetched_at'))]
error_no_response = [r for r in testable if r.get('claimed_signal') == 'error' and not (r.get('claimed_content_sha256') or '').strip()]
RECEIPT_GATE_OK = not missing_claim_receipt and not accepted_missing_receipt
print(f'receipt gate: missing_claim_receipt={len(missing_claim_receipt)} accepted_missing={len(accepted_missing_receipt)} '
      f'error_no_response={len(error_no_response)} ok={RECEIPT_GATE_OK}')
if not RECEIPT_GATE_OK:
    print('sample missing:', [r['name'] for r in (missing_claim_receipt + accepted_missing_receipt)[:20]])
assert RECEIPT_GATE_OK, 'RECEIPT GATE FAILED - do not ship'

claimed_receipt_rows = sum(1 for r in testable if (r.get('claimed_content_sha256') or '').strip() and (r.get('claimed_fetched_at') or '').strip())
accepted_both_receipt_rows = sum(1 for r in accepted_rows if all((r.get(k) or '').strip() for k in (
    'claimed_content_sha256', 'claimed_fetched_at', 'unclaimed_content_sha256', 'unclaimed_fetched_at')))
stability_conflicts = sum(1 for r in testable if tf(r.get('stability_conflict')))
hard_attempted_with_response = [r for r in hard_attempted if (r.get('hard_phase_claimed_signal') or '') not in ('error', '')]
hard_missing_receipt = [r for r in hard_attempted_with_response if not ((r.get('hard_phase_claimed_content_sha256') or '').strip() and (r.get('hard_phase_claimed_fetched_at') or '').strip())]
print(f'hard-phase receipt check: attempted_with_response={len(hard_attempted_with_response)} missing={len(hard_missing_receipt)}')
assert not hard_missing_receipt, 'HARD-PHASE RECEIPT GATE FAILED'

audit_conflict_transitions = collections.Counter(
    (o.get('original_taxonomy'), o.get('audit_taxonomy')) for o in AUDIT_ROWS.values() if not o.get('consistent'))
audit_tested = len(AUDIT_ROWS)
audit_consistent = sum(1 for o in AUDIT_ROWS.values() if o.get('consistent'))
audit_conflicts = audit_tested - audit_consistent
RECON = S.get('audit_reconciliation', {})
rec_gained = RECON.get('gained_accepted_primary', sum(
    1 for o in AUDIT_ROWS.values() if o.get('audit_taxonomy') == 'accepted' and o.get('original_taxonomy') != 'accepted'))
rec_gained_rescue = RECON.get('gained_accepted_rescue_precedence', 0)
rec_lost = RECON.get('lost_accepted', sum(
    1 for o in AUDIT_ROWS.values() if o.get('original_taxonomy') == 'accepted' and o.get('audit_taxonomy') != 'accepted'))
rec_net = RECON.get('net_primary_accepted', 0)
lost_accepted_breakdown = collections.Counter(
    o.get('audit_taxonomy') for o in AUDIT_ROWS.values() if o.get('original_taxonomy') == 'accepted' and o.get('audit_taxonomy') != 'accepted')
gained_accepted_breakdown = collections.Counter(
    o.get('original_taxonomy') for o in AUDIT_ROWS.values() if o.get('audit_taxonomy') == 'accepted' and o.get('original_taxonomy') != 'accepted')
lost_txt = ', '.join(f'{k} {fmt(v)}' for k, v in lost_accepted_breakdown.most_common())
gained_txt = ', '.join(f'{k} {fmt(v)}' for k, v in gained_accepted_breakdown.most_common())
recon_rows = [
    ('Audit rows re-checked (lacking stored receipts)', fmt(audit_tested)),
    ('Re-check taxonomy matched the recorded taxonomy', f'{fmt(audit_consistent)} ({pct(audit_consistent, audit_tested)} of re-checked)'),
    ('Re-check taxonomy differed (conflicts, all disclosed)', f'{fmt(audit_conflicts)} ({pct(audit_conflicts, audit_tested)} of re-checked)'),
    ('Rows recorded accepted before the re-check that did not re-confirm (not accepted in final taxonomy)', f'{fmt(rec_lost)} — {lost_txt}'),
    ('Rows not previously accepted that were confirmed accepted on re-check', f'{fmt(rec_gained + rec_gained_rescue)} — {gained_txt}; {rec_gained} added to primary accepted, {rec_gained_rescue} already rescue-accepted'),
    ('Net change in primary accepted (pre-audit → final)', f'7,541 → {fmt(accepted_primary)} ({rec_net:+d})'),
    ('Policy', 'latest observation wins: the receipted re-check is the recorded final observation for audited rows; pre-audit bucket and evidence are preserved in original_taxonomy_bucket / pre_audit_* / audit_* columns'),
]

# synthetic
SYN_PR = SYN.get('passes', {})
SYN_CP = SYN.get('cross_pass', {})
p1 = SYN_PR.get('pass1', {})
p2 = SYN_PR.get('pass2', {})
handles = SYN.get('handles', {'pass1': 'void_9f8a7b6c5d4e2a1b', 'pass2': 'usr_x7k2m9q4z8v1'})

# baseline metadata (Maigret sites.md at study snapshot + timeline from earlier snapshots)
base_catalog = MERGE.get('base_catalog', 5110)
added = MERGE.get('added', accepted_for_merge_total)
skipped_merge = MERGE.get('skipped', 0)
merged_total = MERGE.get('merged_total', base_catalog + accepted_for_merge_total)
unique_merged = MERGE.get('merged_unique_templates', '')

TIMELINE = [
    ('2026-11-21 (Maigret changelog 0.6.7 announcement)', '11,071', '10,335', 'n/a', 'n/a', '0.6.7 changelog'),
    ('2026-12-19', '28,593', '27,563 (96.4%)', '11,347 (41.17%)', '8,070 (29.28%)', 'b4572e41'),
    ('2026-12-22', '28,767', '27,739 (96.43%)', '11,518 (41.52%)', '8,219 (29.63%)', '4fc74159'),
    ('2026-12-23', '29,100', '28,078 (96.49%)', '11,725 (41.76%)', '8,362 (29.78%)', 'd44b2ec9'),
    ('2026-12-24', '29,647', '28,625 (96.55%)', '12,272 (42.87%)', '8,834 (30.86%)', '27e1395a'),
    ('2026-12-25 (study snapshot)', '30,130', '29,108 (96.61%)', '12,741 (43.77%)', '9,247 (31.77%)', 'bb649b9a'),
]
SITES_MD_FACTS = [
    ('Enabled sites', '29,108 / 30,130 = 96.61%'),
    ('Check types', 'message 19,789 (67.98%), status_code 9,247 (31.77%), response_url 72 (0.25%)'),
    ('Weak-signal checks', '12,741 / 29,108 = 43.77% (status-code checks, plus message checks missing a string)'),
    ('Status-code-only checks', '9,247 / 29,108 = 31.77% (existence inferred from the HTTP code alone)'),
    ('Message checks missing a string', '3,494 / 29,108 = 12.0% (presence or absence strings, not both)'),
    ('Message checks without presence markers', '293 / 29,108 = 1.01% (absence strings are the only signal)'),
    ('Sites with probing', '5,645'),
    ('Sites behind bot protection', '421 (tls_fingerprint 281, cf_js_challenge 58, ip_reputation 44, custom_bot_protection 23, cf_firewall 14, ddos_guard_challenge 1)'),
    ('Sites with unreadable fields', '24 (errorUrl x22, caseSentitive x2)'),
]
TOP_PROFILES = [
    ('phpBB/Search', '{urlMain}{urlSubpath}/search.php?author={username}', 5284),
    ('Discourse', '{urlMain}/u/{username}/summary', 3459),
    ('XenForo', '{urlMain}{urlSubpath}/members/?username={username}', 1892),
    ('SMF', '{urlMain}{urlSubpath}/index.php?action=profile;user={username}', 1648),
    ('Invision', '{urlMain}{urlSubpath}/index.php?app=core&module=search&controller=search&type=core_members&q={username}', 1353),
    ('DiscourseJson', '{urlMain}/u/{username}', 1296),
    ('Flarum', '{urlMain}/u/{username}', 1260),
    ('/user/{username}', '/user/{username}', 867),
    ('DLE', '{urlMain}{urlSubpath}/index.php?subaction=userinfo&user={username}', 827),
    ('/{username}', '/{username}', 743),
    ('Gitea', '{urlMain}/{username}', 741),
    ('uCoz', '{urlMain}/index/8-0-{username}', 709),
    ('/profile/{username}', '/profile/{username}', 633),
    ('MediaWikiJson', '{urlMain}{urlSubpath}/User:{username}', 565),
    ('Discuz', '{urlMain}{urlSubpath}/home.php?mod=space&username={username}', 551),
    ('MyBB', '{urlMain}{urlSubpath}/memberlist.php?username={username}', 516),
    ('/@{username}', '/@{username}', 506),
    ('GitLab', '{urlMain}/{username}', 504),
]
assert p1 and p2 and p1.get('total_rows') == 28471 and p2.get('total_rows') == 28471, (
    'synthetic passes incomplete', p1.get('total_rows'), p2.get('total_rows'))
syn1_txt = f"{fmt(p1.get('claimed_total', 0))} of {fmt(p1.get('definitive_total', 0))} definitive Pass 1 responses ({pct(p1.get('claimed_total', 0), p1.get('definitive_total', 0))})"
syn2_txt = f"{fmt(p2.get('claimed_total', 0))} of {fmt(p2.get('definitive_total', 0))} definitive Pass 2 responses ({pct(p2.get('claimed_total', 0), p2.get('definitive_total', 0))})"


_TRUSTED_CELL_PREFIXES = ('<b>', '<strong>', '<i>', '<em>', '<code>', '<span', '<br', '<a ')


def _cell_html(c):
    """Escape cell text; only explicitly trusted inline-markup prefixes are passed through raw.

    Data values from fetched pages can legitimately start with '<' (e.g. a matched
    '<meta name="generator" ...' presence marker). Those are text and MUST be escaped,
    otherwise they inject bogus tags and corrupt the table layout.
    """
    s = '' if c is None else str(c)
    if s.startswith(_TRUSTED_CELL_PREFIXES):
        return s
    return esc(s)


def simple_table(headers, data_rows, cls='study', widths=None):
    assert widths is None or len(widths) == len(headers), (headers, widths)
    h = ''.join(f'<th>{esc(x)}</th>' for x in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{_cell_html(c)}</td>' for c in row) + '</tr>' for row in data_rows)
    cg = ('<colgroup>' + ''.join(f'<col style="width:{w}%">' for w in widths) + '</colgroup>') if widths else ''
    return f'<table class="{cls}">{cg}<thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>'


def md_table(headers, data_rows):
    out = ['| ' + ' | '.join(str(h).replace('|', '\\|') for h in headers) + ' |',
           '| ' + ' | '.join('---' for _ in headers) + ' |']
    for row in data_rows:
        cells = []
        for c in row:
            text = re.sub(r'<[^>]+>', '', str(c)).replace('\n', ' ').replace('|', '\\|')
            cells.append(text)
        out.append('| ' + ' | '.join(cells) + ' |')
    return '\n'.join(out)


# ===========================================================================
# Shared data rows
# ===========================================================================
BUCKET_DEFS = [
    ('accepted', 'Claimed handle returned `profile_match` AND unclaimed control returned `not_found`; both checks ran. Acceptance requires both conditions.'),
    ('accepted_after_multiuser_rescue', 'Original claimed handle did not match; an alternate real claimed handle (from Maigret\'s known-existing pool) returned `profile_match` and two unclaimed controls both returned `not_found`. Tracked separately from primary acceptance.'),
    ('rejected_claimed_not_found', 'Claimed handle fetch produced no handle-bound profile evidence (non-200/404, soft-404, login/search/app-shell/placeholder, or HTTP 200 without profile evidence).'),
    ('rejected_claimed_weak_mention', 'Claimed handle fetch returned HTTP 200 with only a metadata-only or incidental handle mention (`weak_mention`), not a profile.'),
    ('rejected_unclaimed_profile_match', 'Claimed handle = `profile_match`, but the unclaimed control ALSO matched (echo / soft-404 template); rejected.'),
    ('rejected_unclaimed_weak_mention', 'Claimed handle = `profile_match`, but the unclaimed control returned `weak_mention`; unconfirmed and rejected.'),
    ('blocked_unverified', 'Claimed or unclaimed check hit WAF / CAPTCHA / JS challenge / login / HTTP 401/403/407/429/999 or bot protection after retry. UNVERIFIED: the check could not complete, so the link is unusable for verification (not accepted, not merged, not counted as coverage) - but it is NOT evidence that the site or account is dead, and it is never counted as rejected.'),
    ('error_unverified', 'Claimed or unclaimed check hit timeout / TLS / DNS / connection / 5xx after retry. UNVERIFIED: the check could not complete, so the link is unusable for verification (not accepted, not merged, not counted as coverage) - but it is NOT evidence that the site or account is dead, and it is never counted as rejected.'),
]

UNVERIFIED_NOTE = ('<b>What "unverified" means.</b> <code>blocked_unverified</code> and <code>error_unverified</code> are checks that could not be completed: the site blocked the request '
                   '(WAF, CAPTCHA, JS challenge, login wall, HTTP 401/403/407/429/999) or the request failed (timeout, TLS, DNS, connection, 5xx) even after retry. '
                   'For catalogue and coverage purposes these links are <b>unusable</b>: they are not accepted, not merged and add no validated coverage. '
                   'But "unverified" does <b>not</b> mean the link is dead, useless or fake: it means this study could not confirm or refute profile evidence from this vantage point, '
                   'so the entry is kept out of both the accepted and the rejected totals and listed with its reason.')
assert UNVERIFIED_NOTE  # kept as a string for reuse in the PDF/MD wording

outcome_rows = []
for b, _d in BUCKET_DEFS:
    n = tax.get(b, 0)
    outcome_rows.append((b, fmt(n), pct(n, TESTABLE), pct(n, TOTAL)))
outcome_rows.append(('Rejected subtotal (the four rejected_* buckets)', fmt(rejected_subtotal), pct(rejected_subtotal, TESTABLE), pct(rejected_subtotal, TOTAL)))
outcome_rows.append(('Unverified subtotal (blocked_unverified + error_unverified)', fmt(unverified_subtotal), pct(unverified_subtotal, TESTABLE), pct(unverified_subtotal, TOTAL)))
outcome_rows.append(('Testable subtotal', fmt(TESTABLE), '100.0%', pct(TESTABLE, TOTAL)))
outcome_rows.append(('untestable (not testable under the documented protocol; see Section 6)', fmt(UNTESTABLE), 'n/a', pct(UNTESTABLE, TOTAL)))
outcome_rows.append(('Grand total (all snapshot entries)', fmt(TOTAL), 'n/a', '100.0%'))

defs_rows = [(b, d) for b, d in BUCKET_DEFS] + [
    ('untestable', 'Entries the documented primary protocol cannot test (outside Ominis username charset, unsupported identifier type, non-GET request method, relative template without main URL, no username placeholder, regex check rejects supplied test handle, or no test usernames). Kept separate - never folded into accepted or rejected. Hard-phase results for 645 of the 646 are in Section 6.')]

split_rows = []
for b, _d in BUCKET_DEFS:
    rs = [r for r in testable if r.get('taxonomy_bucket') == b]
    split_rows.append((b, fmt(len(rs)), fmt(true_count(rs, 'claimed_profile_match')), fmt(true_count(rs, 'unclaimed_control_ran')),
                       fmt(true_count(rs, 'unclaimed_not_found')), fmt(true_count(rs, 'accepted_both_checks'))))
split_rows.append(('All testable', fmt(TESTABLE), fmt(claimed_pm_total), fmt(control_ran_total), fmt(unclaimed_nf_total), fmt(both_checks_total)))

sub_blocked = (sum(1 for r in testable if r.get('taxonomy_bucket') == 'blocked_unverified' and r.get('claimed_signal') == 'blocked'),
               sum(1 for r in testable if r.get('taxonomy_bucket') == 'blocked_unverified' and r.get('claimed_signal') != 'blocked'))
sub_error = (sum(1 for r in testable if r.get('taxonomy_bucket') == 'error_unverified' and r.get('claimed_signal') == 'error'),
             sum(1 for r in testable if r.get('taxonomy_bucket') == 'error_unverified' and r.get('claimed_signal') != 'error'))
sub_rows = [
    ('blocked_unverified', 'claimed check blocked', fmt(sub_blocked[0])),
    ('blocked_unverified', 'unclaimed control blocked (claimed matched)', fmt(sub_blocked[1])),
    ('error_unverified', 'claimed check errored', fmt(sub_error[0])),
    ('error_unverified', 'unclaimed control errored (claimed matched)', fmt(sub_error[1])),
]

# unverified sub-reasons (what the unverified bucket is actually made of)
blocked_rows = [r for r in testable if r.get('taxonomy_bucket') == 'blocked_unverified']
error_rows = [r for r in testable if r.get('taxonomy_bucket') == 'error_unverified']
blocked_reasons = collections.Counter(r.get('reason_bucket') or 'Unknown' for r in blocked_rows)
error_reasons = collections.Counter(r.get('reason_bucket') or 'Unknown' for r in error_rows)
unv_reason_rows = []
for label, counter, rs in (('blocked_unverified', blocked_reasons, blocked_rows), ('error_unverified', error_reasons, error_rows)):
    for k, v in counter.most_common(12):
        unv_reason_rows.append((label, k, fmt(v), pct(v, len(rs))))
n_tls = error_reasons.get('Error: TLS/SSL certificate failure', 0)
n_dns = error_reasons.get('Error: DNS resolution failure', 0)
n_timeout = error_reasons.get('Error/timeout: request timed out', 0)
n_conn = error_reasons.get('Error: connection failure', 0)
n_http503 = error_reasons.get('Error: HTTP 503 service unavailable', 0)
n_other_net = error_reasons.get('Error: other network/HTTP failure', 0)
n_captcha = blocked_reasons.get('Blocked: CAPTCHA challenge', 0)
n_bot = blocked_reasons.get('Blocked: bot-protection/JS challenge', 0)
n_403 = blocked_reasons.get('Blocked: HTTP 403 access denied/login/rate limit', 0)
n_401 = blocked_reasons.get('Blocked: HTTP 401 access denied/login/rate limit', 0)
n_429 = blocked_reasons.get('Blocked: HTTP 429 access denied/login/rate limit', 0)
n_rate = blocked_reasons.get('Blocked: rate limited', 0)
unverified_breakdown = {
    'blocked_total': len(blocked_rows), 'error_total': len(error_rows),
    'tls': n_tls, 'dns': n_dns, 'timeout': n_timeout, 'conn': n_conn, 'http503': n_http503, 'other_net': n_other_net,
    'captcha': n_captcha, 'bot': n_bot, 'http403': n_403, 'http401': n_401, 'http429': n_429, 'rate_limited': n_rate,
}

untest_rows = [(reason, fmt(cnt), pct(cnt, UNTESTABLE), pct(cnt, TOTAL)) for reason, cnt in untestable_reasons.most_common()]
untest_rows.append(('Total untestable', fmt(UNTESTABLE), '100.0%', pct(UNTESTABLE, TOTAL)))

merge_rows = [
    ('Base Ominis catalog (StyxNet-derived, 1.6.5 baseline)', fmt(base_catalog)),
    ('Accepted by evidence-first protocol (all, incl. overlap / upstream-disabled)', fmt(accepted_total)),
    ('Accepted for merge (new, non-upstream-disabled, stable): primary', fmt(len(acc_merge_primary))),
    ('Accepted for merge: multi-username rescue', fmt(len(acc_merge_rescue))),
    ('Accepted for merge: hard phase', fmt(len(acc_merge_hard))),
    ('Merge-eligible new entries fed to merge', fmt(accepted_for_merge_total)),
    ('Added to shipped catalog after merge dedupe', fmt(added)),
    ('Skipped at merge (duplicate/invalid)', fmt(skipped_merge)),
    (f'Catalog entries after merge (Ominis {VER})', fmt(merged_total)),
    ('Unique URL templates after merge', fmt(unique_merged)),
]
not_merge_rows = [
    (f'Primary accepted (post-audit, {fmt(len(acc_primary_rows))})', fmt(len(acc_primary_rows)), fmt(len(acc_merge_primary)), fmt(len(acc_primary_rows) - len(acc_merge_primary)),
     '; '.join(f'{k}: {fmt(v)}' for k, v in sorted(nm_primary.items())) or '-'),
    (f'Rescue accepted ({fmt(len(acc_rescue_rows))})', fmt(len(acc_rescue_rows)), fmt(len(acc_merge_rescue)), fmt(len(acc_rescue_rows) - len(acc_merge_rescue)),
     '; '.join(f'{k}: {fmt(v)}' for k, v in sorted(nm_rescue.items())) or '-'),
    (f'Hard-phase accepted ({fmt(len(hard_accepted_rows))})', fmt(len(hard_accepted_rows)), fmt(len(acc_merge_hard)), fmt(len(hard_accepted_rows) - len(acc_merge_hard)),
     'overlap / upstream-disabled (hard-phase accepted, not new)'),
]
PRE_AUDIT_PRIMARY_ACCEPTED = 7541
login_wall_n = reason_counts.get('Login wall / login form (rejected non-profile page)', 0)
http404_n = reason_counts.get('HTTP 404 on claimed handle', 0)


def eng_rate_line(name):
    c = eng_stats.get(name)
    if not c:
        return f'{name} n/a'
    return f'{name} {pct(c["accepted"], c["total"])} ({fmt(c["accepted"])} of {fmt(c["total"])})'


_ts_status = type_stats.get('status_code', collections.Counter())
_ts_message = type_stats.get('message', collections.Counter())
detail_findings_rows = [
    ('#1 failure mode: login wall/form page (not HTTP 404)',
     f'{fmt(login_wall_n)} of {fmt(TESTABLE)} testable ({pct(login_wall_n, TESTABLE)}) vs HTTP 404 on claimed handle {fmt(http404_n)} ({pct(http404_n, TESTABLE)}) — the "HTTP 200 != profile" thesis in one number'),
    ('Engine quality varies sharply — structured JSON/API checks survive',
     '; '.join(eng_rate_line(e) for e in ('DiscourseJson', 'Discourse', 'Gitea'))),
    ('Generic forum templates collapse',
     '; '.join(eng_rate_line(e) for e in ('phpBB/Search', 'Invision', 'SMF', 'uCoz'))),
    ('In-between engines',
     '; '.join(eng_rate_line(e) for e in ('direct', 'XenForo'))),
    ('Check-type nuance (status_code vs message)',
     f'status_code accepts {pct(_ts_status.get("accepted", 0), _ts_status.get("total", 0))} ({fmt(_ts_status.get("accepted", 0))} of {fmt(_ts_status.get("total", 0))}) '
     f'vs message {pct(_ts_message.get("accepted", 0), _ts_message.get("total", 0))} ({fmt(_ts_message.get("accepted", 0))} of {fmt(_ts_message.get("total", 0))}); '
     f'status_code outcomes include {fmt(_ts_status.get("blocked", 0))} blocked_unverified + {fmt(_ts_status.get("error", 0))} error_unverified (unresolved, excluded from the acceptance rate)'),
    ('Multi-username rescue was bounded',
     f'{fmt(MU.get("targets", 0))} targets tested -> {fmt(MU.get("accepted_total_after_rescue", 0))} accepted ({pct(MU.get("accepted_total_after_rescue", 0), MU.get("targets", 0))}); alternate handles did not rescue the bulk of rejected sources'),
]
checktype_rows = []
for t, c in sorted(type_stats.items(), key=lambda kv: (-kv[1]['total'], kv[0])):
    checktype_rows.append((t, fmt(c['total']), pct(c['total'], TESTABLE), fmt(c['claimed_pm']), fmt(c['accepted']), pct(c['accepted'], c['total']),
                           fmt(c['blocked']), fmt(c['error'])))
engine_rows = []
for e, c in sorted(eng_stats.items(), key=lambda kv: (-kv[1]['total'], kv[0]))[:16]:
    engine_rows.append((e, fmt(c['total']), fmt(c['claimed_pm']), fmt(c['accepted']), pct(c['accepted'], c['total']), fmt(c['blocked']), fmt(c['error'])))

reason_rows = [(k, fmt(v), pct(v, TESTABLE)) for k, v in sorted(reason_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:18]]

# retry delta (retry summary is pre-rescue and unaffected by later passes)
RS = S.get('retry_summary', {})
retry_delta = S.get('retry_delta', [])
retry_delta_sorted = sorted(retry_delta, key=lambda x: (-x[2], x[0], x[1]))
retry_rows = [(a, b, fmt(n), pct(n, RS.get('retried', 0))) for a, b, n in retry_delta_sorted]
retry_init = RS.get('initial_buckets_of_retried', {})
retry_final = RS.get('final_buckets_of_retried', {})

# unclaimed control coverage
CC = S.get('control_coverage', {})
control_rows = [
    ('Claimed handle returned `profile_match` (primary pass)', fmt(CC.get('claimed_profile_match_total', 0)), pct(CC.get('claimed_profile_match_total', 0), TESTABLE)),
    ('Unclaimed control ran (primary pass)', fmt(CC.get('unclaimed_control_ran', 0)), pct(CC.get('unclaimed_control_ran', 0), TESTABLE)),
    ('Unclaimed control not run (primary pass)', fmt(CC.get('unclaimed_control_not_run', 0)), pct(CC.get('unclaimed_control_not_run', 0), TESTABLE)),
    ('Final: claimed handle `profile_match` (primary + rescue winning handle)', fmt(claimed_pm_total), pct(claimed_pm_total, TESTABLE)),
    ('Final: unclaimed control ran', fmt(control_ran_total), pct(control_ran_total, TESTABLE)),
    ('Final: unclaimed control not run (claimed check did not match or errored)', fmt(control_not_run), pct(control_not_run, TESTABLE)),
]
control_outcome_rows = [(k, fmt(v), pct(v, claimed_pm_total)) for k, v in [
    ('not_found', unclaimed_outcomes.get('not_found', 0)),
    ('blocked', unclaimed_outcomes.get('blocked', 0)),
    ('profile_match', unclaimed_outcomes.get('profile_match', 0)),
    ('error', unclaimed_outcomes.get('error', 0)),
    ('weak_mention', unclaimed_outcomes.get('weak_mention', 0)),
    ('not_tested', unclaimed_outcomes.get('not_tested', 0)),
] if v or k != 'not_tested']

# rescue
MU_OUT = MU.get('outcomes', {})
rescue_rows = [(k, fmt(v), pct(v, MU.get('targets', 0))) for k, v in sorted(MU_OUT.items(), key=lambda kv: (-kv[1], kv[0]))]
rescue_alt_rows = [(k, fmt(v)) for k, v in sorted((MU.get('alternatives_tried_histogram') or {}).items(), key=lambda kv: int(kv[0]))]

# synthetic tables
def syn_outcome_label(o):
    return {
        'claimed': 'CLAIMED (false positive under Maigret rules)',
        'available': 'AVAILABLE',
        'unknown': 'UNKNOWN (Maigret error detection: block/CAPTCHA/HTTP error)',
        'transport_error': 'TRANSPORT ERROR (timeout/DNS/TLS/connection)',
        'skipped_regex_check_rejects_synthetic_handle': 'SKIPPED (regexCheck rejects synthetic handle)',
    }.get(o, o)

SYN_ORDER = ['claimed', 'available', 'unknown', 'transport_error', 'skipped_regex_check_rejects_synthetic_handle']
syn_overview = []
for label, d in (('Pass 1', p1), ('Pass 2', p2)):
    syn_overview.append((label, d.get('handle', ''), fmt(d.get('total_rows', 0)), fmt(d.get('definitive_total', 0)),
                         fmt(d.get('claimed_total', 0)), pct(d.get('claimed_total', 0), d.get('definitive_total', 0))))
syn_outcome_tables = {}
for label, d in (('Pass 1', p1), ('Pass 2', p2)):
    dd = dict((k, v) for k, v in d.get('outcomes', []))
    syn_outcome_tables[label] = [(syn_outcome_label(k), fmt(dd.get(k, 0)), pct(dd.get(k, 0), d.get('total_rows', 0))) for k in SYN_ORDER]
syn_type_rows = []
for label, d in (('Pass 1', p1), ('Pass 2', p2)):
    for t, v in d.get('by_check_type', {}).items():
        syn_type_rows.append((label, t, fmt(v.get('definitive', 0)), fmt(v.get('claimed', 0)), fmt(v.get('available', 0)),
                              pct(v.get('claimed', 0), v.get('definitive', 0)) if v.get('definitive') else 'n/a',
                              fmt(v.get('unknown', 0)), fmt(v.get('transport_error', 0)), fmt(v.get('skipped_regex', 0))))
syn_engine_rows = []
for e, v in sorted(p1.get('by_engine', {}).items(), key=lambda kv: (-kv[1].get('claimed', 0), -kv[1].get('total', 0)))[:14]:
    syn_engine_rows.append((e, fmt(v.get('total', 0)), fmt(v.get('definitive', 0)), fmt(v.get('claimed', 0)),
                            pct(v.get('claimed', 0), v.get('definitive', 0)) if v.get('definitive') else 'n/a'))
syn_sample_rows = []
for s in p1.get('samples', [])[:14]:
    syn_sample_rows.append((s.get('name', ''), (s.get('template') or '')[:86], s.get('engine') or 'direct', s.get('check_type') or '',
                            fmt(s.get('status') or ''), (s.get('title') or '')[:64], (s.get('matched_presence') or '')[:48]))
syn_persist_rows = [
    ('Sites present in both passes', fmt(SYN_CP.get('sites_both_passes', 0))),
    ('Definitive in both passes (claimed or available in each)', fmt(SYN_CP.get('definitive_both_passes', 0))),
    ('Claimed in both passes (persistent false positives)', fmt(SYN_CP.get('claimed_both_passes', 0))),
    ('Claimed in either pass', fmt(SYN_CP.get('claimed_either_pass', 0))),
    ('Persistent FP rate (claimed both / definitive both)', pct(SYN_CP.get('claimed_both_passes', 0), SYN_CP.get('definitive_both_passes', 0)) if SYN_CP.get('definitive_both_passes') else 'n/a'),
]
syn_persist_examples = []
for x in SYN_CP.get('persistent_examples', [])[:12]:
    syn_persist_examples.append((x.get('name', ''), x.get('check_type', ''), (x.get('template') or '')[:72],
                                 f"{x.get('status1')}/{x.get('status2')}", (x.get('title1') or '')[:46], (x.get('matched1') or '')[:40]))

# hard phase tables
hard_reason_rows = []
for reason, cnt in untestable_reasons.most_common():
    rs = [r for r in untestable if (r.get('untestable_reason') or '') == reason]
    att = [r for r in rs if tf(r.get('hard_phase_attempted'))]
    oc = collections.Counter(r.get('hard_phase_outcome') for r in att)
    hard_reason_rows.append((reason, fmt(cnt), fmt(len(att)), fmt(sum(1 for r in rs if tf(r.get('hard_phase_accepted')))),
                             fmt(oc.get('rejected', 0)), fmt(oc.get('blocked_unverified', 0)), fmt(oc.get('error_unverified', 0)),
                             fmt(len(rs) - len(att))))
hard_rows = [(r['name'], (r.get('template') or '')[:80], r.get('untestable_reason', ''), r.get('hard_phase_attempt_kind', ''),
              r.get('hard_phase_claimed_signal', '') + '/' + str(r.get('hard_phase_claimed_status', '')),
              r.get('hard_phase_unclaimed_signal', ''), (r.get('hard_phase_reason') or '')[:100]) for r in hard_accepted_rows[:30]]

# examples
def ex_rows(rs, n=10):
    return [(r.get('name'), (r.get('template') or '')[:80], r.get('engine') or 'direct', r.get('check_type') or '',
             r.get('claimed_username') or '', r.get('unclaimed_username') or '') for r in sorted(rs, key=lambda x: (x.get('name') or '').casefold())[:n]]

acc_primary_examples = ex_rows(acc_merge_primary, 10)
acc_rescue_examples = ex_rows(acc_merge_rescue, 10)
hard_accepted_examples = ex_rows(hard_new_rows, 12)

discard_examples = []
seen = set()
for r in sorted(testable, key=lambda x: (x.get('reason_bucket') or '', x.get('name') or '')):
    if tf(r.get('accepted')):
        continue
    rb = r.get('reason_bucket') or 'Unknown'
    if rb in seen:
        continue
    seen.add(rb)
    discard_examples.append((rb, r.get('name'), (r.get('template') or '')[:70],
                             f"{r.get('claimed_signal')}/{r.get('claimed_status')}",
                             (r.get('claimed_detail') or r.get('reason') or '')[:120]))
    if len(discard_examples) >= 14:
        break

# receipt examples: one from each evidence source
def receipt_example(r, kind):
    return (kind, r.get('name'), (r.get('claimed_username') or '')[:22], (r.get('claimed_signal') or '') + '/' + str(r.get('claimed_status') or ''),
            (r.get('claimed_content_sha256') or '')[:64], r.get('claimed_fetched_at') or '',
            (r.get('unclaimed_content_sha256') or '')[:64], r.get('unclaimed_fetched_at') or '')

receipt_examples = []
if acc_primary_rows:
    receipt_examples.append(receipt_example(sorted(acc_primary_rows, key=lambda x: x.get('name') or '')[0], 'primary accepted (receipt backfilled by audit re-fetch if absent)'))
if acc_rescue_rows:
    receipt_examples.append(receipt_example(sorted(acc_rescue_rows, key=lambda x: x.get('name') or '')[0], 'rescue accepted (winning handle + first control; second control in rescue_controls_tried)'))
if hard_accepted_rows:
    h0 = sorted(hard_accepted_rows, key=lambda x: x.get('name') or '')[0]
    receipt_examples.append(('hard-phase accepted', h0.get('name'), (h0.get('hard_phase_claimed_signal') or '') + ' (fallback probe)',
                             (h0.get('hard_phase_claimed_signal') or '') + '/' + str(h0.get('hard_phase_claimed_status') or ''),
                             (h0.get('hard_phase_claimed_content_sha256') or ''), (h0.get('hard_phase_claimed_fetched_at') or ''),
                             (h0.get('hard_phase_unclaimed_content_sha256') or ''), (h0.get('hard_phase_unclaimed_fetched_at') or '')))
audit_conflict_rows = [{'name': o.get('name'), 'original': o.get('original_taxonomy'), 'audit': o.get('audit_taxonomy'),
                        'audit_signal': o.get('audit_claimed_signal'), 'audit_status': o.get('audit_claimed_status'),
                        'detail': (o.get('audit_claimed_detail') or '')[:90]} for o in AUDIT_ROWS.values() if not o.get('consistent')]
audit_conflicts_to_accepted = sum(1 for o in AUDIT_ROWS.values() if not o.get('consistent') and o.get('audit_taxonomy') == 'accepted')
audit_accepted_away = sum(1 for o in AUDIT_ROWS.values() if not o.get('consistent') and o.get('original_taxonomy') == 'accepted')
audit_conflict_head = audit_conflict_rows[:10]

# ===========================================================================
# CSS
# ===========================================================================
CSS = r"""
@page { size: A4; margin: 15mm 13mm 17mm 13mm; }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
html { background: #0b0915 !important; }
body { font-family: 'Segoe UI', 'Calibri', Arial, sans-serif; color: #ded9f2; background: #0b0915 !important; font-size: 9.6pt; line-height: 1.47; margin: 0; }
h1, h2, h3, h4 { line-height: 1.22; }
h1 { color: #ffffff; font-size: 22pt; margin: 0 0 6mm; }
h2 { font-size: 14.6pt; margin: 8mm 0 3mm; padding-bottom: 1.6mm; border-bottom: 2.2pt solid #ff7a3d; color: #ffffff; page-break-after: avoid; }
h3 { font-size: 11.4pt; margin: 5.5mm 0 2mm; color: #c9b8ff; page-break-after: avoid; }
h4 { font-size: 10pt; margin: 4mm 0 1.5mm; color: #a5f3ea; page-break-after: avoid; }
p { margin: 0 0 2.8mm; }
p, li, dd, dt { overflow-wrap: anywhere; }
table.study.keep { page-break-inside: avoid; }
.keepblock { page-break-inside: avoid; }
.tblnote { font-size: 8pt; color: #bcb6d8; margin: 0.6mm 0 1.6mm; line-height: 1.38; overflow-wrap: anywhere; }
.tblnote b { color: #ffd9b0; }
ul, ol { margin: 0 0 3mm 5mm; padding-left: 4mm; }
li { margin-bottom: 1.2mm; }
a { color: #5eead4; }
code, .mono { font-family: Consolas, 'Courier New', monospace; font-size: 0.9em; background: #1d1936; color: #f3eaff; padding: 0 1mm; border-radius: 2px; overflow-wrap: anywhere; word-break: break-word; }
.cover { height: 262mm; page-break-after: always; padding-top: 26mm; position: relative; background: linear-gradient(150deg, #17112e 0%, #251650 48%, #0b0915 100%); color: #f5f2ff; margin: -15mm -13mm 0 -13mm; padding-left: 18mm; padding-right: 18mm; }
.cover .kicker { color: #ffb066; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; font-size: 9.5pt; margin-bottom: 8mm; }
.cover h1 { color: #ffffff; font-size: 30pt; margin-bottom: 5mm; letter-spacing: -0.01em; }
.cover .sub { font-size: 13.5pt; color: #d9d2f2; margin-bottom: 13mm; line-height: 1.35; }
.cover .meta { border-top: 1px solid rgba(255,255,255,0.28); padding-top: 5mm; font-size: 9.2pt; color: #c9c0e6; }
.cover .meta b { color: #fff; }
.cover .meta code { background: rgba(255,255,255,0.12); color: #ffd9b0; }
.cover .foot { position: absolute; bottom: 12mm; left: 18mm; right: 18mm; font-size: 8.6pt; color: #a99fc9; border-top: 1px solid rgba(255,255,255,0.18); padding-top: 3mm; }
.cover .rule { width: 36mm; height: 3pt; background: linear-gradient(90deg,#ff7a3d,#8b5cf6,#2dd4bf); margin: 0 0 9mm; }
.callout { border-left: 3.5pt solid #8b5cf6; background: #17132c; color: #e6e1fa; padding: 3mm 4mm; margin: 3mm 0 4mm; border-radius: 0 2mm 2mm 0; page-break-inside: avoid; border-top: 0.4pt solid #2b2350; border-right: 0.4pt solid #2b2350; border-bottom: 0.4pt solid #2b2350; }
.callout.warn { border-left-color: #ff7a3d; background: #21161a; }
.callout.ok { border-left-color: #2dd4bf; background: #0f1f22; }
.callout code { background: #241f45; }
.small { font-size: 8.2pt; color: #aaa4c7; }
.tiny { font-size: 7.2pt; color: #8f89ab; }
table.study { width: 100%; max-width: 100%; table-layout: fixed; border-collapse: collapse; margin: 2.5mm 0 5mm; font-size: 8.05pt; page-break-inside: auto; }
table.study th { background: #2a1b55; color: #ffffff; text-align: left; padding: 1.6mm 2mm; font-weight: 600; border: 0.4pt solid #4b3a86; overflow-wrap: anywhere; word-break: break-word; }
table.study td { padding: 1.35mm 2mm; border: 0.4pt solid #2c2750; vertical-align: top; color: #ddd8f0; overflow-wrap: anywhere; word-break: break-word; }
table.study td *, table.study th * { overflow-wrap: anywhere; word-break: break-word; }
table.study tbody tr:nth-child(even) td { background: #121027; }
table.study tbody tr:nth-child(odd) td { background: #0d0b1d; }
table.study thead { display: table-header-group; }
table.study tr { page-break-inside: avoid; }
.kpi { display: flex; gap: 3mm; margin: 3mm 0 5mm; }
.kpi .box { flex: 1; border: 0.6pt solid #3a3070; border-radius: 2mm; padding: 3mm; background: #141027; }
.kpi .num { font-size: 16pt; font-weight: 800; color: #7dd3fc; line-height: 1.1; }
.kpi .lbl { font-size: 7.5pt; color: #aaa3c9; margin-top: 1mm; text-transform: uppercase; letter-spacing: 0.04em; }
.page-break { page-break-before: always; }
.toc td { padding: 0.9mm 2mm; border-bottom: 0.4pt dotted #3a3360; font-size: 9.4pt; color: #ded9f2; }
.toc td:last-child { text-align: right; color: #9d96bd; }

.brandbar { display:flex; align-items:center; gap:3mm; margin: 0 0 4mm; padding: 2.5mm 3mm; border:0.5pt solid #3a3070; border-radius:2mm; background: linear-gradient(90deg,#15112b,#1c1640); }
.brandbar img { width:9mm; height:9mm; border-radius:1.6mm; background:#fff; padding:0.4mm; }
.brandbar .bt { font-size:8.2pt; color:#e9e4ff; letter-spacing:0.06em; text-transform:uppercase; font-weight:700; }
.brandbar .bs { font-size:7.4pt; color:#a9a2c9; margin-left:auto; text-align:right; }
.cover .brandrow { display:flex; align-items:center; gap:4mm; margin-bottom:9mm; }
.cover .brandrow img { width:15mm; height:15mm; border-radius:3mm; background:#fff; padding:0.8mm; box-shadow: 0 0 0 1px rgba(255,255,255,.25); }
.cover .brandrow .bk { font-size:9pt; color:#ffb066; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; }
.cover .brandrow .bn { font-size:8pt; color:#b7aed8; margin-top:1mm; }
.cover .chips { display:flex; flex-wrap:wrap; gap:2mm; margin:0 0 9mm; }
.cover .chips span { border:0.6pt solid rgba(255,255,255,.26); background: rgba(255,255,255,.07); color:#f2edff; border-radius:6mm; padding:1mm 3mm; font-size:8pt; }
.dochow { display:grid; grid-template-columns: 1fr 1fr; gap:3mm; margin: 2mm 0 4mm; }
.dochow .card { border:0.5pt solid #2e2855; border-radius:2mm; padding:2.6mm 3mm; background:#121027; }
.dochow a.card { display:block; text-decoration:none; color:inherit; }
.dochow .card b { color:#7dd3fc; }
.quickref { width:100%; border-collapse:collapse; margin:1.5mm 0 4mm; }
.quickref td { padding: 1.1mm 2mm; border-bottom: 0.4pt dotted #3a3360; font-size:8.3pt; vertical-align:top; color:#ded9f2; }
.quickref td:first-child { color:#ffd9b0; width:40%; }
.glossary { display:grid; grid-template-columns: 1fr 1fr; column-gap:5mm; row-gap:2mm; margin:1mm 0 3mm 0; }
.glossary .term { break-inside: avoid; }
.glossary dt { color:#7dd3fc; font-weight:700; font-size:8.1pt; margin:0 0 0.3mm 0; }
.glossary dd { margin:0; color:#cfc9e6; font-size:7.8pt; line-height:1.36; }
.appbrand { font-size:6.6pt; color:#ffb066; letter-spacing:0.07em; text-transform:uppercase; font-weight:700; margin-bottom:1.2mm; }
.apphow { font-size:6.6pt; color:#b8b2d4; margin:0 0 1.6mm; }
"""

APPENDIX_CSS = r"""
@page { size: A4 landscape; margin: 11mm 9mm 13mm 9mm; }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
html { background: #08070f !important; }
body { font-family: 'Segoe UI', Arial, sans-serif; color: #d6d1ea; background: #08070f !important; font-size: 5.6pt; line-height: 1.22; margin: 0; }
h1 { color: #ffffff; font-size: 15pt; margin: 0 0 2mm; }
p { margin: 0 0 1.6mm; font-size: 7.2pt; color: #b8b2d4; }
code { font-family: Consolas, 'Courier New', monospace; font-size: 0.95em; background: #1c1833; color: #f0e9ff; padding: 0 0.6mm; border-radius: 1px; }
table.ledger { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 5.4pt; line-height: 1.24; }
table.ledger thead { display: table-header-group; }
table.ledger th { background: #241a49; color: #ffffff; text-align: left; padding: 0.7mm 0.85mm; font-size: 5.55pt; border: 0.3pt solid #43357a; }
table.ledger td { padding: 0.5mm 0.85mm; border-bottom: 0.3pt solid #221e3c; vertical-align: top; overflow-wrap: anywhere; word-break: break-word; color: #d4cfe8; }
table.ledger tr { page-break-inside: avoid; }
table.ledger tbody tr:nth-child(even) td { background: #0f0d1e; }
table.ledger tbody tr:nth-child(odd) td { background: #0a0914; }
tr.result-merged td { background: #0d2a20 !important; color: #d9f7e8; }
tr.result-accepted td { background: #0d231f !important; color: #d5f2ea; }
tr.result-hard_acc td { background: #1a2238 !important; }
tr.result-blocked td, tr.result-error td, tr.result-untested td { color: #9f99b8; }
.mono { font-family: Consolas, 'Courier New', monospace; }
tr.result-merged td:first-child { border-left: 2pt solid #22c55e; }
tr.result-accepted td:first-child { border-left: 2pt solid #14b8a6; }
tr.result-hard_acc td:first-child { border-left: 2pt solid #60a5fa; }
tr.result-rejected td:first-child { border-left: 2pt solid #f59e0b; }
tr.result-blocked td:first-child { border-left: 2pt solid #a78bfa; }
tr.result-error td:first-child { border-left: 2pt solid #fb7185; }
tr.result-untested td:first-child { border-left: 2pt solid #64748b; }
"""

# ===========================================================================
# Ledger helpers
# ===========================================================================
RANK = {'merged': 0, 'accepted': 1, 'hard_acc': 2, 'rejected': 3, 'blocked': 4, 'error': 5, 'untested': 6}


def ledger_result(r):
    if not tf(r.get('testable')):
        out = r.get('hard_phase_outcome') or ''
        if not tf(r.get('hard_phase_attempted')):
            return 'UNTESTABLE - NOT ATTEMPTED (no test handles)', 'untested'
        if tf(r.get('hard_phase_accepted')):
            return ('HARD PHASE - ACCEPTED, MERGED' if tf(r.get('accepted_for_merge')) else 'HARD PHASE - ACCEPTED, NOT MERGED'), 'hard_acc'
        if out == 'rejected':
            return 'HARD PHASE - REJECTED (no profile evidence)', 'rejected'
        if out == 'blocked_unverified':
            return 'HARD PHASE - BLOCKED, UNVERIFIED', 'blocked'
        return 'HARD PHASE - ERROR, UNVERIFIED', 'error'
    tax_ = r.get('taxonomy_bucket') or ''
    if tax_ == 'accepted_after_multiuser_rescue':
        return ('ACCEPTED (RESCUE) - MERGED' if tf(r.get('accepted_for_merge')) else 'ACCEPTED (RESCUE) - NOT MERGED'), 'accepted'
    if tax_ == 'accepted':
        return ('ACCEPTED - MERGED' if tf(r.get('accepted_for_merge')) else 'ACCEPTED - NOT MERGED'), 'merged' if tf(r.get('accepted_for_merge')) else 'accepted'
    return {
        'rejected_claimed_not_found': ('REJECTED - CLAIMED NOT FOUND', 'rejected'),
        'rejected_claimed_weak_mention': ('REJECTED - CLAIMED WEAK MENTION', 'rejected'),
        'rejected_unclaimed_profile_match': ('REJECTED - UNCLAIMED CONTROL MATCHED', 'rejected'),
        'rejected_unclaimed_weak_mention': ('REJECTED - UNCLAIMED CONTROL WEAK', 'rejected'),
        'blocked_unverified': ('BLOCKED - UNVERIFIED', 'blocked'),
        'error_unverified': ('ERROR - UNVERIFIED', 'error'),
    }.get(tax_, ('REJECTED - OTHER', 'rejected'))


def ledger_split(r):
    if not tf(r.get('testable')):
        if tf(r.get('hard_phase_accepted')):
            return 'PM Y / ctrl Y / NF Y'
        if tf(r.get('hard_phase_attempted')):
            return 'hard phase attempted'
        return '-'
    pm = 'Y' if tf(r.get('claimed_profile_match')) else 'N'
    ran = 'Y' if tf(r.get('unclaimed_control_ran')) else 'N'
    nf = 'Y' if tf(r.get('unclaimed_not_found')) else 'N'
    if r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue':
        return f'PM {pm} / 2 ctrl / NF {nf}'
    return f'PM {pm} / ctrl {ran} / NF {nf}'


def short_hash(h):
    return (h or '')[:12] + ('…' if h else '')


def short_ts(ts):
    # 2026-12-25T23:41:02+00:00 -> 12-25 23:41:02Z
    if not ts:
        return ''
    m = re.match(r'^\d{4}-(\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})', ts)
    return f'{m.group(1)} {m.group(2)}Z' if m else ts[:19]


def ledger_receipts(r):
    if not tf(r.get('testable')):
        if not tf(r.get('hard_phase_attempted')):
            return 'no test handles supplied'
        c_sig = r.get('hard_phase_claimed_signal') or ''
        c_sha = r.get('hard_phase_claimed_content_sha256') or ''
        c_ts = r.get('hard_phase_claimed_fetched_at') or ''
        u_sig = r.get('hard_phase_unclaimed_signal') or ''
        u_sha = r.get('hard_phase_unclaimed_content_sha256') or ''
        u_ts = r.get('hard_phase_unclaimed_fetched_at') or ''
    else:
        c_sig = r.get('claimed_signal') or ''
        c_sha = r.get('claimed_content_sha256') or ''
        c_ts = r.get('claimed_fetched_at') or ''
        u_sig = r.get('unclaimed_signal') or ''
        u_sha = r.get('unclaimed_content_sha256') or ''
        u_ts = r.get('unclaimed_fetched_at') or ''
    c = (f'c {short_hash(c_sha)} @ {short_ts(c_ts)}' if c_sha else ('c no response' if c_sig == 'error' else 'c no receipt'))
    if not u_sig or u_sig == 'not_tested':
        return c
    u = (f'u {short_hash(u_sha)} @ {short_ts(u_ts)}' if u_sha else ('u no response (error)' if u_sig == 'error' else 'u no receipt'))
    return c + ' · ' + u


def ledger_signals(r):
    if not tf(r.get('testable')):
        if not tf(r.get('hard_phase_attempted')):
            return 'Byond: no claimed/unclaimed test values'
        return (f"claimed {r.get('hard_phase_claimed_signal') or '-'}/{r.get('hard_phase_claimed_status') or '-'}; "
                f"unclaimed {r.get('hard_phase_unclaimed_signal') or '-'}/{r.get('hard_phase_unclaimed_status') or '-'}")
    cs = r.get('claimed_signal') or '-'
    cst = r.get('claimed_status') if (r.get('claimed_status') or '') not in ('', 'None') else '-'
    us = r.get('unclaimed_signal') or 'not run'
    ust = r.get('unclaimed_status') if (r.get('unclaimed_status') or '') not in ('', 'None') else '-'
    s = f'claimed {cs}/{cst}; unclaimed {us}/{ust}'
    if r.get('taxonomy_bucket') == 'accepted_after_multiuser_rescue':
        s += f"; rescue {r.get('rescue_winning_handle') or ''} + 2 controls; original claimed {r.get('original_claimed_signal') or ''}"
    return s


def why_text(r):
    if not tf(r.get('testable')):
        if not tf(r.get('hard_phase_attempted')):
            return 'untestable: missing_test_usernames (Maigret entry supplies no test handles)'
        return f"{r.get('hard_phase_attempt_kind') or r.get('untestable_reason') or ''}: {r.get('hard_phase_reason') or ''}"
    parts = [r.get('reason_bucket') or '']
    detail = r.get('claimed_detail') or ''
    if detail and not tf(r.get('accepted')):
        parts.append(detail)
    return ' · '.join(p for p in parts if p)


def appendix_sorted_rows():
    return sorted(rows, key=lambda r: (RANK[ledger_result(r)[1]], (r.get('name') or '').casefold()))


def build_appendix_html(rows_sorted=None, start_index=0, part=1, parts=1):
    if rows_sorted is None:
        rows_sorted = appendix_sorted_rows()
    part_label = f' · part {part} of {parts}' if parts > 1 else ''
    trs = []
    for i, r in enumerate(rows_sorted, start_index + 1):
        label, cls = ledger_result(r)
        tpl = r.get('template') or ''
        eng = r.get('engine') or 'direct'
        ct = r.get('check_type') or '(none)'
        up = 'disabled' if tf(r.get('upstream_disabled')) else 'enabled'
        trs.append(
            f'<tr class="result-{cls}"><td>{i}</td><td>{esc(r.get("name"))}</td><td class="mono">{esc(tpl[:108])}</td>'
            f'<td>{esc(eng)} / {esc(ct)}</td><td>{up}</td><td><b>{esc(label)}</b></td><td>{esc(ledger_split(r))}</td>'
            f'<td>{esc(ledger_signals(r))}</td><td class="mono">{esc(ledger_receipts(r))}</td><td>{esc(why_text(r)[:170])}</td></tr>')
    head = ('<thead><tr><th>#</th><th>Site name</th><th>Probe template</th><th>Engine / check</th><th>Upstream</th>'
            '<th>Verification result</th><th>Accepted split (PM / control / NF)</th><th>Signals (claimed / unclaimed)</th>'
            '<th>Receipts (SHA-256 first 12 hex @ UTC fetch time)</th><th>Why / detail</th></tr></thead>')
    colgroup = ('<colgroup><col style="width:1.9%"><col style="width:9.4%"><col style="width:18.5%"><col style="width:8.2%">'
                '<col style="width:3.7%"><col style="width:11.6%"><col style="width:8.8%"><col style="width:11.2%">'
                '<col style="width:14.4%"><col style="width:12.3%"></colgroup>')
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Appendix A - Full per-source validation ledger</title>'
            f'<style>{APPENDIX_CSS}</style></head><body>'
            f'<div class="appbrand">Ominis-OSINT · AnonCatalyst / WinterGate Intelligence Collective (WIC) · Appendix A · Full per-source validation ledger</div>'
            f'<h1>Appendix A - Full per-source validation ledger (30,130 entries{part_label})</h1>'
            f'<p>All <b>{fmt(TOTAL)}</b> entries in the 25 December 2026 Maigret snapshot (<code>{SNAPSHOT_COMMIT}</code>, <code>maigret/resources/data.json</code>), '
            f'sorted by result category then site name. <b>Accepted split:</b> <code>PM</code> = claimed handle returned profile_match; '
            f'<code>ctrl</code> = unclaimed control ran; <code>NF</code> = unclaimed control returned not_found. Acceptance requires PM Y + ctrl Y + NF Y '
            f'(rescue rows: winning alternate handle + two controls). <b>Receipts:</b> first 12 hex characters of the SHA-256 of the fetched response text and the UTC '
            f'fetch timestamp (<code>c</code> = claimed handle, <code>u</code> = unclaimed control; hard-phase rows use the hard-phase attempt receipts). '
            f'Full 64-hex digests, final URLs, titles and details are in <code>data/validation-results-final.csv</code>; the same rows with unfiltered detail are in the '
            f'<code>docs/approach/audits/maigret-2026-12/</code> dataset. <b>Legend:</b> ACCEPTED - MERGED = validated (claimed profile_match + unclaimed not_found) and new to the '
            f'Ominis catalog; ACCEPTED - NOT MERGED = validated but already covered (template/host overlap) or upstream-disabled; '
            f'ACCEPTED (RESCUE) = accepted via an alternate real claimed handle plus two clean controls; REJECTED - CLAIMED NOT FOUND / WEAK MENTION = claimed-handle evidence failed; '
            f'REJECTED - UNCLAIMED CONTROL MATCHED / WEAK = claimed matched but the unclaimed control did not return not_found; BLOCKED - UNVERIFIED = WAF/CAPTCHA/login/401/403/407/429/999 '
            f'after retry (not rejected); ERROR - UNVERIFIED = timeout/TLS/DNS/connection/5xx after retry (not rejected); HARD PHASE - * = explicit attempt for an entry outside the primary '
            f'protocol (see Section 6); UNTESTABLE - NOT ATTEMPTED = no test handles supplied (Byond).</p>'
            f'<p class="apphow"><b>How to use this ledger:</b> rows are sorted by verification result category then site name — '
            f'ACCEPTED — MERGED → ACCEPTED — NOT MERGED → HARD PHASE — ACCEPTED → REJECTED → BLOCKED — UNVERIFIED → ERROR — UNVERIFIED → UNTESTABLE. '
            f'Use PDF search (Ctrl+F) to jump to any site; each part is listed in the PDF bookmarks. Receipts show the first 12 hex of the SHA-256 and the UTC fetch time; full 64-hex digests are in <code>data/validation-results-final.csv</code>.</p>'
            f'<p class="apphow"><b>Column guide:</b> <b>#</b> = row number; <b>Site name</b> = Maigret entry name; <b>Probe template</b> = URL pattern with <code>{{u}}</code> as the handle placeholder (truncated at 108 characters); '
            f'<b>Engine / check</b> = Maigret engine (or <code>direct</code>) / check type (<code>message</code> = presence marker in the response body, <code>response_url</code> = final URL or redirect target, <code>status_code</code> = HTTP status only); '
            f'<b>Upstream</b> = enabled or disabled in Maigret’s snapshot; <b>Verification result</b> = final outcome bucket (legend above); <b>Accepted split</b> = PM / ctrl / NF flags; '
            f'<b>Signals</b> = claimed and unclaimed result/status; <b>Receipts</b> = SHA-256 prefix + UTC fetch time for <code>c</code> (claimed) and <code>u</code> (unclaimed); <b>Why / detail</b> = reason bucket and observed detail (truncated).</p>'
            f'<table class="ledger">{colgroup}{head}<tbody>{"".join(trs)}</tbody></table></body></html>')


# ===========================================================================
# Main report HTML
# ===========================================================================
def build_main_html():
    syn1_txt = f"{fmt(p1.get('claimed_total', 0))} of {fmt(p1.get('definitive_total', 0))} definitive Pass 1 responses ({pct(p1.get('claimed_total', 0), p1.get('definitive_total', 0))})"
    syn2_txt = f"{fmt(p2.get('claimed_total', 0))} of {fmt(p2.get('definitive_total', 0))} definitive Pass 2 responses ({pct(p2.get('claimed_total', 0), p2.get('definitive_total', 0))})"
    kpi = f"""
<div class="kpi">
  <div class="box"><div class="num">{fmt(TOTAL)}</div><div class="lbl">snapshot entries audited (29,484 testable + 646 untestable)</div></div>
  <div class="box"><div class="num">{fmt(accepted_total)}</div><div class="lbl">accepted of 29,484 testable ({pct(accepted_total, TESTABLE)}): {fmt(accepted_primary)} primary + {fmt(accepted_rescue)} rescue</div></div>
  <div class="box"><div class="num">{fmt(accepted_for_merge_total)}</div><div class="lbl">new validated entries merged</div></div>
  <div class="box"><div class="num">{fmt(merged_total)}</div><div class="lbl">Ominis {VER} catalog after merge</div></div>
</div>"""

    toc = """
<table class="toc"><tbody>
<tr><td><a href="#s1">1. Scope and manifest</a></td><td>snapshot, dedup, testable vs untestable, coverage grid</td></tr>
<tr><td><a href="#s2">2. Methodology</a></td><td>corpus resolution, two-handle protocol, retry, rescue, audit, hard phase, synthetic sweeps</td></tr>
<tr><td><a href="#s3">3. Final outcome table and accepted split</a></td><td>taxonomy, definitions, split acceptance columns, merge result</td></tr>
<tr><td><a href="#s4">4. Retry delta</a></td><td>17,246 transient outcomes retried; bucket transitions</td></tr>
<tr><td><a href="#s5">5. Control results and synthetic-handle sweeps</a></td><td>unclaimed control coverage, rescue controls, impossible-handle sweeps</td></tr>
<tr><td><a href="#s6">6. Hard-phase results</a></td><td>646 untestable entries; 645 attempted; outcomes by reason</td></tr>
<tr><td><a href="#s7">7. Sampling and reproducibility receipts</a></td><td>receipts, audit re-check reconciliation, conflicts, dataset package</td></tr>
<tr><td><a href="#s8">8. Limitations</a></td><td>scope, vantage point, denominators, point-in-time caveats</td></tr>
<tr><td><a href="#s9">9. SPR posture</a></td><td>observed, not verified; no new SPR verdict</td></tr>
<tr><td><a href="#s10">10. Case study</a></td><td>timeline, Maigret's own weak-signal metadata, synthetic protocol, results, deliverable package</td></tr>
<tr><td><a href="#s11">11. Conclusion and standard</a></td><td>HTTP 200/2xx as transport signal, not proof</td></tr>
<tr><td>Appendix A</td><td>full 30,130-row per-source ledger with receipts</td></tr>
</tbody></table>"""

    html_parts = []
    A = html_parts.append

    A(f"""
<div class="cover">
  <div class="brandrow">
    <img src="{ICON_URI}" alt="Ominis-OSINT emblem">
    <div><div class="bk">AnonCatalyst · WinterGate Intelligence Collective (WIC)</div><div class="bn">Ominis-OSINT · Identity Verification Engine · Official Validation Study</div></div>
  </div>
  <div class="kicker">Official Validation Study · Version {REPORT_VERSION}</div>
  <div class="rule"></div>
  <h1>Falsification Study:<br>HTTP 200 vs. Identity Verification</h1>
  <div class="sub">A complete audit of the 25 December 2026 Maigret username database (30,130 entries): two-handle evidence-first validation of every testable entry, retry delta, multi-username rescue, synthetic-handle falsification sweeps, hard-phase attempts, reproducibility receipts and the evidence-validated merge into Ominis-OSINT {VER}.</div>
  <div class="chips"><span>Ominis-OSINT {VER}</span><span>{fmt(TOTAL)} entries audited</span><span>{fmt(TESTABLE)} testable</span><span>{fmt(accepted_total)} accepted</span><span>{fmt(merged_total)} catalog entries</span><span>Report v{REPORT_VERSION}</span></div>
  <div class="meta">
    <p><b>Date:</b> {REPORT_DATE} &nbsp;·&nbsp; <b>Report version:</b> {REPORT_VERSION} &nbsp;·&nbsp; <b>Ominis-OSINT release:</b> {VER}</p>
    <p><b>Study snapshot:</b> soxoj/maigret commit <code>{SNAPSHOT_COMMIT}</code> ({SNAPSHOT_DATE}), <code>maigret/resources/data.json</code> (30,130 site keys, 36 engines) and <code>sites.md</code>.</p>
    <p><b>Scope:</b> all <b>{fmt(TOTAL)}</b> entries in the snapshot (29,108 enabled): <b>{fmt(TESTABLE)}</b> testable entries received the full protocol; <b>{fmt(UNTESTABLE)}</b> untestable entries are documented individually and 645 of them were attempted in the hard phase.</p>
    <p><b>Publisher:</b> AnonCatalyst — WinterGate Intelligence Collective (WIC) &nbsp;·&nbsp; <b>Software:</b> Ominis-OSINT {VER}</p>
  </div>
  <div class="foot">Evidence-first validation report · AnonCatalyst / WinterGate Intelligence Collective (WIC) · Ominis-OSINT. Point-in-time observations; no allegation is made about the intent of any project or maintainer. Raw per-source data, the negative dataset, the harness and a SHA-256 manifest accompany this report.</div>
</div>
<div class="brandbar"><img src="{ICON_URI}" alt=""><div><div class="bt">Ominis-OSINT · Validation Study · AnonCatalyst</div><div style="font-size:7.4pt;color:#9d96bd">WinterGate Intelligence Collective (WIC)</div></div><div class="bs">{fmt(TOTAL)} entries · {fmt(TESTABLE)} testable · {fmt(accepted_total)} accepted · {fmt(merged_total)} catalog</div></div>
<h2 style="margin-top:2mm" id="contents">Document map — how to read and explore this report</h2>
<p>This report is built to be read in layers. Start with the <b>at-a-glance KPIs</b> in Section 1, follow the numbered sections for the evidence and definitions, and use <b>Appendix A</b> as the searchable per-source ledger. Every section title in the contents below is a clickable link, and the PDF bookmarks panel lists every section and appendix part.</p>
<div class="dochow">
  <a class="card" href="#s1"><b>1 · Scope &amp; manifest</b><br>Snapshot identity, manifest resolution, dedup, testable vs untestable reasons and the coverage grid of every pass.</a>
  <a class="card" href="#s2"><b>2 · Methodology</b><br>Two-handle protocol, retry, multi-username rescue, audit reconciliation, hard phase and synthetic sweeps.</a>
  <a class="card" href="#s3"><b>3 · Final outcomes &amp; accepted split</b><br>Mutually exclusive taxonomy, definitions, check-type and engine tables, “Reading the detail tables” findings and the merge result.</a>
  <a class="card" href="#s4"><b>4–5 · Retry delta &amp; controls</b><br>Retry-stage transitions, control coverage, rescue outcomes and the impossible-handle sweeps.</a>
  <a class="card" href="#s6"><b>6–7 · Hard phase &amp; receipts</b><br>645 hard-phase attempts, receipt gate, audit reconciliation, conflicts, dataset package and sample receipts.</a>
  <a class="card" href="#s8"><b>8–11 · Limits, SPR, case study, conclusion</b><br>Limitations, SPR posture, timeline, Maigret’s own metadata and the verification standard.</a>
  <div class="card"><b>Appendix A · Full ledger</b><br>All 30,130 entries sorted by verification result then site name, with claimed/unclaimed signals and receipts.</div>
  <div class="card"><b>Data &amp; negative dataset</b><br><code>data/validation-results-final.csv</code>, synthetic telemetry, <code>negative-dataset/</code> (SQLite + CSV + JSONL) and <code>tools/maigret_study/</code>.</div>
</div>
<h3 style="margin-top:4mm">Contents</h3>
{toc}
<h3>Find it fast</h3>
<table class="quickref"><tbody>
<tr><td>Was site X accepted, and why?</td><td>Search the site name in <b>Appendix A</b> → “Verification result” + “Why / detail”; exact numbers in <code>data/validation-results-final.csv</code>.</td></tr>
<tr><td>What does blocked_unverified or error_unverified mean?</td><td>§3.1–3.2 (definitions + observed sub-reasons): unverified is unusable for coverage, never counted as rejected, and not proof of a dead account.</td></tr>
<tr><td>Which engines / check types perform best?</td><td>§3.5–3.6, including “Reading the detail tables — the strongest findings”.</td></tr>
<tr><td>How many entries were retried, rescued or re-checked?</td><td>§4 (retry delta), §5.1–5.2 (controls, rescue), §7.3 (audit reconciliation).</td></tr>
<tr><td>What happened to the 646 untestable entries?</td><td>§6 (hard phase); Appendix A rows marked HARD PHASE / UNTESTABLE.</td></tr>
<tr><td>How do I verify a content hash or timestamp?</td><td>§7.1–7.2 (receipt fields and coverage); receipts are printed in Appendix A and full hashes are in the CSV.</td></tr>
<tr><td>Where is the negative dataset?</td><td>§7.4 and §10.5; files in <code>docs/approach/audits/maigret-2026-12/negative-dataset/</code> (22,201 rows).</td></tr>
<tr><td>What is the catalog after merge?</td><td>§3.7: 5,110 base + 7,390 new validated = 12,500 entries (12,322 unique templates).</td></tr>
</tbody></table>
<h3>Key terms at a glance</h3>
<div class="glossary">
<div class="term"><dt>profile_match · weak_mention · not_found · blocked · error</dt><dd>The five Ominis response states. Only <code>profile_match</code> (handle-bound profile evidence in the page) counts as positive evidence; metadata-only or incidental mentions are <code>weak_mention</code>; <code>not_found</code> means no profile evidence; <code>blocked</code> / <code>error</code> mean the check could not complete.</dd></div>
<div class="term"><dt>claimed vs unclaimed check</dt><dd><b>Claimed</b> = test using the entry’s real sample handle. <b>Unclaimed</b> = the same template tested with a known-nonexistent handle (the control).</dd></div>
<div class="term"><dt>unclaimed control</dt><dd>The known-nonexistent handle run on the same template. Acceptance requires claimed <code>profile_match</code> <b>and</b> control <code>not_found</code>: if the control also matches, the site accepts any name (echo / soft-404).</dd></div>
<div class="term"><dt>blocked_unverified / error_unverified</dt><dd>The check could not complete (WAF/CAPTCHA/403/429 or timeout/TLS/DNS/connection/5xx after retry). Unusable for coverage; never counted as rejected; not proof of a dead account.</dd></div>
<div class="term"><dt>accepted / rejected / unverified</dt><dd>Accepted = claimed <code>profile_match</code> + control <code>not_found</code>. Rejected = the claimed check produced no profile evidence (or the control failed). Unverified = the check could not complete; kept out of both accepted and rejected.</dd></div>
<div class="term"><dt>accepted_after_multiuser_rescue</dt><dd>Accepted via an alternate real claimed handle plus two clean controls — tracked as its own bucket, never mixed into primary accepted.</dd></div>
<div class="term"><dt>check type · engine / direct · probe template</dt><dd><b>Check type</b> = evidence required: <code>message</code> (a presence marker in the response body), <code>response_url</code> (final URL/redirect), <code>status_code</code> (HTTP status only). <b>Engine</b> = Maigret’s checker or <code>direct</code>; <b>probe template</b> = URL pattern with <code>{{u}}</code> for the handle.</dd></div>
<div class="term"><dt>presence marker / matched marker</dt><dd>The text, HTML or JSON snippet the check looked for in the response; “Matched marker” is the snippet that satisfied the check (truncated in tables; empty = none).</dd></div>
<div class="term"><dt>synthetic handle · CLAIMED · AVAILABLE · definitive · FP rate</dt><dd>A random handle that cannot exist. <b>CLAIMED</b> = reported as existing (false positive); <b>AVAILABLE</b> = correctly reported not found; <b>definitive</b> = claimed + available; <b>FP rate</b> = claimed ÷ definitive. <b>P1/P2</b> = Pass 1 / Pass 2.</dd></div>
<div class="term"><dt>echo / soft-404</dt><dd>A site that returns a success-looking page for every username, including nonexistent ones. The unclaimed control exposes it; such entries are rejected, not accepted.</dd></div>
<div class="term"><dt>hard phase</dt><dd>Explicit fallback attempts for the 646 entries the primary protocol could not test (e.g. non-ASCII handles or missing placeholders). See §6.</dd></div>
<div class="term"><dt>merge-eligible · merged · not merged</dt><dd><b>Merged</b> = accepted, new and not upstream-disabled, so it was added to the Ominis catalog. <b>Not merged</b> = accepted but already covered by the base catalog (template/host overlap) or disabled upstream.</dd></div>
<div class="term"><dt>receipt</dt><dd><code>fetched_at</code> (UTC) + <code>content_sha256</code> of the fetched response — shown as the first 12 hex chars in Appendix A, full 64-hex in the CSV.</dd></div>
<div class="term"><dt>audit reconciliation</dt><dd>Latest observation wins: 15,400 rows re-checked with fresh receipts; 1,043 differences disclosed; 198 prior acceptances not re-confirmed, 216 added to primary accepted (+4 rescue).</dd></div>
<div class="term"><dt>denominator · SPR</dt><dd>Every percentage states its base (“of testable” = of 29,484; “of all entries” = of 30,130; “of definitive” = claimed + available only). <b>SPR</b> = Software Passport Record; its state remains <b>observed</b>, not verified; next refresh 2027-01-23.</dd></div>
</div>
""")

    A(f"""
<div class="page-break"></div>
<h2 id="s1">1. Scope and manifest</h2>
<h3>1.1 Snapshot identity</h3>
<p>The corpus is the Maigret repository at commit <code>{SNAPSHOT_COMMIT}</code> (25 December 2026), file <code>maigret/resources/data.json</code>: <b>{fmt(TOTAL)}</b> site keys and 36 engine definitions. The snapshot files were hashed for this study: <code>data.json</code> SHA-256 <span class="mono">a7045b14703f312ab35d1332ca74c4b16e852c5b87915eb650524a172921ceca</span> (10.14 MB) and <code>sites.md</code> SHA-256 <span class="mono">490905fc87e5840c715f90a3af6364218dc1b535c0256b2f373261f3dc98a217</span>. The 22 December 2026 snapshot referenced in earlier notes (28,767 entries / 27,739 enabled / 41.52% weak-signal / 29.63% status-code-only) is retained in the timeline (Section 10.1); the audit itself covers only the 25 December snapshot.</p>

<h3>1.2 Manifest resolution and dedup</h3>
<p>Entries are resolved the way Maigret resolves them: engine defaults are merged, site fields override, then <code>{{urlMain}}</code>, <code>{{urlSubpath}}</code> and <code>{{username}}</code> are substituted. Resolution produced <b>{fmt(TOTAL)}</b> entries: <b>{fmt(TESTABLE)} testable</b> and <b>{fmt(UNTESTABLE)} untestable</b>. Raw run records were deduplicated latest-wins by site name: {fmt(S.get('dedup', {}).get('raw_lines', 0))} raw lines became {fmt(S.get('dedup', {}).get('unique_names', 0))} unique names ({fmt(S.get('dedup', {}).get('duplicates_removed', 0))} duplicate lines removed, {pct(S.get('dedup', {}).get('duplicates_removed', 0), S.get('dedup', {}).get('raw_lines', 0))}); {fmt(S.get('dedup', {}).get('invalid_lines', 0))} invalid lines; {fmt(S.get('dedup', {}).get('missing_manifest_names', 0))} manifest names missing from the run.</p>
<ul>
<li><b>Testable ({fmt(TESTABLE)}):</b> the entry resolves to an HTTP(S) template containing <code>{{username}}</code>, supplies Maigret <code>usernameClaimed</code> and <code>usernameUnclaimed</code> values inside Ominis's documented username grammar (<code>[A-Za-z0-9._-]+</code>), and does not require a non-GET/payload request or a regexCheck that rejects the supplied test handles.</li>
<li><b>Upstream-disabled:</b> {fmt(S.get('upstream_disabled_testable', 0))} testable entries and {fmt(S.get('upstream_disabled_untestable', 0))} untestable entries carry Maigret's own <code>disabled</code> flag. Testable disabled entries were still probed (so their behaviour is measured) but are never merged. The enabled testable scope is {fmt(TESTABLE - S.get('upstream_disabled_testable', 0))} entries; that is the scope of the synthetic-handle sweeps (Section 5.3).</li>
<li><b>Untestable ({fmt(UNTESTABLE)}):</b> never silently dropped, never folded into accepted or rejected. They are listed individually in Appendix A and the negative dataset, and 645 of 646 were attempted explicitly in the hard phase (Section 6).</li>
</ul>
<p class="small">All percentages in this report state their denominator. "Of testable" means of {fmt(TESTABLE)} testable entries; "of all entries" means of {fmt(TOTAL)}; synthetic-handle "definitive" means claimed + available responses only (unknown / transport-error / skipped excluded); "of retried" means of {fmt(RS.get('retried', 0))} retried entries; "of rescue targets" means of {fmt(MU.get('targets', 0))}; "of attempted" means of {fmt(len(hard_attempted))} hard-phase attempts.</p>

<h3>1.3 Untestable reasons ({fmt(UNTESTABLE)} entries)</h3>
{simple_table(['Untestable reason', 'Entries', '% of 646 untestable', '% of all 30,130'], untest_rows, widths=[40, 16, 22, 22])}

<h3>1.4 Coverage grid: every pass and its denominator</h3>
{simple_table(['Pass / dataset', 'Scope', 'Entries / rows', 'Notes'], widths=[23, 25, 17, 35], data_rows=[
    ('Manifest (resolved snapshot)', 'all snapshot entries', fmt(TOTAL), f'{fmt(TESTABLE)} testable + {fmt(UNTESTABLE)} untestable'),
    ('Primary validation (claimed + conditional control)', 'testable entries', fmt(TESTABLE), f'{fmt(TESTABLE)}/{fmt(TESTABLE)} processed; claimed handle first, unclaimed control only when claimed = profile_match'),
    ('Retry pass (all four transient buckets)', 'transient outcomes from primary', fmt(RS.get('retried', 0)), 'claimed_error, claimed_blocked, unclaimed_error, unclaimed_blocked'),
    ('Multi-username rescue', 'rejected_claimed_not_found + rejected_claimed_weak_mention rows', fmt(MU.get('targets', 0)), f'{fmt(MU.get("tested", 0))} tested; up to 2 alternate real claimed handles; 2 unclaimed controls on any match'),
    ('Final audit / receipt re-check (reconciliation)', 'testable rows lacking stored receipts', fmt(audit_tested), f'{fmt(audit_consistent)} consistent; {fmt(audit_conflicts)} differences disclosed and reconciled in Section 7'),
    ('Hard phase', 'untestable entries', f'{fmt(len(hard_attempted))} attempted + {fmt(len(hard_not_attempted))} not attempted', 'Byond has no test handles'),
    ('Synthetic-handle sweep Pass 1', 'enabled testable entries', fmt(p1.get('total_rows', 0)), f'handle {handles.get("pass1", "")}'),
    ('Synthetic-handle sweep Pass 2', 'enabled testable entries', fmt(p2.get('total_rows', 0)), f'handle {handles.get("pass2", "")}'),
])}
""")

    A(f"""
<h2 id="s2">2. Methodology</h2>
<h3>2.1 Corpus and resolution</h3>
<p>The corpus is <code>soxoj/maigret</code> commit <code>{SNAPSHOT_COMMIT}</code> ({SNAPSHOT_DATE}), <code>maigret/resources/data.json</code>: {fmt(TOTAL)} site keys + 36 engines. Resolution merges engine defaults and site overrides, substitutes <code>{{urlMain}}</code>/<code>{{urlSubpath}}</code>, and classifies each entry as testable ({fmt(TESTABLE)}) or untestable ({fmt(UNTESTABLE)}) using the criteria in Section 1.2. Overlap with the existing {fmt(base_catalog)}-entry Ominis catalog was computed on exact URL template and host before merge: among the {fmt(TESTABLE)} testable entries, {fmt(dict(S.get('overlap_testable', [])).get('overlap_template', 0))} share an exact template and {fmt(dict(S.get('overlap_testable', [])).get('overlap_host', 0))} share only a host with the base catalog; {fmt(dict(S.get('overlap_testable', [])).get('new', 0))} are new.</p>

<h3>2.2 Ominis two-handle evidence-first protocol</h3>
<p>Every testable entry was checked with Ominis's own <code>check_one</code> validator (the same validation layer used by <code>ominis username</code>). HTTP 200 is a claim to inspect, never a hit. Each response is classified into one of Ominis's five states — <code>profile_match</code>, <code>weak_mention</code>, <code>not_found</code>, <code>blocked</code>, <code>error</code> — after applying, in order: bot/CAPTCHA/WAF and rate-limit detection (HTTP 401/403/407/429/999, JS challenges, Cloudflare and maintenance pages); soft-404 and embedded missing-page checks; platform/false-positive checks (login walls and forms, search pages, parked domains, placeholder/template pages, JS app shells, raw JSON echoes, utility redirects); and handle-bound evidence checks (rendered profile content, structured identity fields, JSON-LD, or metadata with rendered structural support). Metadata-only or incidental handle mentions are downgraded to <code>weak_mention</code> and never accepted.</p>
<ul>
<li><b>Claimed then control.</b> For each entry the Maigret-supplied claimed handle was fetched first. <b>Only if</b> the claimed result was <code>profile_match</code> was the Maigret-supplied unclaimed handle fetched with the same template and validator.</li>
<li><b>Acceptance rule.</b> Accepted only when claimed = <code>profile_match</code> <b>and</b> unclaimed control = <code>not_found</code>, with both checks run. The final dataset records this split explicitly in the columns <code>claimed_profile_match</code>, <code>unclaimed_control_ran</code>, <code>unclaimed_not_found</code> and <code>accepted_both_checks</code>; acceptance requires both. Because controls only ran where the claimed handle matched, control coverage is disclosed in Section 5.1 rather than implied for every row.</li>
<li><b>Blocked and errored outcomes are unverified.</b> A check that ends <code>blocked</code> or <code>error</code> is reported as <code>blocked_unverified</code> / <code>error_unverified</code> and is never counted as rejected, before or after retry.</li>
<li><b>Primary pass parameters:</b> 80 concurrent workers, 7-second request timeout, no extra retries, normal GET requests with browser-like headers, no proxy, no authentication, no attempt to defeat access controls ({fmt(TESTABLE)} entries; phase completed in 1h11m).</li>
</ul>

<h3>2.3 Retry pass (all four transient buckets)</h3>
<p>Every testable entry whose primary outcome was transient in either the claimed or the unclaimed check — claimed_error, claimed_blocked, unclaimed_error, unclaimed_blocked — was re-run in a second pass: {fmt(RS.get('retried', 0))} entries, 72 workers, 12-second timeout, one HTTP retry for 403/407/429/503, 67.9 minutes. Retry outcomes replace the transient outcome for that entry (latest-wins per source, never double-counted); the pre-retry and post-retry buckets are published as the retry delta in Section 4. Entries still blocked or errored after retry stay unverified.</p>

<h3>2.4 Multi-username rescue</h3>
<p>To test whether rejected sources were false negatives caused by the single Maigret-supplied claimed handle, every entry whose claimed handle ended <code>not_found</code> or <code>weak_mention</code> after primary+retry ({fmt(MU.get('targets', 0))} entries) was retried with up to two alternate real claimed handles drawn from Maigret's known-existing handle pool, using the same template and validator. On any match, two fresh unclaimed controls were fetched: the source's supplied unclaimed handle and a second random non-existent handle. Rescue acceptance requires the alternate handle to return <code>profile_match</code> and both controls to return <code>not_found</code>. Rescue-derived acceptances are kept in their own taxonomy bucket <code>accepted_after_multiuser_rescue</code> — never mixed into primary <code>accepted</code> — and a rescue that hits blocked/error is recorded as unverified, not as rejection. Parameters: 80 workers, 8-second timeout, 81.5 minutes.</p>

<h3>2.5 Final audit and receipt backfill</h3>
<p>Because the primary runner version in flight did not persist <code>fetched_at</code>/<code>content_sha256</code> for primary-only rows, a final audit pass re-fetched every testable row lacking receipts ({fmt(audit_tested)} entries: all primary-only rows plus retried error rows without a response) and re-applied the protocol: 80 workers, 8-second timeout, one retry. The audit records fresh receipts and compares the fresh taxonomy with the recorded one; its outcome is the <b>latest recorded observation</b> for those rows (latest observation wins): the re-checked bucket and receipts become the row's final record, while the pre-audit bucket and evidence are preserved in <code>original_taxonomy_bucket</code> / <code>pre_audit_*</code> and <code>audit_*</code> columns. All {fmt(audit_conflicts)} differences are disclosed and reconciled in Section 7.3; nothing is silently overwritten.</p>

<h3>2.6 Hard phase for untestable entries</h3>
<p>All {fmt(UNTESTABLE)} untestable entries were re-examined with explicit fallback attempts: percent-encoding of non-ASCII/punctuation handles for the URL (the raw handle is still matched against page evidence); using Maigret's supplied identifier-type values (numeric/ID handles); GET fallback for non-GET request methods; <code>https://</code> prefix for relative templates; a regex-compliant regenerated unclaimed handle when regexCheck rejects Maigret's test handle; and a path-append fallback for templates without a placeholder. Each attempt uses the same two-handle rule (claimed <code>profile_match</code> + unclaimed <code>not_found</code>) and the same unverified distinction; hard-phase acceptances are reported separately (Section 6) and never folded into the testable taxonomy. One entry (Byond) supplies no test usernames and cannot be attempted; it is recorded as structurally untestable.</p>

<h3>2.7 Synthetic-handle falsification sweeps</h3>
<p>Two guaranteed-nonexistent handles were generated for this study: <code>{esc(handles.get('pass1', ''))}</code> (Pass 1) and <code>{esc(handles.get('pass2', ''))}</code> (Pass 2). Both are random, non-dictionary strings. Each pass probed every enabled testable entry ({fmt(p1.get('total_rows', 0))}) using Maigret's own rules: probe URL from <code>urlProbe</code> if present else <code>url</code>, <code>{{urlMain}}</code>/<code>{{urlSubpath}}</code>/<code>{{username}}</code> substituted, GET with redirects except <code>checkType=response_url</code>. Responses were evaluated with Maigret's decision logic: <b>status_code</b> = CLAIMED on any 2xx; <b>message</b> = CLAIMED when a presence marker matches (or any non-empty body when no presence marker exists) and no absence marker matches; <b>response_url</b> = CLAIMED on 2xx + presence marker. Maigret's own error-page detector (loaded from the cloned repository) classified bot/CAPTCHA/login/HTTP errors as UNKNOWN. A synthetic CLAIMED under these rules is a false positive by construction. Telemetry per probe: HTTP status, final URL, body length, SHA-256 of the fetched bytes (first 400 KB), page title/OG title/description/canonical link, matched presence/absence markers, handle-echo flags, error kind/detail, fetch timestamp and elapsed time. Outcomes: <b>claimed</b>, <b>available</b>, <b>unknown</b> (Maigret error detection), <b>transport_error</b> (timeout/DNS/TLS/connection), <b>skipped_regex_check_rejects_synthetic_handle</b>. Definitive denominator = claimed + available; unknown, transport error and skipped rows are excluded from the false-positive rate and reported alongside it. <b>Exactly two passes</b> were run in this release window (concurrency 60, 8-second timeout each); a 3–5 pass schedule over 24–48 hours was <b>not</b> performed and is a stated limitation (Section 8).</p>

<h3>2.8 Operational limits and data provenance</h3>
<p>All probes were direct, unauthenticated normal GET requests from a single network vantage point with no proxy and no evasion. Every per-source row records claimed/unclaimed usernames, signals, HTTP status, final URL, page title, detail, elapsed seconds, fetch timestamp, content SHA-256 and pass history. Machine-readable outputs: <code>data/validation-results-final.csv</code> (all {fmt(TOTAL)} rows), Appendix A (full ledger in this PDF), and the negative dataset (Section 7.4).</p>
""")

    A(f"""
<h2 id="s3">3. Final outcome table and accepted split</h2>
<h3>3.1 Mutual-exclusion taxonomy (testable entries, denominator {fmt(TESTABLE)})</h3>
{simple_table(['Taxonomy bucket', 'Entries', '% of 29,484 testable', '% of all 30,130'], outcome_rows, widths=[40, 14, 23, 23])}
<p class="small">Closure: {fmt(accepted_total)} accepted + {fmt(rejected_subtotal)} rejected + {fmt(unverified_subtotal)} unverified = {fmt(TESTABLE)} testable; + {fmt(UNTESTABLE)} untestable = {fmt(TOTAL)} entries. Rejected subtotal excludes blocked/errored unverified rows. Sub-buckets of the unverified buckets:</p>
{simple_table(['Unverified bucket', 'Component', 'Entries'], sub_rows, widths=[28, 52, 20])}
<h4>What the {fmt(unverified_subtotal)} unverified entries are actually made of (observed sub-reasons)</h4>
{simple_table(['Unverified bucket', 'Observed reason', 'Entries', '% of bucket'], unv_reason_rows, widths=[17, 55, 13, 15])}

<h3>3.2 Taxonomy definitions</h3>
{simple_table(['Bucket', 'Definition applied in this study'], defs_rows, widths=[29, 71])}
<div class="callout"><b>What "unverified" means — and what it does not.</b> <code>blocked_unverified</code> ({fmt(len(blocked_rows))} rows) and <code>error_unverified</code> ({fmt(len(error_rows))} rows) are checks that could not produce a page-evidence verdict, even after retry. For catalogue and coverage purposes these links are <b>unusable</b>: not accepted, not merged, no validated coverage; and they are <b>never</b> counted as rejected. But unverified is not one thing. <b>Some sub-reasons are effectively dead or broken links:</b> {fmt(n_tls)} TLS/SSL certificate failures (a verifying HTTPS client cannot use the link) and {fmt(n_dns)} DNS resolution failures (the domain did not resolve). <b>Others may be transient, throttled or protective, not dead:</b> {fmt(n_timeout)} timeouts, {fmt(n_conn)} connection failures, {fmt(n_http503)} HTTP 503 and {fmt(n_other_net)} other network/HTTP failures; and the blocked bucket is overwhelmingly the site refusing automated checks while alive — CAPTCHA {fmt(n_captcha)}, bot-protection/JS challenge {fmt(n_bot)}, HTTP 403 {fmt(n_403)}, 401 {fmt(n_401)}, 429 {fmt(n_429)}, rate-limited {fmt(n_rate)}. So "unverified" does <b>not</b> mean "no account exists" or automatically "dead": it means this study could not confirm or refute profile evidence from this vantage point at that time, and the entry stays out of both accepted and rejected totals with its actual sub-reason recorded. Rejection is equally bounded: <code>rejected_*</code> means the claimed-handle probe (or the control) failed the evidence rule at the recorded fetch — including non-200 responses such as 404/410 and 500/502/520/521/530 — not a claim that the site itself is dead or that no account could exist under another handle.</div>

<h3>3.3 Accepted split: explicit claimed/control columns</h3>
<p>Acceptance requires both conditions: claimed handle = <code>profile_match</code> <b>and</b> unclaimed control = <code>not_found</code>, both checks having run. Counts below are rows in the final dataset; rescue rows show the winning alternate claimed handle in <code>claimed_profile_match</code> and the first of two controls in <code>unclaimed_not_found</code> (both controls must be not_found).</p>
{simple_table(['Bucket', 'Entries', 'Claimed profile_match = Y', 'Unclaimed control ran = Y', 'Unclaimed control not_found = Y', 'Accepted (all true)'], split_rows, widths=[22, 9, 18, 16, 19, 16])}
<div class="callout ok"><b>Accepted:</b> {fmt(accepted_total)} of {fmt(TESTABLE)} testable entries ({pct(accepted_total, TESTABLE)}) and {pct(accepted_total, TOTAL)} of all {fmt(TOTAL)} entries — {fmt(accepted_primary)} primary acceptances plus {fmt(accepted_rescue)} acceptances after multi-username rescue. Every one of the {fmt(accepted_total)} has claimed_profile_match = Y, unclaimed_control_ran = Y and unclaimed_not_found = Y. Raw database size ({fmt(TOTAL)} entries; 29,108 enabled upstream) is not validated coverage: the evidence-first accepted total is {fmt(accepted_total)}.</div>

<h3>3.4 Rejected and unverified reasons (observed)</h3>
<p>The table lists the most frequent reason buckets parsed from per-source evidence among the {fmt(TESTABLE - accepted_total)} non-accepted testable entries (denominator {fmt(TESTABLE)} testable entries). The complete per-row reason is in Appendix A and the CSV.</p>
{simple_table(['Reason bucket (parsed from per-source evidence)', 'Entries', '% of 29,484 testable'], reason_rows, widths=[64, 16, 20])}

<h3>3.5 Results by Maigret check type</h3>
<p class="tblnote"><b>How to read this table:</b> <b>check type</b> is the evidence Ominis required from the page — <code>message</code> = a presence marker in the response body, <code>response_url</code> = the final URL/redirect target, <code>status_code</code> = HTTP status only. <b>Acceptance rate</b> = accepted ÷ testable entries for that check type using the study rule (claimed <code>profile_match</code> + unclaimed <code>not_found</code>). <b>Blocked</b> and <b>Error</b> are unverified outcomes and are not counted as rejected.</p>
{simple_table(['Effective Maigret check type', 'Testable', '% of testable', 'Claimed profile_match', 'Accepted', 'Acceptance rate', 'Blocked (unverified)', 'Error (unverified)'], checktype_rows, widths=[23, 10, 10, 13, 11, 12, 11, 10])}
<p class="small">Acceptance = claimed <code>profile_match</code> + unclaimed <code>not_found</code> under the Ominis protocol at this snapshot. "Claimed profile_match" counts entries where the claimed check already matched (including rows later rejected by the control or left unverified by a blocked/errored control). Low acceptance on a high-volume check type is the observed result of applying evidence-first validation once, without site-specific tuning.</p>

<h3>3.6 Results by engine (top 16 engines by testable entries)</h3>
{simple_table(['Engine (or direct)', 'Testable', 'Claimed profile_match', 'Accepted', 'Acceptance rate', 'Blocked', 'Error'], engine_rows, widths=[24, 12, 14, 12, 16, 11, 11])}
<div class="callout"><b>Reading the detail tables — the strongest findings.</b>
<ul>
<li><b>Login walls are the #1 failure mode, not 404s:</b> {fmt(login_wall_n)} of {fmt(TESTABLE)} testable entries ({pct(login_wall_n, TESTABLE)}) failed on a login wall/form page versus only {fmt(http404_n)} ({pct(http404_n, TESTABLE)}) explicit HTTP 404 on the claimed handle — the "HTTP 200 vs. profile" thesis in one number.</li>
<li><b>Engine quality varies sharply:</b> structured JSON/API checks survive — {eng_rate_line('DiscourseJson')}, {eng_rate_line('Discourse')}, {eng_rate_line('Gitea')} — while generic forum templates collapse — {eng_rate_line('phpBB/Search')}, {eng_rate_line('Invision')}, {eng_rate_line('SMF')}, {eng_rate_line('uCoz')}; {eng_rate_line('direct')} and {eng_rate_line('XenForo')} sit in between.</li>
<li><b>Check-type nuance (expect pushback):</b> status_code checks accept at {pct(_ts_status.get('accepted', 0), _ts_status.get('total', 0))} ({fmt(_ts_status.get('accepted', 0))} of {fmt(_ts_status.get('total', 0))}) while message checks accept at {pct(_ts_message.get('accepted', 0), _ts_message.get('total', 0))} ({fmt(_ts_message.get('accepted', 0))} of {fmt(_ts_message.get('total', 0))}). Acceptance is not "status_code bad": message/soft-404/echo detection catches far more non-profile HTTP 200 pages, and status_code outcomes include {fmt(_ts_status.get('blocked', 0))} blocked_unverified + {fmt(_ts_status.get('error', 0))} error_unverified (unresolved, excluded from the acceptance rate).</li>
<li><b>Rescue was bounded:</b> {fmt(MU.get('targets', 0))} targets tested → {fmt(MU.get('accepted_total_after_rescue', 0))} accepted ({pct(MU.get('accepted_total_after_rescue', 0), MU.get('targets', 0))}); alternate handles did not rescue the bulk of rejected sources.</li>
</ul></div>

<h3>3.7 Merge result (Ominis-OSINT {VER})</h3>
{simple_table(['Merge metric', 'Value'], merge_rows, widths=[72, 28])}
{simple_table(['Accepted group', 'Accepted', 'Merge-eligible', 'Not merged', 'Exclusive reason (upstream-disabled &gt; overlap)'], not_merge_rows, widths=[26, 12, 13, 11, 38])}
<p class="small">Primary accepted is shown <b>post-audit reconciliation ({fmt(len(acc_primary_rows))})</b>; the pre-audit primary count was {fmt(PRE_AUDIT_PRIMARY_ACCEPTED)} (+{fmt(len(acc_primary_rows) - PRE_AUDIT_PRIMARY_ACCEPTED)} net; Section 7.3). Only accepted, new, non-upstream-disabled entries were merged; accepted entries that already overlap the base catalog ({fmt(base_catalog)} entries) or are upstream-disabled are counted as accepted but not merged. The merge added {fmt(added)} entries after its own template dedupe and produced a shipped catalog of <b>{fmt(merged_total)}</b> entries ({fmt(unique_merged)} unique URL templates), categorised across {len(MERGE.get('added_categories', {}))} categories and {len(MERGE.get('added_engines', {}))} engine families. Without validation the raw snapshot would have suggested {fmt(TOTAL)} entries; the evidence-first catalog is {fmt(merged_total)}.</p>

<h3>3.8 Representative discarded entries (observed)</h3>
{simple_table(['Why discarded (bucket)', 'Site', 'Probe template', 'Claimed signal/status', 'Observed detail (truncated)'], discard_examples, widths=[21, 17, 24, 16, 22])}

<h3>3.9 Representative accepted new entries</h3>
<p class="small">Primary accepted, merge-eligible (sample of 10, sorted by name):</p>
{simple_table(['Site', 'Probe template', 'Engine', 'Check type', 'Claimed handle (source example)', 'Unclaimed handle'], acc_primary_examples, widths=[15, 25, 11, 10, 20, 19])}
<p class="small">Accepted after multi-username rescue, merge-eligible (sample of 10):</p>
{simple_table(['Site', 'Probe template', 'Engine', 'Check type', 'Rescue winning handle', 'Control handle (1 of 2)'], acc_rescue_examples, widths=[15, 25, 11, 10, 20, 19])}
""")

    A(f"""
<h2 id="s4">4. Retry delta (all four transient buckets)</h2>
<p>After the primary pass, {fmt(RS.get('retried', 0))} testable entries were in a transient bucket: {fmt(retry_init.get('blocked_unverified', 0))} blocked and {fmt(retry_init.get('error_unverified', 0))} errored (claimed or unclaimed). All {fmt(RS.get('retried', 0))} were retried (72 workers, 12 s timeout, one retry, 67.9 minutes). The retry moved <b>{fmt(RS.get('moved_to_accepted', 0))}</b> entries to accepted and <b>{fmt(RS.get('moved_to_rejected', 0))}</b> to rejected; <b>{fmt(RS.get('stayed_blocked_unverified', 0))}</b> remained blocked_unverified and <b>{fmt(RS.get('stayed_error_unverified', 0))}</b> remained error_unverified. The published retry delta below is the complete pre-retry → post-retry transition table (percent of {fmt(RS.get('retried', 0))} retried).</p>
{simple_table(['Pre-retry bucket', 'Post-retry bucket', 'Entries', '% of 17,246 retried'], retry_rows, widths=[28, 30, 14, 28])}
{simple_table(['Retry summary metric', 'Value'], [
    ('Retried entries', fmt(RS.get('retried', 0))),
    ('Moved to accepted', fmt(RS.get('moved_to_accepted', 0))),
    ('Moved to rejected (claimed not_found / weak / unclaimed control)', fmt(RS.get('moved_to_rejected', 0))),
    ('Stayed blocked_unverified', fmt(RS.get('stayed_blocked_unverified', 0))),
    ('Stayed error_unverified', fmt(RS.get('stayed_error_unverified', 0))),
], cls='study keep', widths=[72, 28])}
<p class="small">Retry was run before multi-username rescue; the {fmt(accepted_rescue)} rescue acceptances (Section 5.2) are separate from the retry delta. Combined final accepted = {fmt(accepted_primary)} primary/retry acceptances + {fmt(accepted_rescue)} rescue acceptances = {fmt(accepted_total)}.</p>
<p class="small"><b>Retry stage vs final taxonomy:</b> the retry figures above are before the audit/receipt reconciliation. The {fmt(RS.get('stayed_blocked_unverified', 0))} blocked_unverified + {fmt(RS.get('stayed_error_unverified', 0))} error_unverified = <b>{fmt(RS.get('stayed_blocked_unverified', 0) + RS.get('stayed_error_unverified', 0))}</b> stayed unverified at the retry stage; after the audit re-check the final unverified totals are <b>{fmt(len(blocked_rows))} blocked_unverified + {fmt(len(error_rows))} error_unverified = {fmt(len(blocked_rows) + len(error_rows))}</b> (Sections 3.1 and 7.3).</p>
""")

    A(f"""
<h2 id="s5">5. Control results and synthetic-handle sweeps</h2>
<h3>5.1 Unclaimed-control coverage (disclosure)</h3>
<p>Controls ran only where the claimed handle matched. In the primary pass, {fmt(CC.get('claimed_profile_match_total', 0))} of {fmt(TESTABLE)} testable entries ({pct(CC.get('claimed_profile_match_total', 0), TESTABLE)}) returned <code>profile_match</code> for the claimed handle; each of these received the unclaimed-handle control ({fmt(CC.get('unclaimed_control_ran', 0))} controls ran; {fmt(CC.get('unclaimed_control_not_run', 0))} entries, {pct(CC.get('unclaimed_control_not_run', 0), TESTABLE)}, did not run a control because the claimed check itself did not match or errored). Including rescue-winning handles, the final dataset has {fmt(claimed_pm_total)} rows with claimed <code>profile_match</code> and {fmt(control_ran_total)} with a control run ({pct(control_ran_total, TESTABLE)} of testable); {fmt(control_not_run)} testable rows ({pct(control_not_run, TESTABLE)}) have no control run and are not counted as accepted.</p>
{simple_table(['Control coverage metric', 'Entries', '% of 29,484 testable'], control_rows, widths=[58, 16, 26])}
{simple_table(['Unclaimed control outcome among rows whose claimed handle matched', 'Entries', '% of rows with claimed profile_match'], control_outcome_rows, widths=[58, 16, 26])}
<p class="small">Only <code>not_found</code> controls confirm the claim. <code>profile_match</code> on the control rejects the source (echo/soft-404 template pattern); <code>weak_mention</code> on the control leaves it unconfirmed/rejected; <code>blocked</code>/<code>error</code> on the control leaves the entry unverified (blocked_unverified / error_unverified), never rejected as evidence.</p>

<h3>5.2 Multi-username rescue results</h3>
<p>{fmt(MU.get('tested', 0))} of {fmt(MU.get('targets', 0))} targets tested; up to two alternates per target were planned (alternates attempted histogram below). A rescue acceptance requires one alternate returning <code>profile_match</code> plus two unclaimed controls (the source's supplied unclaimed handle and a second random non-existent handle) both returning <code>not_found</code>. {fmt((MU.get('controls_coverage') or {}).get('2', 0))} matched cases received both controls (2 controls each). Rescue acceptances: <b>{fmt(MU.get('accepted_total_after_rescue', 0))}</b> ({pct(MU.get('accepted_total_after_rescue', 0), MU.get('targets', 0))} of {fmt(MU.get('targets', 0))} rescue targets), of which {fmt(MU.get('accepted_new_merge_eligible', 0))} are new merge-eligible templates. Rescue blocked/errored outcomes ({fmt(MU_OUT.get('rescue_blocked_or_error', 0))}) are unverified, not rejected; a case where an alternate fired a control is rejected (<code>rejected_control_fired</code>).</p>
{simple_table(['Rescue outcome', 'Entries', '% of 14,217 rescue targets'], rescue_rows, widths=[58, 16, 26])}
{simple_table(['Alternate handles attempted per target', 'Targets'], rescue_alt_rows, widths=[72, 28])}
<p class="small">Rescue targets were the entries whose claimed handle returned not_found or weak_mention after primary+retry; entries accepted by rescue are reported as <code>accepted_after_multiuser_rescue</code>, and their original claimed evidence is preserved in <code>original_claimed_*</code> columns of the final CSV.</p>

<h3>5.3 Synthetic-handle sweeps (Maigret's own rules on impossible handles)</h3>
<p>Two guaranteed-nonexistent handles were swept across the {fmt(p1.get('total_rows', 0))} enabled testable entries (1,013 upstream-disabled testable entries excluded), each pass a single snapshot of the same day.</p>
{simple_table(['Sweep', 'Synthetic handle', 'Rows probed', 'Definitive answers (claimed + available)', 'False-positive claims', 'FP rate (% of definitive)'], syn_overview, widths=[12, 24, 14, 20, 16, 14])}
<p class="tblnote"><b>Reading the synthetic-handle tables:</b> <b>CLAIMED</b> = Maigret classified the impossible handle as existing (a false positive); <b>AVAILABLE</b> = correctly reported as not found; <b>UNKNOWN</b> = Maigret’s error detection hit a block/CAPTCHA/HTTP error; <b>TRANSPORT ERROR</b> = timeout/DNS/TLS/connection failure; <b>SKIPPED</b> = regexCheck rejected the synthetic handle. <b>Definitive</b> = CLAIMED + AVAILABLE (the answers that actually decided), so <b>FP rate</b> = CLAIMED ÷ definitive. <b>Check type</b> = evidence Maigret required (<code>message</code> = presence marker in the body, <code>response_url</code> = final URL/redirect, <code>status_code</code> = HTTP status only). <b>Engine / direct</b> = the Maigret engine used, or <code>direct</code> for a plain template check. <b>P1 / P2</b> = Pass 1 / Pass 2.</p>
<div class="callout warn"><b>Result.</b> Pass 1 marked <b>{syn1_txt}</b> as CLAIMED for an impossible handle; Pass 2 marked <b>{syn2_txt}</b>. Of {fmt(SYN_CP.get('definitive_both_passes', 0))} sites definitive in both passes, <b>{fmt(SYN_CP.get('claimed_both_passes', 0))}</b> claimed the impossible handle in both passes ({pct(SYN_CP.get('claimed_both_passes', 0), SYN_CP.get('definitive_both_passes', 0))} of definitive-in-both) — persistent false positives, not one-off glitches; {fmt(SYN_CP.get('claimed_either_pass', 0))} sites claimed it in at least one pass.</div>
<h4>Outcome distribution — Pass 1 ({esc(handles.get('pass1', ''))})</h4>
{simple_table(['Outcome', 'Sites', '% of 28,471 probed'], syn_outcome_tables['Pass 1'], cls='study keep', widths=[64, 17, 19])}
<h4>Outcome distribution — Pass 2 ({esc(handles.get('pass2', ''))})</h4>
{simple_table(['Outcome', 'Sites', '% of 28,471 probed'], syn_outcome_tables['Pass 2'], cls='study keep', widths=[64, 17, 19])}
<h4>False-positive rate by Maigret check type (both passes)</h4>
{simple_table(['Pass', 'Check type', 'Definitive', 'Claimed (FP)', 'Available', 'FP rate (% of definitive)', 'Unknown', 'Transport error', 'Skipped (regexCheck)'], syn_type_rows, widths=[7, 15, 11, 11, 11, 12, 9, 10, 14])}
<h4>Top engines on synthetic handles (Pass 1; top 14 by claimed, then total)</h4>
{simple_table(['Engine / direct', 'Total probed', 'Definitive', 'Claimed (FP)', 'FP rate'], syn_engine_rows, widths=[30, 18, 18, 17, 17])}
<div class="keepblock">
<h4>Examples of false-positive CLAIMED decisions on the synthetic handle (Pass 1)</h4>
<p class="tblnote">Each row is a site where Pass 1 marked the impossible handle as <b>CLAIMED</b>. <b>Probe template</b> is the URL pattern (<code>{{u}}</code> = handle placeholder); <b>HTTP</b> is the status observed; <b>Title</b> is the page title (truncated); <b>Matched presence marker</b> is the snippet from the page that satisfied the check (truncated; empty = none).</p>
{simple_table(['Site', 'Probe template', 'Engine', 'Check type', 'HTTP', 'Title (truncated)', 'Matched presence marker (truncated)'], syn_sample_rows, widths=[11, 21, 9, 10, 7, 19, 23])}
</div>
<div class="keepblock">
<h4>Cross-pass persistence</h4>
{simple_table(['Cross-pass metric', 'Value'], syn_persist_rows, cls='study keep', widths=[72, 28])}
</div>
<div class="keepblock">
<p class="tblnote"><b>Persistent false positives</b> — sites that marked the impossible handle as CLAIMED in <b>both</b> passes (examples shown, ordered by pass-1 claimed evidence; {fmt(SYN_CP.get('claimed_both_passes', 0))} in total). <b>HTTP P1/P2</b> = HTTP status in Pass 1 / Pass 2; <b>Title P1</b> and <b>Matched marker P1</b> are the page title and the presence-marker snippet that triggered the Pass 1 decision (truncated; empty = the response supplied none).</p>
{simple_table(['Site', 'Check type', 'Probe template', 'HTTP P1/P2', 'Title P1', 'Matched marker P1'], syn_persist_examples, widths=[13, 11, 28, 10, 17, 21])}
</div>
<p class="small"><b>Disclosure.</b> Exactly two synthetic passes were completed in this release window; the planned 3–5 passes over 24–48 hours were not performed. Denominators differ by row: 28,471 probed per pass; FP rate uses definitive answers only (claimed + available). Comparison with Maigret's own changelog note (0.6.7, 21 Nov 2026) that its share of sites reporting a nonexistent account for random usernames fell from about 0.6% to under 0.1% is not apples-to-apples: snapshot, handle construction, passing policy, error exceptions and denominators differ. Raw per-site telemetry for both passes is published in <code>data/synthetic-pass1.jsonl</code>, <code>data/synthetic-pass2.jsonl</code>, <code>data/synthetic-combined.csv</code> and <code>data/synthetic-summary.json</code>.</p>
""")

    A(f"""
<h2 id="s6">6. Hard-phase results (the 646 untestable entries)</h2>
<p>The primary protocol could not test {fmt(UNTESTABLE)} entries; they are never silently dropped or folded into accepted/rejected. The hard phase attempted <b>{fmt(len(hard_attempted))}</b> of them with explicit, documented fallbacks (Section 2.6); <b>{fmt(len(hard_not_attempted))}</b> could not be attempted ({', '.join(r.get('name', '') for r in hard_not_attempted)}: no test usernames supplied by Maigret). Hard-phase accepted = claimed handle <code>profile_match</code> + unclaimed control <code>not_found</code> under the fallback attempt; blocked/errored fallbacks remain unverified, never rejected.</p>
<p class="tblnote"><b>Untestable reason</b> = why the primary protocol could not run the entry (e.g. handle outside the allowed character set, unsupported identifier type, non-GET request method, missing <code>{{u}}</code> placeholder, regexCheck rejects the test handle, or no test usernames supplied by Maigret). <b>Attempted</b> = hard-phase fallback tried; outcomes: <b>Accepted</b> (claimed profile + clean control), <b>Rejected</b> (no profile evidence), <b>Blocked</b> / <b>Error</b> (unverified), <b>Not attempted</b> (no test handles supplied).</p>
{simple_table(['Untestable reason', 'Total', 'Attempted', 'Accepted', 'Rejected (no evidence)', 'Blocked (unverified)', 'Error (unverified)', 'Not attempted'], hard_reason_rows, widths=[26, 8, 10, 10, 13, 11, 10, 12])}
<div class="callout"><b>Hard-phase outcome:</b> {fmt(len(hard_attempted))} attempted of {fmt(UNTESTABLE)} untestable entries ({pct(len(hard_attempted), UNTESTABLE)}); {fmt(len(hard_accepted_rows))} accepted ({pct(len(hard_accepted_rows), len(hard_attempted))} of attempted), of which {fmt(len(hard_new_rows))} are new merge-eligible entries; {fmt(hard_outcomes.get('rejected', 0))} rejected for no profile evidence; {fmt(hard_outcomes.get('blocked_unverified', 0))} blocked_unverified; {fmt(hard_outcomes.get('error_unverified', 0))} error_unverified. These counts are separate from the testable taxonomy ({fmt(TESTABLE)} entries) and do not alter the {fmt(TOTAL)}-entry closure.</div>
<h4>Hard-phase accepted entries (new, merge-eligible)</h4>
<p class="tblnote">Sample of the {fmt(len(hard_new_rows))} entries accepted during the hard phase (fallback probes): the claimed handle matched a profile and the unclaimed control did not. <b>Winning claimed handle</b> = the real test username used; <b>Control handle</b> = the known-nonexistent username used for the unclaimed control.</p>
{simple_table(['Site', 'Probe template', 'Engine', 'Check type', 'Winning claimed handle', 'Control handle'], hard_accepted_examples, widths=[14, 26, 11, 10, 20, 19])}
<p class="small">Hard-phase attempt receipts and reasons are recorded per row in the final CSV (<code>hard_phase_*</code> columns) and shown in Appendix A. Fallback attempts are not Maigret's native request method for these entries, so their outcomes describe the fallback attempt only.</p>
""")

    A(f"""
<h2 id="s7">7. Sampling and reproducibility receipts</h2>
<h3>7.1 Receipt fields</h3>
<p>Every row that received a response carries: <code>fetched_at</code> (UTC ISO-8601), <code>content_sha256</code> (SHA-256 of the fetched response text), <code>final_url</code> (after redirects), <code>title</code>, <code>status</code> and a truncated <code>detail</code>. Unclaimed-control receipts use the same fields (<code>unclaimed_fetched_at</code>, <code>unclaimed_content_sha256</code>, <code>unclaimed_final_url</code>, ...). Hard-phase attempts have their own <code>hard_phase_claimed_*</code> / <code>hard_phase_unclaimed_*</code> receipt fields. Error-unverified rows that received no response have no content to hash (recorded as no-response errors, not missing receipts).</p>
<div class="keepblock">
<h3>7.2 Receipt coverage</h3>
{simple_table(['Receipt coverage', 'Entries', 'Denominator'], cls='study keep', widths=[55, 17, 28], data_rows=[
    ('Testable rows with claimed receipt (SHA-256 + fetched_at)', fmt(claimed_receipt_rows), f'{fmt(TESTABLE)} testable'),
    ('Testable error-unverified rows with no response (nothing to hash)', fmt(len(error_no_response)), f'{fmt(TESTABLE)} testable'),
    ('Accepted rows with both claimed and unclaimed receipts', fmt(accepted_both_receipt_rows), f'{fmt(accepted_total)} accepted'),
    ('Accepted rows missing any receipt', '0', f'{fmt(accepted_total)} accepted'),
    ('Hard-phase attempted rows with a claimed response and receipt', fmt(len(hard_attempted_with_response) - len(hard_missing_receipt)), f'{fmt(len(hard_attempted_with_response))} hard-phase attempted rows with a response'),
])}
</div>
<p class="small">Primary-only rows did not store receipts in the in-flight primary runner; the audit pass (Section 2.5) re-fetched those rows and supplies the recorded <code>claimed_*</code>/<code>unclaimed_*</code> receipts for every re-checked row. Rows whose latest (audit) observation is an error with no response have no content to hash and are counted as <code>error_unverified</code>, never as accepted. Every accepted row passes the receipt gate; the gate is asserted by the report generator before this PDF is built.</p>
<h3>7.3 Audit / receipt re-check: consistency, conflicts and reconciliation</h3>
<p>Audit targets: {fmt(AUD.get('targets', audit_tested))} testable rows lacking stored receipts; tested: {fmt(audit_tested)}. The re-check taxonomy matched the recorded taxonomy for <b>{fmt(audit_consistent)}</b> rows ({pct(audit_consistent, audit_tested)} of tested) and differed for <b>{fmt(audit_conflicts)}</b> ({pct(audit_conflicts, audit_tested)}). <b>Reconciliation policy: latest observation wins.</b> For these rows the receipted re-check result is the recorded final observation, and the pre-audit bucket and evidence are kept in <code>original_taxonomy_bucket</code> / <code>pre_audit_*</code> / <code>audit_*</code> columns; every difference is counted here and in <code>audit_reconciliation</code> in the final summary. In concrete terms: <b>{fmt(rec_lost)}</b> rows recorded as accepted before the re-check did not re-confirm on the later fetch ({lost_txt}) and are recorded under those outcomes (not accepted); <b>{fmt(rec_gained + rec_gained_rescue)}</b> rows not previously accepted were confirmed accepted on re-check ({gained_txt}); {fmt(rec_gained)} of those were added to primary accepted and {fmt(rec_gained_rescue)} were rescue-accepted rows whose original claimed handle also passed (kept in the rescue bucket). Net primary accepted: 7,541 pre-audit → <b>{fmt(accepted_primary)}</b> final ({rec_net:+d}); every final accepted row has claimed and unclaimed receipts.</p>
{simple_table(['Audit re-check reconciliation metric', 'Value'], recon_rows, widths=[72, 28])}
{simple_table(['Audit difference (pre-audit taxonomy → audit taxonomy)', 'Rows'], [(f'{a} → {b}', fmt(n)) for (a, b), n in audit_conflict_transitions.most_common(20)], widths=[76, 24]) if audit_conflict_transitions else '<p class="small">No audit differences.</p>'}
{simple_table(['Audit difference example', 'Pre-audit', 'Audit', 'Audit claimed signal/status', 'Audit detail'], [(x['name'], x['original'], x['audit'], f"{x['audit_signal']}/{x['audit_status']}", x['detail']) for x in audit_conflict_head], widths=[16, 16, 16, 18, 34]) if audit_conflict_head else ''}
<h3>7.4 Dataset package and reproduction</h3>
<ul>
<li><b>This report:</b> <code>docs/approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.md</code> and <code>MAIGRET-VALIDATION-STUDY.pdf</code> (main report + Appendix A full {fmt(TOTAL)}-row ledger).</li>
<li><b>Raw data (<code>docs/approach/audits/maigret-2026-12/data/</code>):</b> <code>validation-results-final.csv</code> ({fmt(TOTAL)} rows), <code>validation-summary-final.json</code>, <code>synthetic-pass1.jsonl</code>, <code>synthetic-pass2.jsonl</code>, <code>synthetic-combined.csv</code>, <code>synthetic-summary.json</code>, <code>multiuser-rescue-summary.json</code>, <code>audit-summary.json</code>, <code>hard-summary.json</code>, <code>merge-summary.json</code>, <code>dedup-stats.json</code>.</li>
<li><b>Separate negative dataset (<code>docs/approach/audits/maigret-2026-12/negative-dataset/</code>):</b> <code>maigret_negative.sqlite</code>, <code>NEGATIVE_DATASET.csv</code>, <code>NEGATIVE_DATASET.jsonl</code>, <code>negative_summary.json</code>, <code>README.md</code> — {fmt(NEG.get('negative_total', 0))} non-accepted sources classified into rejected, unclaimed-control, blocked/error unverified, weak/echo and untestable/hard-phase classes. Blocked/error rows are labelled unverified, not rejected; accepted sources are excluded.</li>
<li><b>Harness (<code>tools/maigret_study/</code>):</b> corpus resolution, primary pass, retry, multi-username rescue, audit receipts, hard phase, synthetic sweeps, finalisation, merge, negative-dataset build and report generation, with a README describing the reproduction order.</li>
<li><b>Integrity:</b> <code>docs/approach/audits/maigret-2026-12/SHA256SUMS.txt</code> lists SHA-256 checksums for the PDF, Markdown, README, data files, negative dataset and harness.</li>
</ul>
<h4>Sample receipts (full SHA-256 and UTC fetch timestamps)</h4>
{simple_table(['Evidence source', 'Site', 'Claimed handle', 'Claimed signal/status', 'Claimed content SHA-256', 'Claimed fetched_at (UTC)', 'Unclaimed content SHA-256', 'Unclaimed fetched_at (UTC)'], widths=[11, 10, 10, 10, 15, 15, 15, 14], data_rows=[
    (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in receipt_examples
])}
<h4>Re-running the study</h4>
<p class="small">The harness reproduces each stage in order: resolve the Maigret snapshot → primary pass → retry pass → multi-username rescue → audit/receipt pass → hard phase → synthetic passes → finalize → merge → negative dataset → report. Rate limits used: primary 80 workers / 7 s timeout; retry 72 / 12 s / 1 retry; rescue 80 / 8 s; audit 80 / 8 s / 1 retry; hard phase 24 / 15 s / 1 retry; synthetic 60 / 8 s. Requests are ordinary unauthenticated GETs from one vantage point; reruns on a different network or date are expected to differ at the margins and should be treated as a new snapshot.</p>
""")

    A(f"""
<h2 id="s8">8. Limitations</h2>
<ul>
<li><b>Point-in-time.</b> Every result describes the 25 December 2026 snapshot ({SNAPSHOT_COMMIT}) fetched on that day (UTC). Sites change markup, access controls and anti-bot behaviour; an acceptance is evidence for the observed response, not a warranty that a profile or template stays valid.</li>
<li><b>Single vantage point and no evasion.</b> All probes were direct, unauthenticated GETs from one network location with no proxy. Anti-bot, geo-blocking and rate limiting can produce blocked_unverified or error_unverified outcomes that another network would not see; these are reported separately and never counted as rejected.</li>
<li><b>Conservative validator → some false negatives.</b> Ominis's evidence rules require handle-bound rendered/structured evidence and reject metadata-only or incidental mentions; JavaScript-heavy profiles, login-gated pages and sites requiring headers/cookies not sent by a plain GET can fail even when a human sees a profile. The accepted count is therefore a lower bound on what is discoverable, while the rejected set is a specific claim about the observed response only.</li>
<li><b>Controls ran only where the claimed handle matched.</b> Unclaimed controls cover {fmt(control_ran_total)} of {fmt(TESTABLE)} testable rows ({pct(control_ran_total, TESTABLE)}); the remaining {fmt(control_not_run)} rows ({pct(control_not_run, TESTABLE)}) had no control because the claimed check itself failed or errored. Control results cannot speak for rows where no control ran.</li>
<li><b>Retry and audit re-check margins.</b> Retry was one additional pass; the audit/receipt re-check ({fmt(audit_tested)} rows) itself has a transient margin: {fmt(audit_conflicts)} differences ({pct(audit_conflicts, audit_tested)} of re-checked) were observed between the recorded and the re-checked outcome. Final outcomes for those rows follow the latest (audit) observation (Section 7.3): {fmt(rec_lost)} previously accepted rows did not re-confirm and are not counted as accepted, while {fmt(rec_gained)} were added to primary accepted. A later re-check could differ again; the pre-audit outcome remains in the CSV for independent re-analysis.</li>
<li><b>Rescue was bounded.</b> Up to two alternate real claimed handles were tried per rejected source ({fmt(MU.get('targets', 0))} targets); sources whose alternates were blocked/errored remain unverified ({fmt(MU_OUT.get('rescue_blocked_or_error', 0))}), and a source may still match a handle not in Maigret's known-existing pool. Rescue acceptances are reported separately and not folded into primary acceptance.</li>
<li><b>Hard-phase fallbacks.</b> The 645 hard-phase attempts used documented fallbacks (percent-encoding, identifier-type values, GET fallback, https prefix, regenerated control, path append) that are not Maigret's native request method for those entries; their outcomes describe the fallback attempt. Byond supplies no test usernames and could not be attempted.</li>
<li><b>Synthetic sweeps: two passes only.</b> Exactly two synthetic handles were swept in this release window ({fmt(p1.get('total_rows', 0))} enabled testable entries each). A 3–5 pass schedule over 24–48 hours was not performed; persistence is measured across the two passes only, and unknown/transport-error responses are excluded from the FP denominator and reported separately.</li>
<li><b>Template validation ≠ site quality.</b> Rejection means no handle-bound profile evidence was observed under this protocol on this date; it is not a claim that a site is malicious, dead, or that any project or maintainer acted in bad faith. Maigret's changelog shows active maintenance and false-positive fixes.</li>
<li><b>Merge is bounded by dedupe and upstream flags.</b> Only accepted, new, non-upstream-disabled entries were merged; accepted entries that overlap the base catalog or are upstream-disabled remain accepted-but-not-merged ({fmt(accepted_total - accepted_for_merge_total)} testable rows across primary and rescue; hard-phase accepted not new: {fmt(len(hard_accepted_rows) - len(acc_merge_hard))}) and are listed in Appendix A.</li>
</ul>

<h2 id="s9">9. SPR posture</h2>
<p>This study does not change the project's Software Passport Record (SPR) posture. SPR state remains <b>observed, not verified</b>; the next refresh remains <b>2027-01-23</b>; this report adds no new SPR verdict and does not convert any observed result into a verified/safe claim. The caveats in <code>docs/SOFTWARE_PASSPORT.md</code> continue to apply: evidence-first results are observations about fetched responses, not certifications of third-party sites, accounts or persons.</p>
""")

    A(f"""
<h2 id="s10">10. Case study: the database, its own metadata, and the falsification test</h2>
<h3>10.1 Timeline of the snapshot series</h3>
<p>The database grew rapidly in the weeks before this audit. The counts below are direct readings of Maigret's generated <code>sites.md</code> at the listed commits, plus the 0.6.7 changelog announcement; they are context only — the audit covers the 25 December 2026 snapshot exclusively.</p>
{simple_table(['Snapshot date (source: Maigret sites.md)', 'Total sites', 'Enabled sites', 'Weak-signal checks', 'Status-code-only checks', 'Source commit'], TIMELINE, widths=[24, 12, 12, 14, 16, 22])}
<p>Maigret's own changelog records that version 0.6.7 (21 November 2026) fixed "up to 318 forums and wikis" that briefly relied on the HTTP status alone and read as a found account, and December 2026 changes include "Fix nineteen checks that read every username as found" (#3814), "Fix three checks the bot reported as false positives" (#3845) and a removal citing no public profile signal (#3824). No Maigret issue or pull request mentioning Ominis was found while preparing this study; the measurements below are not an allegation about intent, counter-expansion or bad faith. They test the database as it exists at the snapshot commit.</p>

<h3>10.2 Maigret's own weak-signal metadata (25 December 2026 snapshot)</h3>
{simple_table(['sites.md statistic at the study snapshot', 'Value'], SITES_MD_FACTS, widths=[70, 30])}
<p>The most frequent profile URL patterns are generic forum and user-path templates — the pages most likely to return HTTP 200 for non-existent users, login/search shells or placeholder routes:</p>
{simple_table(['Profile URL pattern', 'Template', 'Sites'], [(n, t, fmt(c)) for n, t, c in TOP_PROFILES], widths=[28, 60, 12])}

<h3>10.3 Synthetic-handle protocol (summary)</h3>
<p>Two random, guaranteed-nonexistent handles — <code>{esc(handles.get('pass1', ''))}</code> and <code>{esc(handles.get('pass2', ''))}</code> — were swept across the {fmt(p1.get('total_rows', 0))} enabled testable entries using Maigret's own probe URL rule and decision logic (status_code = 2xx; message = presence marker without absence marker; response_url = 2xx + presence; Maigret's error-page detector for UNKNOWN). Each probe recorded status, final URL, body length, SHA-256, title/OG/canonical metadata, matched markers, handle-echo flags, error kind/detail, fetched_at and elapsed time. Definitive denominator = claimed + available; unknown, transport errors and regex-rejected handles were reported separately and excluded from the FP rate.</p>

<h3>10.4 Results and reading</h3>
<ul>
<li><b>Database scale vs validated evidence:</b> {fmt(TOTAL)} raw entries → {fmt(TESTABLE)} testable → <b>{fmt(accepted_total)}</b> accepted ({pct(accepted_total, TESTABLE)} of testable; {fmt(accepted_primary)} primary + {fmt(accepted_rescue)} rescue) → <b>{fmt(accepted_for_merge_total)}</b> new merge-eligible → <b>{fmt(merged_total)}</b> shipped catalog entries after merge.</li>
<li><b>Retry mattered:</b> of {fmt(RS.get('retried', 0))} transient outcomes, retry rescued {fmt(RS.get('moved_to_accepted', 0))} to accepted and {fmt(RS.get('moved_to_rejected', 0))} to rejected, while {fmt(RS.get('stayed_blocked_unverified', 0) + RS.get('stayed_error_unverified', 0))} stayed unverified at the retry stage ({fmt(RS.get('stayed_blocked_unverified', 0))} blocked_unverified + {fmt(RS.get('stayed_error_unverified', 0))} error_unverified = {fmt(RS.get('stayed_blocked_unverified', 0) + RS.get('stayed_error_unverified', 0))}; after audit reconciliation the final unverified totals are {fmt(len(blocked_rows))} blocked_unverified + {fmt(len(error_rows))} error_unverified = {fmt(len(blocked_rows) + len(error_rows))}). Reporting transient failures as rejected would have mislabelled them.</li>
<li><b>Controls confirm the echo pattern:</b> of {fmt(claimed_pm_total)} final rows whose claimed handle matched, {fmt(unclaimed_outcomes.get('profile_match', 0))} had an unclaimed control that ALSO matched, {fmt(unclaimed_outcomes.get('weak_mention', 0))} returned weak_mention on the control, and {fmt(unclaimed_outcomes.get('blocked', 0) + unclaimed_outcomes.get('error', 0))} controls were blocked or errored; {fmt(unclaimed_outcomes.get('not_found', 0))} controls returned not_found (accepted). (Pre-audit primary pass: {fmt(CC.get('claimed_profile_match_total', 0))} claimed matches, {fmt(CC.get('unclaimed_outcomes_among_claimed_profile_match', {}).get('profile_match', 0))} control matches, {fmt(CC.get('unclaimed_outcomes_among_claimed_profile_match', {}).get('weak_mention', 0))} control weak mentions, {fmt(CC.get('unclaimed_outcomes_among_claimed_profile_match', {}).get('blocked', 0) + CC.get('unclaimed_outcomes_among_claimed_profile_match', {}).get('error', 0))} blocked/errored controls.) The unclaimed control is what separates a real profile from a template that answers 200 for any handle.</li>
<li><b>Rescue limits false negatives from one bad example handle:</b> {fmt(MU.get('accepted_total_after_rescue', 0))} sources accepted through an alternate real handle plus two clean controls ({fmt(MU.get('accepted_new_merge_eligible', 0))} new merge-eligible templates).</li>
<li><b>Synthetic falsification:</b> under Maigret's own rules, impossible handles were CLAIMED on {syn1_txt} and {syn2_txt}; {fmt(SYN_CP.get('claimed_both_passes', 0))} of {fmt(SYN_CP.get('definitive_both_passes', 0))} definitive-in-both sites claimed the impossible handle in both passes. That is the direct evidence that HTTP 200/2xx is obsolete as proof of an account.</li>
<li><b>Refined thesis:</b> HTTP 200/2xx remains useful as a transport signal — it tells the client that a page was served — but it is obsolete as a verification or proof signal. Identity verification requires page-level evidence bound to the handle, an unclaimed-handle control and provenance (fetch time, content hash).</li>
</ul>

<h3>10.5 Deliverable package</h3>
{simple_table(['Path (under docs/approach/audits/maigret-2026-12/ unless noted)', 'Contents'], widths=[52, 48], data_rows=[
    ('README.md', 'Folder index, headline numbers and verification instructions'),
    ('MAIGRET-VALIDATION-STUDY.md', 'This report in Markdown'),
    ('MAIGRET-VALIDATION-STUDY.pdf', f'Official PDF: main report + Appendix A full {fmt(TOTAL)}-row ledger with receipts'),
    ('data/validation-results-final.csv', f'All {fmt(TOTAL)} rows: taxonomy, accepted split columns, signals, receipts, retry/rescue/audit/hard-phase fields'),
    ('data/validation-summary-final.json', 'Machine-readable final closure, taxonomy, acceptance split, merge breakdown'),
    ('data/synthetic-pass1.jsonl / synthetic-pass2.jsonl', f'Raw per-site synthetic-handle telemetry ({fmt(p1.get("total_rows", 0))} rows each)'),
    ('data/synthetic-combined.csv / synthetic-summary.json', 'Per-site combined synthetic outcomes; FP rates by pass, check type, engine; cross-pass persistence'),
    ('data/multiuser-rescue-summary.json / audit-summary.json / hard-summary.json / merge-summary.json / dedup-stats.json', 'Stage summaries'),
    ('negative-dataset/maigret_negative.sqlite / NEGATIVE_DATASET.csv / NEGATIVE_DATASET.jsonl / negative_summary.json / README.md', f'Separate community negative dataset: {fmt(NEG.get("negative_total", 0))} non-accepted sources in explicit classes'),
    ('SHA256SUMS.txt', 'SHA-256 checksums for the PDF, Markdown, data, negative dataset and harness'),
    ('tools/maigret_study/ (repo root)', 'Reproducible harness scripts and README'),
])}
""")

    A(f"""
<h2 id="s11">11. Conclusion and standard</h2>
<p>The evidence supports a simple standard: <b>a site count is a coverage metric, not a verification metric</b>. In a {fmt(TOTAL)}-entry database in which Maigret's own <code>sites.md</code> reports 43.77% weak-signal checks (12,741 of 29,108 enabled) and 31.77% status-code-only checks (9,247), impossible synthetic handles were still classified as CLAIMED on {syn1_txt} and {syn2_txt}, with {fmt(SYN_CP.get('claimed_both_passes', 0))} persistent false positives across both passes. Soft-404s, login walls, search pages, JavaScript app shells and bot-protection pages routinely answer HTTP 200; the status line alone cannot distinguish them from a profile.</p>
<p>The alternative applied here is the five-state, evidence-bound model with page-level checks, an unclaimed-handle control, multi-username rescue, retry of transient outcomes, an audit/receipt gate and an explicit negative dataset: claimed <code>profile_match</code> plus unclaimed <code>not_found</code>, with blocked/errored outcomes left unverified. Under this protocol the {fmt(TOTAL)}-entry snapshot yielded <b>{fmt(accepted_total)}</b> accepted entries of {fmt(TESTABLE)} testable ({fmt(accepted_primary)} primary + {fmt(accepted_rescue)} rescue); <b>{fmt(accepted_for_merge_total)}</b> new validated entries were merged (plus hard-phase additions where applicable) into an Ominis {VER} catalog of <b>{fmt(merged_total)}</b> entries. That is the honest number behind the claim: volume without page-evidence inspection creates noise, not verified coverage.</p>
<p>The critique is methodological, not personal. Maigret remains a useful template collection and its maintainers actively fix false positives (0.6.7, #3814, #3824, #3845); those fixes are visible in its changelog. This report reports point-in-time observations only and makes no allegation about intent. The synthetic handles, harness, per-source outcomes, receipts and negative dataset are published so the result can be challenged, reproduced or superseded.</p>
""")

    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Falsification Study: HTTP 200 vs. Identity Verification</title>'
            f'<style>{CSS}</style></head><body>{"".join(html_parts)}</body></html>')


# ===========================================================================
# Markdown companion
# ===========================================================================
def build_markdown():
    L = []
    A = L.append
    A('# Falsification Study: HTTP 200 vs. Identity Verification\n')
    A(f'**Official validation study — Ominis-OSINT {VER} · {REPORT_DATE} · report version {REPORT_VERSION}**\n')
    A(f'A complete audit of the 25 December 2026 Maigret username database (30,130 entries): two-handle evidence-first validation of every testable entry, retry delta, multi-username rescue, synthetic-handle falsification sweeps, hard-phase attempts, reproducibility receipts and the evidence-validated merge into Ominis-OSINT {VER}.\n')
    A(f'> **Scope note.** This study audits the **{SNAPSHOT_DATE}** Maigret snapshot (`soxoj/maigret` commit `{SNAPSHOT_COMMIT}`, `maigret/resources/data.json`): **30,130** entries / **29,108** enabled; **29,484** testable and **646** untestable. The 22 December 2026 snapshot (28,767 entries / 27,739 enabled / 41.52% weak-signal / 29.63% status-code-only) is retained in the timeline (Section 10.1). No allegation is made about intent; the measurements stand on their own.\n')
    A('**Official PDF:** [`MAIGRET-VALIDATION-STUDY.pdf`](MAIGRET-VALIDATION-STUDY.pdf) — includes Appendix A with all 30,130 per-source rows and receipts. Data: [`data/`](data/) · Negative dataset: [`negative-dataset/`](negative-dataset/) · Harness: `tools/maigret_study/`.\n')

    A('## 1. Scope and manifest\n')
    A(f'- **Snapshot:** `soxoj/maigret` commit `{SNAPSHOT_COMMIT}` ({SNAPSHOT_DATE}); `data.json` 30,130 site keys, 36 engines; `sites.md` 30,130 sites, 29,108 enabled (96.61%). SHA-256: `data.json` `a7045b14703f312ab35d1332ca74c4b16e852c5b87915eb650524a172921ceca`; `sites.md` `490905fc87e5840c715f90a3af6364218dc1b535c0256b2f373261f3dc98a217`.')
    A(f'- **Manifest:** {fmt(TESTABLE)} testable + {fmt(UNTESTABLE)} untestable = {fmt(TOTAL)}. Dedup latest-wins by site name: {fmt(S.get("dedup", {}).get("raw_lines", 0))} raw lines → {fmt(S.get("dedup", {}).get("unique_names", 0))} unique ({fmt(S.get("dedup", {}).get("duplicates_removed", 0))} duplicates removed, {pct(S.get("dedup", {}).get("duplicates_removed", 0), S.get("dedup", {}).get("raw_lines", 0))}); {fmt(S.get("dedup", {}).get("invalid_lines", 0))} invalid; {fmt(S.get("dedup", {}).get("missing_manifest_names", 0))} missing.')
    A(f'- **Upstream-disabled:** {fmt(S.get("upstream_disabled_testable", 0))} testable + {fmt(S.get("upstream_disabled_untestable", 0))} untestable; enabled testable scope {fmt(TESTABLE - S.get("upstream_disabled_testable", 0))} (synthetic sweeps).')
    A('- **Untestable reasons (646):**\n')
    A(md_table(['Untestable reason', 'Entries', '% of 646 untestable', '% of all 30,130'], untest_rows))
    A('\nEvery percentage below states its denominator: of testable = of 29,484; of all entries = of 30,130; synthetic definitive = claimed + available only; of retried = of 17,246; of rescue targets = of 14,217; of attempted = of 645.\n')

    A('\n## 2. Methodology\n')
    A('- **Two-handle evidence-first protocol.** Each testable entry is fetched with Ominis `check_one` (five states: `profile_match`, `weak_mention`, `not_found`, `blocked`, `error`; HTTP 200 is a claim to inspect, never a hit). Only when the claimed handle returns `profile_match` is the Maigret-supplied unclaimed control fetched. Accepted only when claimed = `profile_match` AND unclaimed = `not_found`, both run; the split is explicit in `claimed_profile_match`, `unclaimed_control_ran`, `unclaimed_not_found`, `accepted_both_checks`.')
    A('- **Blocked/errored = unverified, never rejected.** After retry they remain `blocked_unverified` / `error_unverified`.')
    A(f'- **Primary pass:** {fmt(TESTABLE)} entries, 80 workers, 7 s timeout, no retries, 1h11m. **Retry pass:** all four transient buckets (claimed/unclaimed error + blocked), {fmt(RS.get("retried", 0))} entries, 72 workers, 12 s timeout, 1 retry, 67.9 min. **Rescue:** {fmt(MU.get("targets", 0))} rejected claimed-not-found/weak targets, up to 2 alternate real claimed handles, 2 unclaimed controls on a match, 80 workers, 8 s timeout, 81.5 min. **Audit/receipt pass:** {fmt(audit_tested)} rows lacking receipts re-fetched, 80 workers, 8 s timeout, 1 retry; its outcome is the latest recorded observation for those rows (latest observation wins), pre-audit bucket/evidence preserved, {fmt(audit_conflicts)} differences disclosed in Section 7.3. **Hard phase:** 645 of 646 untestable entries attempted (Byond has no test usernames), 24 workers, 15 s timeout, 1 retry. **Synthetic sweeps:** two guaranteed-nonexistent handles across 28,471 enabled testable entries, 60 workers, 8 s timeout, Maigret\'s own decision logic and error-page detector; exactly 2 passes in this window (3–5 passes over 24–48 h not performed).')
    A('- **Operational limits:** direct unauthenticated normal GETs, one vantage point, no proxy, no evasion.')

    A('\n## 3. Final outcomes and accepted split\n')
    A(md_table(['Taxonomy bucket', 'Entries', '% of 29,484 testable', '% of all 30,130'], outcome_rows))
    A(f'\n**What "unverified" means — and what it does not.** `blocked_unverified` ({fmt(len(blocked_rows))} rows) and `error_unverified` ({fmt(len(error_rows))} rows) are checks that could not produce a page-evidence verdict, even after retry. For catalogue and coverage purposes these links are unusable: not accepted, not merged, no validated coverage; and they are never counted as rejected. But unverified is not one thing. Some sub-reasons are effectively dead or broken links: {fmt(n_tls)} TLS/SSL certificate failures and {fmt(n_dns)} DNS resolution failures. Others may be transient, throttled or protective, not dead: {fmt(n_timeout)} timeouts, {fmt(n_conn)} connection failures, {fmt(n_http503)} HTTP 503, {fmt(n_other_net)} other network/HTTP failures; the blocked bucket is mostly the site refusing automated checks while alive (CAPTCHA {fmt(n_captcha)}, bot-protection/JS challenge {fmt(n_bot)}, HTTP 403 {fmt(n_403)}, 401 {fmt(n_401)}, 429 {fmt(n_429)}, rate-limited {fmt(n_rate)}). "Unverified" does not mean "no account exists" or automatically "dead": the study could not confirm or refute profile evidence from this vantage point. Rejection is bounded too: `rejected_*` means the probe/control failed the evidence rule at the recorded fetch (including non-200 responses such as 404/410 and 500/502/520/521/530), not a claim that the site is dead or that no account exists under another handle.\n')
    A('\nUnverified sub-reasons (observed):\n')
    A(md_table(['Unverified bucket', 'Observed reason', 'Entries', '% of bucket'], unv_reason_rows))
    A('\n**Accepted split columns (rows):**\n')
    A(md_table(['Bucket', 'Entries', 'claimed_profile_match = Y', 'unclaimed_control_ran = Y', 'unclaimed_not_found = Y', 'accepted_both_checks = Y'], split_rows))
    A(f'\n**Merge (Ominis {VER}):**\n')
    A(md_table(['Merge metric', 'Value'], merge_rows))
    A('\n' + md_table(['Accepted group', 'Accepted', 'Merge-eligible', 'Not merged', 'Exclusive reason (upstream-disabled > overlap)'], not_merge_rows))
    A(f'\nPrimary accepted is shown **post-audit reconciliation ({fmt(len(acc_primary_rows))})**; the pre-audit primary count was {fmt(PRE_AUDIT_PRIMARY_ACCEPTED)} (+{fmt(len(acc_primary_rows) - PRE_AUDIT_PRIMARY_ACCEPTED)} net; Section 7.3).\n')
    A('\n**By Maigret check type:**\n')
    A(md_table(['Effective Maigret check type', 'Testable', '% of testable', 'Claimed profile_match', 'Accepted', 'Acceptance rate', 'Blocked (unverified)', 'Error (unverified)'], checktype_rows))
    A('\n**Reading the detail tables — the strongest findings:**\n')
    A(md_table(['Finding', 'Measured result'], detail_findings_rows))
    A('\n**Top reason buckets (non-accepted testable rows; % of 29,484 testable):**\n')
    A(md_table(['Reason bucket', 'Entries', '% of 29,484 testable'], reason_rows))

    A('\n## 4. Retry delta\n')
    A(md_table(['Pre-retry bucket', 'Post-retry bucket', 'Entries', '% of 17,246 retried'], retry_rows))
    A(f'\nRetry summary: retried {fmt(RS.get("retried", 0))}; moved to accepted {fmt(RS.get("moved_to_accepted", 0))}; moved to rejected {fmt(RS.get("moved_to_rejected", 0))}; stayed blocked_unverified {fmt(RS.get("stayed_blocked_unverified", 0))}; stayed error_unverified {fmt(RS.get("stayed_error_unverified", 0))}.\n')
    A(f'\n**Retry stage vs final taxonomy:** the retry figures above are before the audit/receipt reconciliation. The {fmt(RS.get("stayed_blocked_unverified", 0))} blocked_unverified + {fmt(RS.get("stayed_error_unverified", 0))} error_unverified = {fmt(RS.get("stayed_blocked_unverified", 0) + RS.get("stayed_error_unverified", 0))} stayed unverified at the retry stage; after the audit re-check the final unverified totals are **{fmt(len(blocked_rows))} blocked_unverified + {fmt(len(error_rows))} error_unverified = {fmt(len(blocked_rows) + len(error_rows))}** (Sections 3.1 and 7.3).\n')

    A('\n## 5. Controls and synthetic-handle sweeps\n')
    A('**Unclaimed-control coverage disclosure:**\n')
    A(md_table(['Control coverage metric', 'Entries', '% of 29,484 testable'], control_rows))
    A('\n' + md_table(['Unclaimed control outcome among rows whose claimed handle matched', 'Entries', '% of rows with claimed profile_match'], control_outcome_rows))
    A('\n**Multi-username rescue:**\n')
    A(md_table(['Rescue outcome', 'Entries', '% of 14,217 rescue targets'], rescue_rows))
    A('\n**Synthetic-handle sweeps (enabled testable entries, 28,471 per pass):**\n')
    A(md_table(['Sweep', 'Synthetic handle', 'Rows probed', 'Definitive answers (claimed + available)', 'False-positive claims', 'FP rate (% of definitive)'], syn_overview))
    A('\nPass 1 outcomes:\n')
    A(md_table(['Outcome', 'Sites', '% of 28,471 probed'], syn_outcome_tables['Pass 1']))
    A('\nPass 2 outcomes:\n')
    A(md_table(['Outcome', 'Sites', '% of 28,471 probed'], syn_outcome_tables['Pass 2']))
    A('\nBy check type:\n')
    A(md_table(['Pass', 'Check type', 'Definitive', 'Claimed (FP)', 'Available', 'FP rate (% of definitive)', 'Unknown', 'Transport error', 'Skipped (regexCheck)'], syn_type_rows))
    A('\nCross-pass persistence:\n')
    A(md_table(['Cross-pass metric', 'Value'], syn_persist_rows))
    A('\n*Disclosure:* exactly two synthetic passes were completed in this release window; 3–5 passes over 24–48 h were not performed. Raw telemetry: `data/synthetic-pass1.jsonl`, `data/synthetic-pass2.jsonl`, `data/synthetic-combined.csv`, `data/synthetic-summary.json`.\n')

    A('\n## 6. Hard-phase results\n')
    A(md_table(['Untestable reason', 'Total', 'Attempted', 'Accepted', 'Rejected (no evidence)', 'Blocked (unverified)', 'Error (unverified)', 'Not attempted'], hard_reason_rows))
    A(f'\nOf 646 untestable entries, {fmt(len(hard_attempted))} were attempted ({pct(len(hard_attempted), UNTESTABLE)}); {fmt(len(hard_accepted_rows))} accepted ({pct(len(hard_accepted_rows), len(hard_attempted))} of attempted), of which {fmt(len(hard_new_rows))} are new merge-eligible templates; {fmt(hard_outcomes.get("rejected", 0))} rejected; {fmt(hard_outcomes.get("blocked_unverified", 0))} blocked_unverified; {fmt(hard_outcomes.get("error_unverified", 0))} error_unverified; {fmt(len(hard_not_attempted))} not attempted (Byond: no test usernames).\n')

    A('\n## 7. Sampling and reproducibility receipts\n')
    A(f'- **Receipt coverage:** {fmt(claimed_receipt_rows)} testable rows with claimed receipt (SHA-256 + `fetched_at`); {fmt(len(error_no_response))} error-unverified rows with no response (nothing to hash); {fmt(accepted_both_receipt_rows)} accepted rows with both claimed and unclaimed receipts; 0 accepted rows missing a receipt. Receipt gate asserted before the PDF is built.')
    A(f'- **Audit / receipt re-check reconciliation (latest observation wins):** {fmt(audit_tested)} rows re-checked; {fmt(audit_consistent)} consistent ({pct(audit_consistent, audit_tested)} of tested); {fmt(audit_conflicts)} differences ({pct(audit_conflicts, audit_tested)}). {fmt(rec_lost)} rows recorded accepted before the re-check did not re-confirm ({lost_txt}) and are not accepted in the final taxonomy; {fmt(rec_gained + rec_gained_rescue)} rows previously not accepted were confirmed accepted on re-check ({gained_txt}; {rec_gained} added to primary accepted, {rec_gained_rescue} already rescue-accepted). Net primary accepted 7,541 → {fmt(accepted_primary)} ({rec_net:+d}). Pre-audit bucket/evidence preserved in `original_taxonomy_bucket` / `pre_audit_*` / `audit_*` columns; every difference is counted in `audit_reconciliation`.')
    if audit_conflict_transitions:
        A('\n' + md_table(['Audit difference (pre-audit → audit taxonomy)', 'Rows'], [(f'{a} → {b}', fmt(n)) for (a, b), n in audit_conflict_transitions.most_common(20)]))
    A(f'- **Dataset package:** `data/validation-results-final.csv` ({fmt(TOTAL)} rows), `data/validation-summary-final.json`, synthetic files/summaries, rescue/audit/hard/merge/dedup summaries; `negative-dataset/` (SQLite + CSV + JSONL + summary + README); `tools/maigret_study/` harness; `SHA256SUMS.txt`.')
    A('\nSample receipts (full SHA-256 and UTC fetch times):\n')
    if receipt_examples:
        A(md_table(['Evidence source', 'Site', 'Claimed handle', 'Claimed signal/status', 'Claimed content SHA-256', 'Claimed fetched_at (UTC)', 'Unclaimed content SHA-256', 'Unclaimed fetched_at (UTC)'],
                   [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in receipt_examples]))

    A('\n## 8. Limitations\n')
    A('- Point-in-time snapshot (25 Dec 2026, `bb649b9a`); sites change. Single network vantage point, direct unauthenticated GETs, no proxy or evasion; blocked/errored outcomes are unverified, never rejected.')
    A(f'- Conservative validator produces false negatives (JS-heavy profiles, login-gated pages). Controls only ran where the claimed handle matched ({claimed_pm_total:,} of {TESTABLE:,} testable rows; {control_not_run:,} not run).')
    A(f'- Retry was one extra pass; the audit re-check has a transient margin ({audit_conflicts:,} differences disclosed in Section 7.3; final outcomes follow the latest observation: {rec_lost:,} previously accepted rows did not re-confirm, {rec_gained:,} were added to primary accepted). Rescue tried at most two alternates from the known-existing pool; blocked/errored alternates are unverified. Hard-phase fallbacks are not Maigret\'s native request method. Synthetic sweeps: two passes only, not a 24–48 h schedule; unknown/transport errors excluded from the FP denominator and reported separately.')
    A('- Rejection is not a claim about site quality or intent. Maigret actively fixes false positives (0.6.7, #3814, #3824, #3845).')

    A('\n## 9. SPR posture\n')
    A('SPR state remains **observed, not verified**; next refresh **2027-01-23**; this report adds **no new SPR verdict**. See `docs/SOFTWARE_PASSPORT.md`.\n')

    A('\n## 10. Case study\n')
    A('### 10.1 Timeline (Maigret sites.md readings)\n')
    A(md_table(['Snapshot date', 'Total sites', 'Enabled sites', 'Weak-signal checks', 'Status-code-only checks', 'Source commit'], TIMELINE))
    A('\nMaigret changelog 0.6.7 (21 Nov 2026): up to 318 forums and wikis briefly relied on HTTP status alone and were repaired. December 2026 fixes: #3814 "Fix nineteen checks that read every username as found", #3845 "Fix three checks the bot reported as false positives", #3824 removal citing no public profile signal. No Maigret issue or PR mentioning Ominis was found; no intent claim is made.\n')
    A('\n### 10.2 Maigret\'s own weak-signal metadata at the snapshot\n')
    A(md_table(['sites.md statistic', 'Value'], SITES_MD_FACTS))
    A('\nTop profile URL patterns:\n')
    A(md_table(['Pattern', 'Template', 'Sites'], [(n, t, fmt(c)) for n, t, c in TOP_PROFILES]))
    A('\n### 10.3 Synthetic-handle protocol\n')
    A('Two random guaranteed-nonexistent handles (`void_9f8a7b6c5d4e2a1b`, `usr_x7k2m9q4z8v1`) swept 28,471 enabled testable entries each using Maigret\'s probe rule and decision logic; Maigret\'s error-page detector classified bot/CAPTCHA/login/HTTP errors as UNKNOWN. Definitive = claimed + available; skipped/regex, unknown and transport errors reported separately.\n')
    A('\n### 10.4 Results and reading\n')
    A(f'- **Scale vs evidence:** {fmt(TOTAL)} raw → {fmt(TESTABLE)} testable → **{fmt(accepted_total)}** accepted ({pct(accepted_total, TESTABLE)} of testable; {fmt(accepted_primary)} primary + {fmt(accepted_rescue)} rescue) → **{fmt(accepted_for_merge_total)}** new merge-eligible → **{fmt(merged_total)}** catalog entries after merge.')
    A(f'- **Retry:** {fmt(RS.get("retried", 0))} transient entries → {fmt(RS.get("moved_to_accepted", 0))} accepted, {fmt(RS.get("moved_to_rejected", 0))} rejected, {fmt(RS.get("stayed_blocked_unverified", 0) + RS.get("stayed_error_unverified", 0))} still unverified at the retry stage ({fmt(RS.get("stayed_blocked_unverified", 0))} blocked + {fmt(RS.get("stayed_error_unverified", 0))} error = {fmt(RS.get("stayed_blocked_unverified", 0) + RS.get("stayed_error_unverified", 0))}; after audit reconciliation the final unverified totals are {fmt(len(blocked_rows))} blocked_unverified + {fmt(len(error_rows))} error_unverified = {fmt(len(blocked_rows) + len(error_rows))}).')
    A(f'- **Controls:** among {fmt(claimed_pm_total)} final rows whose claimed handle matched, {fmt(unclaimed_outcomes.get("profile_match", 0))} unclaimed controls ALSO matched, {fmt(unclaimed_outcomes.get("weak_mention", 0))} returned weak_mention, {fmt(unclaimed_outcomes.get("blocked", 0) + unclaimed_outcomes.get("error", 0))} were blocked or errored, {fmt(unclaimed_outcomes.get("not_found", 0))} returned not_found (accepted). Pre-audit primary pass: {fmt(CC.get("claimed_profile_match_total", 0))} claimed matches, {fmt(CC.get("unclaimed_outcomes_among_claimed_profile_match", {}).get("profile_match", 0))} control matches, {fmt(CC.get("unclaimed_outcomes_among_claimed_profile_match", {}).get("weak_mention", 0))} control weak mentions.')
    A(f'- **Rescue:** {fmt(MU.get("accepted_total_after_rescue", 0))} accepted via alternate claimed handle + two clean controls ({fmt(MU.get("accepted_new_merge_eligible", 0))} new merge-eligible).')
    A(f'- **Synthetic falsification:** Pass 1 CLAIMED {syn1_txt}; Pass 2 CLAIMED {syn2_txt}; persistent both-pass FPs {fmt(SYN_CP.get("claimed_both_passes", 0))} of {fmt(SYN_CP.get("definitive_both_passes", 0))} definitive-in-both ({pct(SYN_CP.get("claimed_both_passes", 0), SYN_CP.get("definitive_both_passes", 0))}).')
    A('- **Refined thesis:** HTTP 200/2xx is obsolete as proof/verification of an account, but remains useful as a transport signal. Verification needs handle-bound page evidence, an unclaimed control and provenance.\n')
    A('\n### 10.5 Deliverable package\n')
    A(md_table(['Path (under docs/approach/audits/maigret-2026-12/ unless noted)', 'Contents'], [
        ('README.md', 'Folder index, headline numbers and verification instructions'),
        ('MAIGRET-VALIDATION-STUDY.md / .pdf', f'This report; official PDF with Appendix A ({fmt(TOTAL)} rows + receipts)'),
        ('data/validation-results-final.csv', f'All {fmt(TOTAL)} rows with taxonomy, split columns, signals, receipts and stage fields'),
        ('data/validation-summary-final.json', 'Final closure/taxonomy/acceptance split/merge breakdown'),
        ('data/synthetic-pass1.jsonl, synthetic-pass2.jsonl, synthetic-combined.csv, synthetic-summary.json', 'Raw and summarised synthetic-handle telemetry'),
        ('data/multiuser-rescue-summary.json, audit-summary.json, hard-summary.json, merge-summary.json, dedup-stats.json', 'Stage summaries'),
        ('negative-dataset/maigret_negative.sqlite, NEGATIVE_DATASET.csv, NEGATIVE_DATASET.jsonl, negative_summary.json, README.md', f'Separate community negative dataset: {fmt(NEG.get("negative_total", 0))} non-accepted sources'),
        ('SHA256SUMS.txt', 'Checksums for PDF, Markdown, data, negative dataset and harness'),
        ('tools/maigret_study/ (repo root)', 'Reproducible harness and README'),
    ]))

    A('\n## 11. Conclusion and standard\n')
    A(f'A site count is a coverage metric, not a verification metric. Maigret\'s own `sites.md` reports 43.77% weak-signal checks (12,741 of 29,108 enabled) and 31.77% status-code-only checks (9,247); impossible synthetic handles were CLAIMED on {syn1_txt} and {syn2_txt}, with {fmt(SYN_CP.get("claimed_both_passes", 0))} persistent across both passes. Under the evidence-first two-handle protocol, the {fmt(TOTAL)}-entry snapshot yielded **{fmt(accepted_total)}** accepted entries of {fmt(TESTABLE)} testable ({fmt(accepted_primary)} primary + {fmt(accepted_rescue)} rescue), and **{fmt(merged_total)}** shipped catalog entries after merging {fmt(accepted_for_merge_total)} new validated entries into the {fmt(base_catalog)}-entry base. The critique is methodological, not personal: Maigret remains a useful template collection whose maintainers actively fix false positives, and this report reports point-in-time observations only, with no allegation about intent.\n')
    return '\n'.join(L) + '\n'


# ===========================================================================
# PDF build
# ===========================================================================
def chrome_pdf(html_path, pdf_path, budget=30000):
    if pdf_path.exists():
        pdf_path.unlink()
    args = [str(CHROME), '--headless=new', '--disable-gpu', '--no-sandbox',
            '--no-pdf-header-footer', '--run-all-compositor-stages-before-draw',
            f'--virtual-time-budget={budget}', f'--print-to-pdf={pdf_path}', html_path.as_uri()]
    proc = subprocess.run(args, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    if not pdf_path.exists():
        print('chrome rc', proc.returncode, 'stderr:', (proc.stderr or b'')[-400:])
    return pdf_path.exists()


def stamp_footer(pdf_in, pdf_out, label, landscape=False):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4, landscape as L
    from pypdf import PdfReader, PdfWriter
    size = L(A4) if landscape else A4
    reader = PdfReader(str(pdf_in))
    n = len(reader.pages)
    overlay_path = pdf_in.with_suffix('.overlay.pdf')
    bg = (0.031, 0.027, 0.059) if landscape else (0.043, 0.035, 0.082)  # #08070f appendix / #0b0915 main
    c = canvas.Canvas(str(overlay_path), pagesize=size)
    for i in range(1, n + 1):
        c.setFillColorRGB(*bg)
        c.rect(0, 0, size[0], size[1], fill=1, stroke=0)
        c.setFont('Helvetica', 6.8)
        c.setFillColorRGB(0.78, 0.74, 0.92)
        c.drawString(28, 16, f'Ominis-OSINT {VER} · AnonCatalyst / WIC · Falsification Study: HTTP 200 vs. Identity Verification · {REPORT_DATE}')
        c.drawRightString(size[0] - 28, 16, f'{label} · Page {i} of {n}')
        c.showPage()
    c.save()
    writer = PdfWriter(clone_from=str(pdf_in))
    ovw = PdfWriter(clone_from=str(overlay_path))
    for i in range(n):
        pg = writer.pages[i]
        pg.merge_page(ovw.pages[i], over=False)
        pg.compress_content_streams()
    with open(pdf_out, 'wb') as fh:
        writer.write(fh)
    overlay_path.unlink(missing_ok=True)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    md = build_markdown()
    (OUTDIR / 'MAIGRET-VALIDATION-STUDY.md').write_text(md, encoding='utf-8')
    print('wrote markdown', len(md))
    main_html = build_main_html()
    main_html_path = BUILD / 'main.html'
    main_html_path.write_text(main_html, encoding='utf-8')
    main_raw = BUILD / 'main_raw.pdf'
    ok = chrome_pdf(main_html_path, main_raw, 30000)
    print('main pdf:', ok, main_raw.stat().st_size if ok else 0)
    if not ok:
        raise SystemExit('main Chrome PDF failed')
    # Appendix A is rendered in chunks and merged (single giant table overflows Chrome's pagination).
    app_rows = appendix_sorted_rows()
    CHUNK = 4000
    chunks = [app_rows[i:i + CHUNK] for i in range(0, len(app_rows), CHUNK)]
    from pypdf import PdfReader, PdfWriter
    app_writer = PdfWriter()
    chunk_ranges = []
    pages_so_far = 0
    for idx, ch in enumerate(chunks, 1):
        part_html = build_appendix_html(ch, start_index=(idx - 1) * CHUNK, part=idx, parts=len(chunks))
        p_html = BUILD / f'appendix_part{idx}.html'
        p_html.write_text(part_html, encoding='utf-8')
        p_raw = BUILD / f'appendix_part{idx}_raw.pdf'
        okp = chrome_pdf(p_html, p_raw, 15000)
        print(f'appendix part {idx}/{len(chunks)} rows={len(ch)} ok={okp} size={p_raw.stat().st_size if okp else 0}')
        if not okp:
            raise SystemExit(f'appendix Chrome PDF failed on part {idx}')
        part_pages = PdfReader(str(p_raw)).pages
        chunk_ranges.append((idx, pages_so_far, len(ch)))
        for page in part_pages:
            app_writer.add_page(page)
        pages_so_far += len(part_pages)
    app_raw = BUILD / 'appendix_raw.pdf'
    with open(app_raw, 'wb') as fh:
        app_writer.write(fh)
    print('appendix pdf merged:', app_raw.stat().st_size, 'pages:', len(PdfReader(str(app_raw)).pages))
    main_stamped = BUILD / 'main_stamped.pdf'
    app_stamped = BUILD / 'appendix_stamped.pdf'
    stamp_footer(main_raw, main_stamped, 'Main report', landscape=False)
    stamp_footer(app_raw, app_stamped, 'Appendix A · Full per-source ledger + receipts', landscape=True)
    from pypdf import PdfWriter, PdfReader
    w = PdfWriter()
    for p in PdfReader(str(main_stamped)).pages:
        w.add_page(p)
    n_main = len(w.pages)
    for p in PdfReader(str(app_stamped)).pages:
        w.add_page(p)
    # PDF bookmarks / outline for navigation (sections + Appendix A parts)
    try:
        main_reader = PdfReader(str(main_stamped))
        texts = [(main_reader.pages[i].extract_text() or '') for i in range(len(main_reader.pages))]
        w.add_outline_item(title='Cover', page_number=0)
        sec_titles = [('Document map — how to read and explore this report', 'Document map'),
                      ('1. Scope and manifest', '1. Scope and manifest'),
                      ('2. Methodology', '2. Methodology'),
                      ('3. Final outcome table and accepted split', '3. Final outcome table'),
                      ('4. Retry delta', '4. Retry delta'),
                      ('5. Control results and synthetic-handle sweeps', '5. Control results'),
                      ('6. Hard-phase results', '6. Hard-phase results'),
                      ('7. Sampling and reproducibility receipts', '7. Sampling and reproducibility receipts'),
                      ('8. Limitations', '8. Limitations'),
                      ('9. SPR posture', '9. SPR posture'),
                      ('10. Case study', '10. Case study'),
                      ('11. Conclusion and standard', '11. Conclusion and standard')]
        for title, needle in sec_titles:
            for i in range(0 if needle == 'Document map' else 2, len(texts)):
                if needle in texts[i]:
                    w.add_outline_item(title=title, page_number=i)
                    break
        app_parent = w.add_outline_item(title='Appendix A — Full per-source ledger (30,130 entries)', page_number=n_main)
        for idx, start_pg, cnt in chunk_ranges:
            w.add_outline_item(title=f'Appendix A · part {idx} of {len(chunks)} (rows {(idx - 1) * CHUNK + 1:,}–{(idx - 1) * CHUNK + cnt:,})', page_number=n_main + start_pg, parent=app_parent)
    except Exception as _oe:
        print('outline warning:', _oe)
    w.add_metadata({'/Title': 'Falsification Study: HTTP 200 vs. Identity Verification',
                    '/Author': 'AnonCatalyst / WinterGate Intelligence Collective (WIC) / Ominis-OSINT',
                    '/Subject': 'Audit of the 30,130-entry Maigret 2026-12-25 snapshot: evidence-first two-handle validation, retry delta, rescue, synthetic sweeps, hard phase, receipts and merge',
                    '/Keywords': 'OSINT, HTTP 200, false positives, profile verification, Maigret, Ominis-OSINT'})
    final_pdf = OUTDIR / 'MAIGRET-VALIDATION-STUDY.pdf'
    with open(final_pdf, 'wb') as fh:
        w.write(fh)
    total_pages = len(PdfReader(str(final_pdf)).pages)
    print('final pdf:', final_pdf, final_pdf.stat().st_size, 'pages:', total_pages, 'main pages:', n_main, 'appendix pages:', total_pages - n_main)
    print('summary:', {'total': TOTAL, 'testable': TESTABLE, 'untestable': UNTESTABLE, 'accepted': accepted_total, 'accepted_primary': accepted_primary,
                       'accepted_rescue': accepted_rescue, 'accepted_for_merge': accepted_for_merge_total, 'merged_total': merged_total,
                       'audit_conflicts': audit_conflicts, 'stability_conflicts': stability_conflicts})


if __name__ == '__main__':
    main()
