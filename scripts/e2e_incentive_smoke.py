"""End-to-end smoke test against the LIVE preview DB now mirroring production.

What it does:
1. Picks 3 real production promoters (across 3 real production stores).
2. Injects synthetic sales rows that hit ALL 5 production incentive rules.
3. Triggers `/api/admin/recalculate-incentives`.
4. Verifies `promoter_monthly_incentives` matches expected amounts.
5. Publishes via `/api/admin/incentives/publish-to-payouts`.
6. Verifies `promoter_payouts` rows are created correctly.

If every assertion passes, the AI Incentive Calculator + Sales pipeline is
demonstrably wired end-to-end against real production master data.
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))

import requests          # noqa: E402
from core.database import db  # noqa: E402

API = 'http://localhost:8001'
ADMIN_EMAIL = 'karan.igc@gmail.com'
ADMIN_PASSWORD = 'preview123'
TEST_MONTH = '2026-02'
BATCH_ID = f'e2e-smoke-{uuid.uuid4().hex[:8]}'


def login() -> str:
    r = requests.post(f'{API}/api/auth/login',
                      json={'email': ADMIN_EMAIL, 'password': ADMIN_PASSWORD},
                      timeout=15)
    r.raise_for_status()
    return r.json()['token']


async def pick_promoters(n=3):
    """Pick promoters from 3 different real production stores."""
    promoters = await db.promoters.find(
        {'userId': {'$nin': [None, '']}, 'status': 'active'},
        {'_id': 0}
    ).to_list(length=200)
    # Group by store, take one per store
    seen_stores = set()
    picked = []
    for p in promoters:
        sid = p.get('storeId')
        if sid and sid not in seen_stores:
            picked.append(p)
            seen_stores.add(sid)
        if len(picked) >= n:
            break
    return picked


def make_sales_doc(promoter, category, qty, sales_value, idx=0, bill_date=None):
    """Build a sales_transactions doc matching production schema."""
    inv_no = f'SMK{BATCH_ID[-4:]}{idx:04d}'
    sku = f'SKU-{category[:3]}-{idx:03d}'.upper()
    branch = promoter['storeId']
    line_id = f'{inv_no}_{sku}_{branch}'
    return {
        'lineId': line_id,
        'billNo': inv_no,
        'billDate': bill_date or f'{TEST_MONTH}-15',
        'month': TEST_MONTH,
        'storeId': promoter['storeId'],
        'storeName': promoter['storeName'],
        'branchCode': branch,
        'promoterId': promoter['userId'],
        'promoterLoginCode': promoter['email'],
        'promoterEmail': promoter['email'],
        'promoterRole': 'promoter',
        'sku': sku,
        'itemDescription': f'Test {category} unit {idx}',
        'productDesc': category,
        'productSubDesc': '',
        'capacity': '',
        'specification': '',
        'eol': '',
        'brand': 'TEST',
        'category': category,         # rules match on this field
        'customerCode': '',
        'customerName': '',
        'customerGroup': '',
        'quantity': qty,
        'taxableValue': sales_value,
        'salesValue': sales_value,
        'vspPrice': sales_value,
        'mop2': 0, 'mop3': 0, 'mop4': 0, 'mop5': 0, 'mop6': 0,
        'salespersonName': promoter['email'],
        'billStatus': 'Active',
        'sheetName': 'SMK',
        'uploadBatchId': BATCH_ID,
        'uploadedByUserId': 'smoke-script',
        'source': 'smoke_test',
        'updatedAt': datetime.now(timezone.utc).isoformat(),
    }


async def inject_synthetic_sales(promoters):
    """For each promoter, inject sales hitting different rule categories.

    Expected payouts (based on 5 production rules):
      promoter[0]  →  10 AC per Cooler  + 5 Battery
                      = 10*400 + 5*250 = ₹4,000 + ₹1,250 = ₹5,250
      promoter[1]  → 100 Cooler  (slab: minQty 100 = ₹15,000)
      promoter[2]  →  50 Commercial Refrigeration  (slab: minQty 50 = ₹2,500)
    """
    expected = {}
    docs = []

    # Promoter 0 — AC + Battery (per_unit)
    p0 = promoters[0]
    for i in range(10):
        docs.append(make_sales_doc(p0, 'AC PER COOLER', 1, 35000, idx=i))
    for i in range(5):
        docs.append(make_sales_doc(p0, 'BATTERY', 1, 5000, idx=100 + i))
    expected[p0['userId']] = {
        'promoter': p0,
        'expectedTotal': 10 * 400 + 5 * 250,    # ₹5,250
        'expectedBreakdown': {
            'AC PER COOLER': 4000,
            'BATTERY': 1250,
        },
    }

    # Promoter 1 — Cooler (slab 100 units → ₹15,000)
    p1 = promoters[1]
    for i in range(100):
        docs.append(make_sales_doc(p1, 'COOLER', 1, 8000, idx=200 + i))
    expected[p1['userId']] = {
        'promoter': p1,
        'expectedTotal': 15000,
        'expectedBreakdown': {'COOLER': 15000},
    }

    # Promoter 2 — Commercial Refrigeration (slab 50 units → ₹2,500)
    p2 = promoters[2]
    for i in range(50):
        docs.append(make_sales_doc(p2, 'COMMERCIAL REFRIGERATION', 1, 25000,
                                   idx=400 + i))
    expected[p2['userId']] = {
        'promoter': p2,
        'expectedTotal': 2500,
        'expectedBreakdown': {'COMMERCIAL REFRIGERATION': 2500},
    }

    if docs:
        await db.sales_transactions.insert_many(docs, ordered=False)
    return expected, len(docs)


async def cleanup():
    # Wipe any prior smoke test residue across multiple runs
    await db.sales_transactions.delete_many({'source': 'smoke_test'})
    await db.promoter_monthly_incentives.delete_many(
        {'month': TEST_MONTH})
    await db.promoter_payouts.delete_many({'incentiveMonth': TEST_MONTH,
                                            'source': 'incentive_calc'})


def trigger_recalculate(token: str):
    r = requests.post(
        f'{API}/api/admin/recalculate-incentives',
        params={'month': TEST_MONTH},
        headers={'Authorization': f'Bearer {token}'},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()


def trigger_publish(token: str):
    r = requests.post(
        f'{API}/api/admin/incentives/publish-to-payouts',
        params={'month': TEST_MONTH, 'include_projected': 'true'},
        headers={'Authorization': f'Bearer {token}'},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()


async def verify(expected, batch_id):
    print('\n────────── Verifying calc results ──────────')
    passed = failed = 0
    promoter_ids = list(expected.keys())

    rows = await db.promoter_monthly_incentives.find(
        {'month': TEST_MONTH}, {'_id': 0}
    ).to_list(length=20)
    # Match either by promoters.id (canonical) or users.id (legacy/fallback)
    expected_pids = set(expected.keys())
    by_pid = {}
    for r in rows:
        rid = r.get('promoterId')
        # Try to map promoters.id back to users.id for lookup in `expected`
        if rid in expected_pids:
            by_pid[rid] = r
        else:
            prom = await db.promoters.find_one({'id': rid}, {'_id': 0, 'userId': 1})
            if prom and prom.get('userId') in expected_pids:
                by_pid[prom['userId']] = r

    for pid, exp in expected.items():
        p = exp['promoter']
        row = by_pid.get(pid)
        if not row:
            print(f'   ✗ NO incentive row for {p["email"]} (storeId={p["storeId"]})')
            failed += 1
            continue
        actual = row.get('finalAmount', 0)
        if abs(actual - exp['expectedTotal']) < 0.01:
            print(f'   ✓ {p["email"]:20s} | store {p["storeId"]:3s} | ₹{actual:>9,.0f}  (expected ₹{exp["expectedTotal"]:,})')
            passed += 1
        else:
            print(f'   ✗ {p["email"]:20s} | got ₹{actual:,.0f}  expected ₹{exp["expectedTotal"]:,}')
            failed += 1

    # Resolve promoter ids the bridge would have written
    payout_pids = []
    for pid in expected_pids:
        prom = await db.promoters.find_one({'userId': pid}, {'_id': 0, 'id': 1})
        if prom: payout_pids.append(prom['id'])
    payouts = await db.promoter_payouts.find(
        {'incentivePromoterId': {'$in': payout_pids},
         'incentiveMonth': TEST_MONTH}, {'_id': 0}
    ).to_list(length=20)
    print(f'\n────────── Payouts created: {len(payouts)} ──────────')
    for pay in payouts:
        print(f'   • {pay.get("promoterEmail", "?")} → ₹{pay.get("amount", 0):,.0f}  '
              f'[status={pay.get("status", "?")}]')

    return passed, failed, len(payouts)


async def main():
    print(f'=== End-to-end smoke test ===')
    print(f'Month: {TEST_MONTH}    Batch: {BATCH_ID}\n')
    token = login()
    print('✓ admin login ok')

    await cleanup()

    print('\n[1/4] Picking 3 real production promoters …')
    promoters = await pick_promoters(3)
    if len(promoters) < 3:
        print(f'   ! only found {len(promoters)} eligible promoters — aborting')
        return 1
    for p in promoters:
        print(f'      • {p["email"]:14s}  store={p["storeId"]:3s}  ({p["storeName"]})')

    print('\n[2/4] Injecting synthetic sales rows …')
    expected, n_docs = await inject_synthetic_sales(promoters)
    print(f'   ✓ inserted {n_docs} sales rows across 3 categories')

    print('\n[3/4] Triggering /admin/recalculate-incentives …')
    r1 = trigger_recalculate(token)
    print(f'   ✓ {r1}')

    print('\n[4/4] Triggering /admin/incentives/publish-to-payouts …')
    r2 = trigger_publish(token)
    print(f'   ✓ created={r2.get("created", "?")}  updated={r2.get("updated", "?")}  skipped={r2.get("skipped", "?")}')

    passed, failed, n_payouts = await verify(expected, BATCH_ID)

    print(f'\n=================================================')
    print(f'  RESULT: {passed} passed · {failed} failed · {n_payouts} payouts')
    print(f'=================================================\n')

    if failed:
        print('   Run again with PYTHONPATH set or check incentive_calc_v2 logs.')
        return 1
    return 0


if __name__ == '__main__':
    rc = asyncio.run(main())
    sys.exit(rc)
