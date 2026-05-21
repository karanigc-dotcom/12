# Test Credentials

## Preview Environment (NOW MIRRORS PRODUCTION MASTER DATA)
The preview DB was synced from production on Feb 21, 2026 via the admin-API
scraper at `/app/scripts/pull_prod_snapshot.py`.

After the sync, every user record from production was assigned a **universal
preview password = `preview123`** — log in as any production user to verify
their view of the data.

### Useful logins on preview
- Production admin: `karan.igc@gmail.com` / **`preview123`**
- Production admin: `admin@retailflow.com` / **`preview123`**
- Production admin: `mudit.agarwal@valueplusretail.com` / **`preview123`**
- Production admin: `admin2@valueplus.com` / **`preview123`**
- Any production head/manager/promoter — same universal password `preview123`

### Headcount mirrored from production
- 53 stores · 653 users · 516 promoters · 29 brands · 11 task templates · 13 visit checklist items · 5 incentive rules · 3 newsflash messages

### Resetting preview to seed-only state
Run `/app/seed_test_users.py` to recreate the original seed accounts below.

---

## Production Environment (UNCHANGED)
- Admin: karan.igc@gmail.com / KKMpass123

---

## Original Seed Accounts (only valid AFTER a re-seed)
- Admin: admin@retailflow.com / admin123
- Power User: power@retailflow.com / power123
- Head: head@retailflow.com / head123
- Manager: manager@retailflow.com / manager123 (storeId: STR001)
- PO Manager: pomanager@retailflow.com / po123
- VP Insta (Instagram Bot operator): vpinsta@valueplus.com / insta123
- Promoter Incharge: incharge1@vp.com / incharge123
- Promoter: rkvps25@vp.com / promo123 (Login ID: RKVPS25, storeId: STR001, brand: Samsung)
