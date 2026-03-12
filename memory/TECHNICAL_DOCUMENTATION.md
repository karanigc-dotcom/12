# VALUE PLUS — Complete Technical & Functional Documentation
## Retail Store Management & Reporting System

**Version:** 2.0.0  
**Generated:** March 2026  
**Platform:** Emergent.sh (React + FastAPI + MongoDB)  
**Production URL:** store-daily-reports.emergent.host  
**Branding:** Powered by AnimalAI

---

## 1. APP OVERVIEW

### Purpose
A comprehensive retail chain management platform for **VALUE PLUS** that handles daily store operations, staff monitoring, mobile inventory audits, promoter management, incentive calculations, and multi-level reporting across 350+ stores.

### Target Users
- Retail chain admin team (HQ)
- Regional retail heads (4 types)
- Store managers (3 types)
- Brand promoters
- Power users (read-only oversight)

### Main Business Problem It Solves
- Daily task compliance tracking across all stores with photo evidence
- AI-powered mobile phone inventory audits (IMEI verification)
- Real-time store manager location tracking / attendance
- Retail head store visit management with checklist ratings
- Brand promoter attendance, verification, and incentive management
- Multi-level approval workflows (manager → head → admin)
- SAP B1 integration for inventory and sales data sync

---

## 2. USER ROLES & PERMISSIONS

### 2.1 Admin (`admin`)
- **Full access** to all modules
- CRUD: Users, Stores, Tasks, Brands, Promoters, Incentive Rules
- Bulk upload/download for all master data (Excel)
- View all dashboards, analytics, reports
- SAP integration management (test connection, sync, push endpoints)
- Sidebar navigation with 14 sections grouped into Dashboard, Management, Audit & Tracking, Store Visits, Promoters

### 2.2 Retail Head (`head`)
- Reviews and approves/rejects daily task submissions from assigned stores
- Quick Review mode for rapid batch approvals
- Mobile Audit review: verify failed audits, direct approve
- Store Visit: geo-verified check-in → storefront photo → checklist rating (1-10) → promoter verification → geo-verified checkout
- Promoter Master (read-only for assigned stores)
- Approve/reject promoter add/remove requests from store managers
- Analytics dashboard for assigned stores
- Monthly incentive review: view, adjust, approve, lock

### 2.3 Retail Head Mobile (`head_mobile`)
- Same dashboard as Retail Head
- Sees only tasks with `reviewerHeadType: head_mobile`
- Reviews Mobile category promoters only
- Separate visit checklist from other head types

### 2.4 Marketing Head (`head_marketing`)
- Same dashboard as Retail Head
- Sees only tasks with `reviewerHeadType: head_marketing`
- Separate visit checklist

### 2.5 Accounts Head (`head_accounts`)
- Same dashboard as Retail Head
- Sees only tasks with `reviewerHeadType: head_accounts`
- Separate visit checklist

### 2.6 Store Manager (`manager`)
- Submits daily tasks (photo + text) with geo-fencing
- Mobile Audit: photograph 3 randomly selected phones for IMEI verification
- Fix failed audits: resubmit photos for AI re-verification
- View promoter attendance (read-only) at their store
- Add/remove promoter requests (goes to head for approval)
- Update promoter weekly off day and mobile number
- Confirm daily promoter attendance accuracy (12:30 PM IST)
- View own incentives (category breakdown, slab progress, bill details)
- Location tracked every hour (10:30 AM - 9:30 PM IST)

### 2.7 SM Mobile (`manager_mobile`)
- Same dashboard as Store Manager
- Sees only tasks with `reviewerHeadType: head_mobile`
- Fallback: if no SM Mobile assigned, regular SM gets those tasks

### 2.8 SM Accounts (`manager_accounts`)
- Same dashboard as Store Manager
- Sees only tasks with `reviewerHeadType: head_accounts`

### 2.9 Power User (`power_user`)
- Read-only admin-like visibility (NO Users/Tasks/Stores/Upload access)
- Assigned to specific retail heads → sees only their stores' data
- All analytics, submissions, mobile audit, attendance, visit reports — filtered
- Separate dashboard at `/power`

### 2.10 Promoter (`promoter`)
- Simple mobile-first daily attendance: selfie + geo-fencing
- View "My Incentives": current month earnings, category breakdown, slab progress bars, bill details, payout history
- One attendance per day, geo-verified at store location

---

## 3. MODULES / FEATURES BUILT

### 3.1 Authentication & Authorization
- **JWT-based auth** with 30-day token expiry
- Login ID supports email or plain username (for promoters)
- Auto-logout on 401 (expired token)
- Role-based route protection on frontend
- Password hashing with bcrypt

### 3.2 Task Management
- **Who:** Admin creates → Store Managers submit → Heads review
- **Screens:** Admin Tasks page, Manager Task list, Head Submissions
- **Fields:** Title, Description, requiresImages, maxImages, requiresText, textPrompt, reviewerHeadType, hasDeadline, deadlineTime, hasStartTime, startTime
- **Features:**
  - Photo tasks: camera-only capture with timestamp watermark (date+time IST burned onto image)
  - Text tasks: predefined question/prompt with text response
  - Start time: task submission blocked before specified IST time (auto-refreshes every 60s)
  - Deadline: tracked for on-time compliance
  - Reviewer routing: each task assigned to a specific head type
  - Geo-fencing: all submissions verified within 700m of store

### 3.3 Mobile Inventory Audit
- **Who:** Admin uploads stock sheet → System randomly assigns 3 phones per store → Manager photographs → AI verifies IMEI
- **Smart Selection:** No-repeat algorithm ensures all phones are audited over time before repeating
- **AI Verification:** OpenAI GPT-4o OCR extracts serial number from photo, compares with expected IMEI
- **Failed Audit Resolution:** Manager resubmits → Head/Admin reviews → Direct approve option
- **9 PM Auto-closure:** Background job at 9 PM IST moves unsubmitted audits to "Unresolved Failed Audits"
- **Duplicate Prevention:** `$pull` + `$push` prevents multiple entries for same mobileId on retry
- **Stats:** Completed, In Progress, Pending, Unresolved Failed counts
- **SAP Integration:** Daily stock push via API or manual Excel upload

### 3.4 Location Attendance Tracking
- **Who:** Store Managers (auto-tracked)
- **12 hourly slots:** 10:30 AM to 9:30 PM IST
- **Auto-ping:** LocationTracker component pings GPS every 60 seconds when app is open
- **Push notification reminders:** If ping missed, notification sent 5 min after slot
- **Admin/Power report:** Daily grid (manager × time slots) with green/red/grey status
- **Distance shown** for absent pings

### 3.5 Store Visit Management
- **Who:** All retail head types
- **5-step flow:** Select store → Storefront photo (geo-verified) → Complete checklist → Promoter verification → Checkout (geo-verified)
- **Checklist:** Separate per head type, admin-defined parameters, 1-10 rating + optional comment + optional/required photo
- **Checkout:** Geo-verified OR remote checkout (flagged in reports)
- **Active visit resume:** If page refreshed, visit continues from where left off
- **Time tracking:** checkout time - checkin time = time spent at store
- **Analytics:** Total visits, unique stores visited, not visited stores, avg time, avg rating, visit coverage %, monthly frequency table, store-wise analytics

### 3.6 Promoter Management
- **Brand Master:** Admin CRUD (name + category: Retail/Mobile/Finance), export
- **Promoter Master:** Admin CRUD with login credentials, bulk upload/export, brand dropdown (auto-sets category)
- **Promoter Login:** Own app with daily selfie attendance (geo-verified)
- **Manager View:** Read-only promoter list with live attendance, add/remove requests (→ head approval), update weekly off + mobile
- **Head View:** Read-only promoter master for assigned stores, approve/reject add/remove requests
- **Verification:** During store visit, head rates promoters on Grooming, Uniform, Product Knowledge, Sales Push (1-5)
- **Attendance Confirmation:** Store manager confirms accuracy daily at 12:30 PM IST
- **Dashboard:** Total, present %, absent %, brand-wise, store gaps, frequent absent (3+ in 30 days), verification pending

### 3.7 Incentive Management
- **Separate rules for Promoters and Store Managers** (applicableTo field)
- **Rule types:** Per Unit (flat ₹ or % of sales) + Slab Based (flat ₹ or % of sales)
- **Matching:** SKU > Brand > Category (most specific wins)
- **Price conditions:** At MOP1, MOP1 less X%, At MOP3, MOP3 less X%
- **Sales data:** SAP push endpoint + manual Excel upload (BillNo, Date, Store, Promoter, SKU, Category, Brand, Qty, Value, MOP1, MOP3, Status)
- **Auto-calculation:** Triggers on every sales sync, excludes cancelled bills, respects locked months
- **Monthly lifecycle:** Projected → Approved → Locked
- **Manual adjustment:** Head can adjust with reason before locking
- **Promoter/Manager App:** Total earnings, category breakdown, slab progress bars ("X units to next slab"), bill-level detail, payout history
- **Bulk upload:** Template + upload for incentive rules (per-unit and slab)

### 3.8 Submissions & Analytics
- **Admin Overview:** System stats + Task Summary Report (date picker, date range, retail head filter)
- **Detailed Analytics:** Daily/monthly charts, store-wise breakdown, mobile audit analytics, Excel export
- **Submissions:** Server-side pagination (12/page), filters: retail head, store, status, date range
- **Yesterday's Summary:** Grid of stores × tasks with green/red/grey status

### 3.9 Push Notifications
- **VAPID-based** web push notifications
- **Deadline reminders:** 30 min before task deadline
- **Missed location ping reminders:** 5 min after each tracking slot
- **Service worker:** Handles push display, notification click → opens app

### 3.10 PWA Support
- **manifest.json:** standalone display, custom icon, dark navy theme
- **Service worker:** Offline caching (network-first), push handling
- **Install prompt:** "Add to Home Screen" on mobile
- **Title:** VALUE PLUS

### 3.11 Photo Management
- **Timestamp watermark:** Every uploaded photo gets DD/MM/YYYY HH:MM:SS AM IST burned at bottom
- **Image compression:** Auto-compressed to max 1200px, JPEG quality 0.7
- **Camera-only:** `capture="environment"` on all file inputs
- **40-day auto-deletion:** Background job deletes photos older than 40 days
- **Successful AI verification:** Image deleted immediately after match to save space

---

## 4. DATABASE STRUCTURE (MongoDB Collections)

### 4.1 `users`
| Field | Type | Description |
|-------|------|-------------|
| id | string (UUID) | Primary key |
| email | string | Login ID (unique) |
| password | string | Bcrypt hash |
| role | string | admin/head/head_mobile/head_marketing/head_accounts/manager/manager_mobile/manager_accounts/power_user/promoter |
| storeId | string | For managers/promoters |
| storeName | string | Denormalized |
| assignedStores | array[string] | For heads: list of storeIds |
| assignedRetailHeads | array[string] | For power users: list of head userIds |
| promoterId | string | For promoter role: links to promoters collection |

### 4.2 `stores`
| Field | Type | Description |
|-------|------|-------------|
| id / storeId | string | Primary key |
| name | string | Store name |
| retailHeadId | string | Required |
| retailHeadMobileId | string | Optional |
| marketingHeadId | string | Optional |
| accountsHeadId | string | Optional |
| storeManagerMobileId | string | Optional |
| storeAccountsId | string | Optional |
| latitude / longitude | float | Geo-coordinates for fencing |

### 4.3 `task_templates`
| Field | Type | Description |
|-------|------|-------------|
| id | string | Primary key |
| title, description | string | Task info |
| requiresImages / maxImages | bool / int | Photo requirements |
| requiresText / textPrompt | bool / string | Text input requirements |
| reviewerHeadType | string | head/head_mobile/head_marketing/head_accounts |
| hasDeadline / deadlineTime | bool / string | e.g., "10:30" |
| hasStartTime / startTime | bool / string | e.g., "18:00" |

### 4.4 `submissions`
| Field | Type | Description |
|-------|------|-------------|
| id | string | Primary key |
| storeManagerId, storeId, taskTemplateId | string | Foreign keys |
| date | string | YYYY-MM-DD |
| images | array[string] | Base64 photos |
| textResponse / textPrompt | string | Text submission |
| status | string | pending/approved/rejected |
| rating | int | 1-5 by head |
| reviewedBy, reviewedAt | string/datetime | Review info |

### 4.5 `mobile_inventory`
| Field | Type | Description |
|-------|------|-------------|
| storeId, modelName, serialNumber | string | Phone details |
| uploadDate | string | YYYY-MM-DD |
| source | string | sap_push / manual_upload |

### 4.6 `mobile_audit_tasks`
| Field | Type | Description |
|-------|------|-------------|
| storeId, date | string | Per store per day |
| assignedMobiles | array | [{id, modelName, serialNumber}] |
| submittedImages | array | [{mobileId, imageUrl, verification: {status, confidence, ...}}] |
| status | string | pending/partial/completed |

### 4.7 `failed_audit_resolutions`
| Field | Type | Description |
|-------|------|-------------|
| auditTaskId, mobileId | string | Links to audit |
| expectedSerial, foundSerials | string/array | Mismatch details |
| originalImageUrl, resolutionImageUrl | string | Photos |
| status | string | pending/resolution_submitted/approved/rejected |
| reason | string | e.g., "not_submitted_by_deadline" |

### 4.8 `location_pings`
| Field | Type | Description |
|-------|------|-------------|
| managerId, date | string | Per manager per day |
| slots | object | {"10:30": {latitude, longitude, distance, withinRadius, timestamp}, ...} |

### 4.9 `store_visits`
| Field | Type | Description |
|-------|------|-------------|
| retailHeadId, storeId, date | string | Visit identity |
| storefrontPhoto | string | Base64 |
| ratings | array | [{checklistItemId, rating(1-10), comment, photo}] |
| averageRating | float | Calculated |
| status | string | in_progress/checklist_done/completed |
| startedAt, checklistCompletedAt, checkoutAt | datetime | Time tracking |
| timeSpentMinutes | float | Calculated |
| remoteCheckout | bool | Flagged if outside geo-range |

### 4.10 `visit_checklist_items`
| Field | Type | Description |
|-------|------|-------------|
| title, description | string | Parameter info |
| headType | string | head/head_mobile/head_marketing/head_accounts |
| photoRequired | bool | Mandatory photo for this parameter |
| order | int | Display sequence |

### 4.11 `promoters`
| Field | Type | Description |
|-------|------|-------------|
| id, userId | string | PK + link to users |
| name, mobile, email | string | Details |
| brand, category | string | Brand + Retail/Mobile/Finance |
| storeId, storeName | string | Assignment |
| weeklyOffDay | string | Monday-Sunday |
| joiningDate, status | string | Active/Inactive |
| pendingCredentials | bool | Needs admin to set login |
| createdVia | string | admin / store_request |

### 4.12 `promoter_attendance`
| Field | Type | Description |
|-------|------|-------------|
| promoterId, date | string | Per promoter per day |
| present, weekOff | bool | Status |
| timeIn, photo | string | Evidence |
| selfMarked | bool | Marked by promoter themselves |
| latitude, longitude | float | Geo data |

### 4.13 `promoter_verifications`
| Field | Type | Description |
|-------|------|-------------|
| promoterId, date, verifiedBy | string | Per verification |
| grooming, uniform, productKnowledge, salesPush | int | 1-5 ratings |
| averageRating | float | Calculated |
| remarks | string | Optional |

### 4.14 `promoter_requests`
| Field | Type | Description |
|-------|------|-------------|
| action | string | add / remove |
| storeId, name, brand, category | string | Details |
| reviewHeadType | string | Routes to correct head |
| status | string | pending/approved/rejected |

### 4.15 `attendance_confirmations`
| Field | Type | Description |
|-------|------|-------------|
| storeId, date, confirmedBy | string | Daily confirmation |

### 4.16 `brands`
| Field | Type | Description |
|-------|------|-------------|
| name | string | Brand name (unique) |
| category | string | Retail/Mobile/Finance |

### 4.17 `sales_transactions`
| Field | Type | Description |
|-------|------|-------------|
| billNo | string | Unique bill number |
| billDate, storeId, promoterId | string | Transaction details |
| sku, category, brand | string | Product info |
| quantity, salesValue | float | Numbers |
| mop1, mop3 | float | Price reference points |
| billStatus | string | Active/Cancelled |
| source | string | sap_push / manual_upload |

### 4.18 `incentive_rules`
| Field | Type | Description |
|-------|------|-------------|
| name, incentiveType | string | per_unit / slab |
| rateType | string | flat / percent |
| applicableTo | string | promoter / store_manager |
| category, brand, sku | string | Match criteria (most specific wins) |
| rate | float | Per-unit rate |
| slabs | array | [{minQty, amount}] |
| priceCondition | string | none/at_mop1/mop1_less_pct/at_mop3/mop3_less_pct |
| priceThresholdPercent | float | Max discount % |
| validFrom, validTo | string | Date range |
| active | bool | Enabled/disabled |

### 4.19 `promoter_monthly_incentives`
| Field | Type | Description |
|-------|------|-------------|
| promoterId, month | string | Per person per month |
| roleType | string | promoter / store_manager |
| categoryBreakdown | array | Per-rule calculated incentives |
| totalIncentive, manualAdjustment, finalAmount | float | Amounts |
| status | string | Projected/Approved/Locked |

### 4.20 `push_subscriptions`
| Field | Type | Description |
|-------|------|-------------|
| userId | string | User link |
| subscription | object | Web push subscription data |

---

## 5. INTEGRATIONS

### 5.1 SAP Business One (B1 HANA)
- **Server:** sap.valueplusretail.com
- **Database:** LIVE_VP_RETAIL
- **Connection:** Push-based (SAP → our API) due to non-static IP
- **Inventory Push:** `POST /api/admin/sap/push-inventory` — daily stock sheet (WhsCode, ItemName, MnfSerial)
- **Sales Push:** `POST /api/admin/sap/push-sales` — daily transactions (BillNo, Date, Store, Promoter, SKU, Qty, Value, MOP1, MOP3, Status)
- **Auth:** `X-API-Key` header with shared secret
- **Auto-triggers:** Inventory → generates audit tasks; Sales → recalculates incentives

### 5.2 OpenAI GPT-4o (via Emergent Integration)
- **Purpose:** AI-powered serial number OCR for mobile audit
- **Library:** `emergentintegrations`
- **Key:** Emergent LLM Key (universal)
- **Flow:** Photo uploaded → image sent to GPT-4o → extracts visible serial numbers → compares with expected IMEI → returns verified/failed/needs_review

### 5.3 MongoDB Atlas
- **Provider:** Cloud-hosted MongoDB Atlas
- **Connection:** Async via `motor` (AsyncIOMotorClient)
- **Pool:** 50 max / 10 min connections
- **Timeouts:** 60s socket, 20s connect
- **Read preference:** secondaryPreferred (load distribution)
- **Indexes:** 30+ indexes across all collections

### 5.4 Web Push (VAPID)
- **Standard:** Web Push Protocol with VAPID keys
- **Library:** `pywebpush`
- **Triggers:** Task deadline reminders, missed location pings

---

## 6. WORKFLOWS / AUTOMATIONS

### 6.1 Daily Task Workflow
`Admin creates task template → Manager sees task (filtered by role) → Manager captures photo/text at store (geo-verified, timestamped) → Submission goes to assigned head type → Head reviews (approve/reject with rating 1-5) → Analytics updated`

### 6.2 Mobile Audit Workflow
`Admin uploads stock sheet (or SAP pushes daily) → System selects 3 random phones per store (no repeats) → Manager photographs each phone → AI verifies IMEI → Match: verified (image deleted) | No match: failed audit resolution created → Manager resubmits → Head/Admin reviews → 9 PM: unsubmitted audits auto-fail`

### 6.3 Location Tracking Workflow
`Manager opens app → LocationTracker auto-pings every 60s → At each hourly slot (±10 min), ping recorded → If missed, push notification sent 5 min later → Admin sees daily grid (present/absent/no data per slot)`

### 6.4 Store Visit Workflow
`Head clicks "Store Visit" → Selects store → Geo-verified check-in + storefront photo → Completes checklist (1-10 ratings per parameter, photo if required) → Verifies present promoters (grooming/uniform/knowledge/sales 1-5) → Geo-verified checkout (or remote checkout if already left) → Time spent calculated → Visit appears in admin/power reports`

### 6.5 Promoter Lifecycle
`Admin creates brand master → Admin creates promoter (with login) OR Store manager requests add (→ head approves → admin sets login) → Promoter marks daily selfie attendance (geo-verified) → Manager confirms accuracy at 12:30 PM → Head verifies during store visit → Admin sees dashboard (present %, brand-wise, store gaps, frequent absent)`

### 6.6 Incentive Calculation Workflow
`Admin defines rules (per-unit/slab, flat/%, SKU/Brand/Category match, MOP1/MOP3 conditions, promoter/SM) → SAP pushes daily sales → Engine recalculates: groups by person+rule → applies price filter → calculates per-unit or finds slab → stores monthly record → Promoter/Manager sees breakdown + slab progress → Head reviews, adjusts, approves → Head locks month (prevents recalculation)`

### 6.7 Background Jobs
| Job | Schedule | Action |
|-----|----------|--------|
| Photo cleanup | Daily | Delete photos older than 40 days |
| Deadline notifications | Every 60s | Push reminders 30 min before deadline |
| Location ping reminders | Every 60s | Push if manager missed hourly slot |
| SAP inventory sync | 6:00 AM IST | Auto-pull from SAP (if reachable) |
| Audit closure | 9:00 PM IST | Move unsubmitted audits to failed |

---

## 7. DASHBOARDS & REPORTS

| Dashboard | Who Can Access | Key Metrics |
|-----------|---------------|-------------|
| System Overview | Admin, Power | Users, Stores, Tasks, Submissions, Task Summary grid |
| Detailed Analytics | Admin, Power, Head | Daily/monthly charts, store-wise, mobile audit weekly/monthly |
| Submissions | Admin, Power, Head | Paginated list with filters (head, store, status, dates) |
| Mobile Audit | Admin, Power, Head | Inventory, tasks, completed, in-progress, pending, unresolved |
| Attendance | Admin, Power | Hourly location grid per manager |
| Store Visit Reports | Admin, Power | Visits, frequency, avg time, rating, not visited, store-wise |
| Promoter Dashboard | Admin, Head | Total, present %, absent %, brand-wise, store gaps, frequent absent |
| Incentive Overview | Admin | Total payout, promoter count, projected/approved/locked |
| My Incentives | Promoter, Manager | Earnings, category breakdown, slab progress, bill details, history |

---

## 8. PENDING / PARTIALLY BUILT FEATURES

| Feature | Status | Notes |
|---------|--------|-------|
| SAP B1 pull-based sync | Built but unreachable | SAP server behind firewall; push-based alternative is live |
| Push notifications | Backend ready | Service worker registered; requires user to grant browser permission |
| Geo-fencing for all managers | Functional | Location permission required; no data if browser closed |
| PDF export | Not started | Currently Excel-only exports |
| Multi-language support | Not started | Hindi/regional languages |
| Native mobile app | Not started | Currently PWA; true background tracking needs native |

---

## 9. ARCHITECTURE SUMMARY

### Frontend
- **Framework:** React 18 with Create React App
- **UI Library:** Shadcn/UI (70+ components at `/components/ui/`)
- **Styling:** Tailwind CSS
- **Charts:** Recharts
- **Date handling:** date-fns
- **Calendar:** react-day-picker
- **Icons:** Lucide React
- **State:** React Context (AuthContext) + local state
- **Routing:** React Router v6
- **HTTP:** Axios with JWT interceptor
- **PWA:** manifest.json + Service Worker

### Backend
- **Framework:** FastAPI (Python 3)
- **Database Driver:** Motor (async MongoDB)
- **Auth:** JWT (PyJWT) + Bcrypt
- **File Processing:** OpenPyXL (Excel), Pillow (images)
- **AI:** emergentintegrations (OpenAI GPT-4o)
- **Push:** pywebpush
- **HTTP Client:** httpx (SAP integration)
- **Background:** asyncio tasks (no Celery needed)
- **Total:** 12 route modules, 8 models, 5 services

### Database
- **MongoDB Atlas** (cloud-hosted, replica set)
- **20 collections** with 30+ indexes
- **Connection pooling:** 50 max, secondaryPreferred reads

### API Structure
- All routes prefixed with `/api`
- Auth: `/api/auth/login`, `/api/auth/me`
- Admin: `/api/admin/*` (40+ endpoints)
- Manager: `/api/manager/*` (10+ endpoints)
- Head: `/api/head/*` (15+ endpoints)
- Power: `/api/power/*` (mirrors admin, filtered)
- Promoter: `/api/promoter/*`
- SAP Push: `/api/admin/sap/push-inventory`, `/api/admin/sap/push-sales`

### Code Statistics
- **Backend:** ~7,500 lines across 25 Python files
- **Frontend:** ~12,000 lines across 90 JS/JSX files (excluding UI components)
- **Total custom code:** ~19,500 lines

---

## 10. IMPROVEMENT OPPORTUNITIES

### High Priority
1. **Native Mobile App** (React Native / Flutter) — enables true background location tracking, camera access, offline support
2. **Real-time Notifications** — WebSocket for instant updates instead of polling
3. **Role-based Dashboard Customization** — admin configures what each role sees
4. **Audit Trail / Activity Log** — track who changed what, when (compliance)
5. **SAP Real-time Integration** — webhooks or message queue for instant sync instead of daily batch

### Medium Priority
6. **PDF Report Generation** — branded reports for management review
7. **Advanced Analytics** — trend analysis, predictive insights, comparison periods
8. **Offline Mode** — queue submissions when offline, sync when back online
9. **Multi-language** — Hindi, regional language support
10. **Image CDN** — move photos to cloud storage (S3/GCS) instead of base64 in MongoDB

### Low Priority / Future
11. **Customer Communication** — WhatsApp/SMS integration for billing notifications
12. **Display Matrix Monitoring** — track in-store product displays
13. **Vehicle/Logistics Tracking** — GPS tracking for delivery
14. **Dealer Management** — dealer onboarding and order tracking
15. **AI-powered Insights** — anomaly detection, automated recommendations

---

## 11. API ENDPOINTS REFERENCE (Key Endpoints)

### Authentication
- `POST /api/auth/login` — Login (returns JWT)
- `GET /api/auth/me` — Current user

### Admin
- `CRUD /api/admin/users`, `/api/admin/tasks`, `/api/admin/stores`
- `GET /api/admin/analytics`, `/api/admin/detailed-analytics`
- `GET /api/admin/yesterday-summary?date=&start_date=&end_date=`
- `GET /api/admin/all-submissions?page=&date_from=&retail_head_id=`
- `GET /api/admin/location-report?date=`
- `GET /api/admin/visit-reports?date_from=&head_type=`
- `CRUD /api/admin/visit-checklist`
- `CRUD /api/admin/promoters`, `/api/admin/brands`
- `GET /api/admin/promoter-dashboard?brand=`
- `CRUD /api/admin/incentive-rules`
- `GET /api/admin/incentive-overview?month=`
- `POST /api/admin/sap/push-inventory`, `/api/admin/sap/push-sales`

### Bulk Operations
- `GET /api/admin/download-template/{type}` (users/stores/sales/promoters/incentive-rules)
- `POST /api/admin/bulk-upload-stores`, `/bulk-update-stores`
- `POST /api/admin/bulk-upload-promoters`
- `POST /api/admin/bulk-upload-incentive-rules`
- `GET /api/admin/export-stores-full`, `/export-promoters`, `/export-brands`, `/export-incentive-rules`

### Manager
- `GET /api/manager/tasks`, `/api/manager/today-status`
- `POST /api/manager/submit`
- `POST /api/manager/location-ping`
- `GET /api/manager/store-promoters`
- `POST /api/manager/confirm-attendance`
- `GET /api/manager/my-incentives`

### Head
- `GET /api/head/submissions`
- `POST /api/head/review`
- `POST /api/head/visit/start`, `/submit`, `/checkout`
- `GET /api/head/promoter-requests`
- `POST /api/head/promoter-request-review`
- `GET /api/head/promoter-incentives?month=`
- `POST /api/head/lock-incentives?month=`

### Promoter
- `GET /api/promoter/today`
- `POST /api/promoter/mark-attendance`
- `GET /api/promoter/my-incentives`, `/my-incentive-bills?month=`

---

*End of Documentation*
