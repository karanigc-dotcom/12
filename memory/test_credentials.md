# Test Credentials

## Preview Environment (MIRRORS PRODUCTION MASTER DATA + has standard test seed users)

The preview DB is synced from production via `/app/scripts/pull_prod_snapshot.py`.
After the sync, every imported production user gets a **universal preview
password = `preview123`**, AND the canonical test seed users below keep
their original passwords (pytest fixtures rely on these — the pull script
auto-restores them after each import).

### Standard test seed accounts (pytest-friendly)
- Admin: admin@retailflow.com / admin123
- Power User: power@retailflow.com / power123
- Head: head@retailflow.com / head123
- Manager: manager@retailflow.com / manager123 (storeId: STR001)
- PO Manager: pomanager@retailflow.com / po123
- VP Insta (Instagram Bot operator): vpinsta@valueplus.com / insta123
- Promoter Incharge: incharge1@vp.com / incharge123
- Promoter: rkvps25@vp.com / promo123 (Login ID: RKVPS25, storeId: STR001, brand: Samsung)

### Imported production users (universal preview password = `preview123`)
Sample admin accounts you can log into preview AS to verify their UI view:
- karan.igc@gmail.com / preview123  (your prod admin)
- mudit.agarwal@valueplusretail.com / preview123
- admin2@valueplus.com / preview123
- Any production head / manager / promoter — same universal password `preview123`

### Headcount currently in preview
- 53 stores · 653 users · 516 promoters · 29 brands · 11 task templates · 13 visit checklist items · 5 incentive rules · 3 newsflash messages.

---

## Production Environment (UNCHANGED)
- Admin: karan.igc@gmail.com / KKMpass123
