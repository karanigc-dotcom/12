"""Iter58 — Integration tests for new IncentiveRule fields exposed in this session.

Validates:
  * POST  /api/admin/incentive-rules     accepts additive / eolFlagsIn /
    charDescs / billingExecutiveRate / districtManagerRate /
    mobileDistrictManagerRate and persists them.
  * PATCH /api/admin/incentive-rules/{id}/fix accepts the same + slabs +
    incentiveType=percent_taxable / slab_sales_value.
  * After build_excel_matching_rules.py runs, the 17 baseline rules are
    seeded + active for March 2026 with source='valueplus-mar2026-baseline'.
  * POST  /api/admin/recalculate-incentives?month=2026-03 runs cleanly and
    produces non-zero promoter_monthly_incentives rows whose
    categoryBreakdown references the seeded rules.
  * The 3 new preliminary buckets (Aisen Panel, Mobile & IT, SHA
    Bajaj+Havells) actually fire in the recalc on at least one promoter
    each.
  * POST /api/admin/incentive-rules/preview-earnings works with a rule
    snapshot that uses incentiveType=percent_taxable.
"""
import os
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
API = f'{BASE_URL}/api'
MONTH = '2026-03'
SOURCE_TAG = 'valueplus-mar2026-baseline'


# ────────────────────── shared helpers / fixtures ────────────────────────

def _admin_token():
    r = requests.post(f'{API}/auth/login',
                      json={'email': 'admin@retailflow.com', 'password': 'admin123'},
                      timeout=15)
    assert r.status_code == 200, r.text
    return r.json()['token']


TOKEN = _admin_token()
H = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'}


# ────────────────────── POST IncentiveRule with new fields ───────────────

def test_post_incentive_rule_accepts_new_fields_and_persists():
    payload = {
        'name': 'TEST_NEW_FIELDS_RULE',
        'incentiveType': 'per_unit',
        'rateType': 'flat',
        'applicableTo': 'promoter',
        'rate': 100,
        'additive': True,
        'eolFlagsIn': ['E', 'P'],
        'charDescs': ['INVERTER SPLIT AC'],
        'brands': ['LG'],
        'categories': ['COOLING PRODUCTS'],
        'billingExecutiveRate': 25,
        'districtManagerRate': 30,
        'mobileDistrictManagerRate': 35,
        'validFrom': '2026-03-01',
        'validTo': '2026-04-30',
        'active': True,
    }
    r = requests.post(f'{API}/admin/incentive-rules', json=payload, headers=H, timeout=20)
    assert r.status_code == 200, r.text
    doc = r.json()
    rule_id = doc['id']
    try:
        # GET to verify persistence (use diagnostics or list endpoint)
        lst = requests.get(f'{API}/admin/incentive-rules', headers=H, timeout=20).json()
        persisted = next((x for x in lst if x['id'] == rule_id), None)
        assert persisted is not None, 'Rule did not persist'
        # additive / eolFlagsIn / charDescs / new role rates should round-trip
        assert persisted.get('additive') is True, f"additive missing: {persisted}"
        assert persisted.get('eolFlagsIn') == ['E', 'P'], persisted.get('eolFlagsIn')
        assert persisted.get('charDescs') == ['INVERTER SPLIT AC'], persisted.get('charDescs')
        assert persisted.get('billingExecutiveRate') == 25
        assert persisted.get('districtManagerRate') == 30
        assert persisted.get('mobileDistrictManagerRate') == 35
    finally:
        requests.delete(f'{API}/admin/incentive-rules/{rule_id}', headers=H, timeout=15)


# ────────────────────── PATCH /fix accepts new fields ────────────────────

def test_patch_fix_accepts_all_new_fields():
    # First create a minimal rule
    base = {
        'name': 'TEST_PATCH_TARGET',
        'incentiveType': 'per_unit',
        'rateType': 'flat',
        'applicableTo': 'promoter',
        'rate': 100,
        'validFrom': '2026-03-01',
        'validTo': '2026-04-30',
        'active': True,
    }
    r = requests.post(f'{API}/admin/incentive-rules', json=base, headers=H, timeout=20)
    assert r.status_code == 200, r.text
    rid = r.json()['id']
    try:
        patch_body = {
            'additive': True,
            'eolFlagsIn': ['e', 'p'],            # lower-case → server should upper
            'charDescs': ['inverter split ac'],  # lower-case → upper
            'incentiveType': 'percent_taxable',
            'slabs': [
                {'minValue': 0, 'payoutFlat': 0},
                {'minValue': 100000, 'payoutFlat': 500},
            ],
            'billingExecutiveRate': 10,
            'districtManagerRate': 15,
            'mobileDistrictManagerRate': 20,
        }
        pr = requests.patch(f'{API}/admin/incentive-rules/{rid}/fix',
                            json=patch_body, headers=H, timeout=20)
        assert pr.status_code == 200, pr.text
        body = pr.json()
        assert body['success'] is True
        rule = body['rule']
        assert rule.get('additive') is True
        assert rule.get('eolFlagsIn') == ['E', 'P']         # uppercased by route
        assert rule.get('charDescs') == ['INVERTER SPLIT AC']
        assert rule.get('incentiveType') == 'percent_taxable'
        assert len(rule.get('slabs') or []) == 2
        assert rule['slabs'][0].get('minValue') == 0
        assert rule['slabs'][1].get('payoutFlat') == 500
        assert rule.get('billingExecutiveRate') == 10
        assert rule.get('districtManagerRate') == 15
        assert rule.get('mobileDistrictManagerRate') == 20

        # Verify slab_sales_value incentiveType also accepted
        pr2 = requests.patch(f'{API}/admin/incentive-rules/{rid}/fix',
                             json={'incentiveType': 'slab_sales_value'},
                             headers=H, timeout=20)
        assert pr2.status_code == 200, pr2.text
        assert pr2.json()['rule']['incentiveType'] == 'slab_sales_value'
    finally:
        requests.delete(f'{API}/admin/incentive-rules/{rid}', headers=H, timeout=15)


# ────────────────────── 17 baseline rules seeded for 2026-03 ─────────────

def test_baseline_rules_seeded_for_march_2026():
    """build_excel_matching_rules.py was run by the testing harness.
    Verify 17 rules with source=SOURCE_TAG exist + active + cover March."""
    rules = requests.get(f'{API}/admin/incentive-rules', headers=H, timeout=20).json()
    baseline = [r for r in rules if r.get('source') == SOURCE_TAG]
    assert len(baseline) == 17, f'expected 17 baseline rules, got {len(baseline)}: ' + \
        ', '.join(r['name'] for r in baseline)
    for r in baseline:
        assert r.get('active') is True, f"{r['name']} not active"
        vf = r.get('validFrom') or '0000-00-00'
        vt = r.get('validTo') or '9999-99-99'
        assert vf <= f'{MONTH}-31' and vt >= f'{MONTH}-01', \
            f"{r['name']} not valid in {MONTH}: {vf}..{vt}"

    # The 3 new preliminary buckets must be present by name
    names = {r['name'] for r in baseline}
    assert 'Aisen LED Panel — ₹150/unit (preliminary)' in names
    assert 'Mobile & IT — ₹100/unit (preliminary)' in names
    assert 'SHA Bajaj+Havells — ₹150/unit (preliminary)' in names


# ────────────────────── recalculate-incentives produces rows ─────────────

def test_recalculate_incentives_for_march_runs_and_produces_rows():
    r = requests.post(f'{API}/admin/recalculate-incentives?month={MONTH}',
                      headers=H, timeout=180)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get('success') is True

    # Overview should now have rows + non-zero payout
    ov = requests.get(f'{API}/admin/incentive-overview?month={MONTH}',
                      headers=H, timeout=30).json()
    assert ov.get('totalPromoters', 0) > 0, ov
    assert ov.get('totalPayout', 0) > 0, ov

    # Take a sample row and verify categoryBreakdown.ruleName matches one
    # of our seeded baseline rule names.
    sample = next((i for i in ov.get('incentives', [])
                   if i.get('categoryBreakdown')), None)
    assert sample is not None, 'no incentive row has categoryBreakdown'
    rules = requests.get(f'{API}/admin/incentive-rules', headers=H, timeout=15).json()
    baseline_names = {r['name'] for r in rules if r.get('source') == SOURCE_TAG}
    seen_names = {b.get('ruleName') for b in sample['categoryBreakdown']}
    overlap = seen_names & baseline_names
    assert overlap, f'no baseline rule fired on sample row, names={seen_names}'


# ────────────────────── 3 new buckets actually fire ──────────────────────

def test_three_new_buckets_fire_on_at_least_one_promoter_each():
    ov = requests.get(f'{API}/admin/incentive-overview?month={MONTH}',
                      headers=H, timeout=30).json()
    rows = ov.get('incentives') or []
    target_names = {
        'Aisen LED Panel — ₹150/unit (preliminary)':       False,
        'Mobile & IT — ₹100/unit (preliminary)':           False,
        'SHA Bajaj+Havells — ₹150/unit (preliminary)':     False,
    }
    for row in rows:
        for b in (row.get('categoryBreakdown') or []):
            name = b.get('ruleName')
            if name in target_names and (b.get('incentive') or 0) > 0:
                target_names[name] = True
    missing = [n for n, hit in target_names.items() if not hit]
    assert not missing, f'preliminary buckets did not fire on any promoter: {missing}'


# ────────────────────── preview-earnings with percent_taxable ────────────

def test_preview_earnings_works_with_percent_taxable_rule():
    rule_snapshot = {
        'name': 'TEST_PREVIEW_PCT_TAXABLE',
        'incentiveType': 'percent_taxable',
        'rateType': 'percent',
        'applicableTo': 'promoter',
        'promoterRate': 1.0,         # 1% of taxable
        'categories': ['MOBILE & IT PRODUCTS'],
        'productDescs': ['MOBILE HANDSET'],
        'eolFlagsIn': ['N', 'E', 'P'],
        'charDescs': [],
        'additive': False,
        'validFrom': '2026-03-01',
        'validTo': '2026-04-30',
        'active': True,
    }
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings',
                      json={'rule': rule_snapshot, 'month': MONTH, 'roleType': 'promoter'},
                      headers=H, timeout=45)
    assert r.status_code == 200, r.text
    data = r.json()
    # Schema check — totalAmount + affectedCount must exist; no crash on new fields
    assert 'totalAmount' in data, data
    assert 'affectedCount' in data, data
    assert isinstance(data['totalAmount'], (int, float))
    assert isinstance(data['affectedCount'], int)



# ───────────────── PUT /incentive-rules/{id} accepts new fields ──────────

def test_put_incentive_rule_accepts_new_fields_and_persists():
    """PUT route was symmetric-broken with POST — same hand-rolled dict.
    After the model_dump() refactor it must also round-trip the 6 new fields."""
    # 1) Create minimal rule
    base = {
        'name': 'TEST_PUT_NEW_FIELDS',
        'incentiveType': 'per_unit',
        'rateType': 'flat',
        'applicableTo': 'promoter',
        'rate': 50,
        'validFrom': '2026-03-01',
        'validTo': '2026-04-30',
        'active': True,
    }
    r = requests.post(f'{API}/admin/incentive-rules', json=base, headers=H, timeout=20)
    assert r.status_code == 200, r.text
    rid = r.json()['id']
    try:
        # 2) PUT a full update including the 6 previously-dropped fields
        updated = dict(base)
        updated.update({
            'name': 'TEST_PUT_NEW_FIELDS (renamed)',
            'additive': True,
            'eolFlagsIn': ['E'],
            'charDescs': ['WINDOW AC'],
            'billingExecutiveRate': 5,
            'districtManagerRate': 7,
            'mobileDistrictManagerRate': 9,
            'storeManagerMobileRate': 11,
            'clusterManagerRate': 13,
            'headRate': 15,
            'promoterInchargeRate': 17,
        })
        pr = requests.put(f'{API}/admin/incentive-rules/{rid}', json=updated, headers=H, timeout=20)
        assert pr.status_code == 200, pr.text
        # 3) Read back via GET list
        lst = requests.get(f'{API}/admin/incentive-rules', headers=H, timeout=20).json()
        persisted = next((x for x in lst if x['id'] == rid), None)
        assert persisted is not None
        assert persisted.get('name') == 'TEST_PUT_NEW_FIELDS (renamed)'
        assert persisted.get('additive') is True
        assert persisted.get('eolFlagsIn') == ['E']
        assert persisted.get('charDescs') == ['WINDOW AC']
        assert persisted.get('billingExecutiveRate') == 5
        assert persisted.get('districtManagerRate') == 7
        assert persisted.get('mobileDistrictManagerRate') == 9
        assert persisted.get('storeManagerMobileRate') == 11
        assert persisted.get('clusterManagerRate') == 13
        assert persisted.get('headRate') == 15
        assert persisted.get('promoterInchargeRate') == 17
    finally:
        requests.delete(f'{API}/admin/incentive-rules/{rid}', headers=H, timeout=15)
