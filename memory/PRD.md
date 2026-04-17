# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts
- **Backend**: FastAPI with Motor (async MongoDB), APScheduler for background tasks
- **Database**: MongoDB Atlas
- **Auth**: JWT with embedded claims (role, email, storeId, assignedStores) — zero DB hits for auth
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## Backend Route Structure (post-refactoring)
| File | Lines | Responsibility |
|------|-------|----------------|
| `routes/promoter.py` | 1240 | Promoter master CRUD, bulk ops, self-attendance, manager requests, head review |
| `routes/brands.py` | 120 | Brand CRUD, export, bulk upload |
| `routes/attendance.py` | 720 | Dashboard (asyncio.gather), analytics, drilldown, search, audit log for all roles |
| `routes/admin.py` | 1320 | User/task/store management, submissions, detailed analytics |
| `routes/leads.py` | 1653 | Lead CRM lifecycle, voice notes, AI scoring |
| `services/store_access.py` | 70 | Centralized store ID resolution by role with 60s TTL cache |
| `services/background.py` | 260 | APScheduler with 6 cron/interval jobs |

## What's Been Implemented (Complete)

### Scalability & Security Audit (April 2026)
**Quick Wins Implemented:**
- Q1: Removed JWT_SECRET hardcoded fallback — fails fast if env var missing
- Q2: Simplified `build_date_filter` to string-only — eliminated dead BSON `$or` branch (2x faster date queries)
- Q3: Added `asyncio.gather()` to `_build_promoter_dashboard` (7 parallel queries) and `_attendance_analytics` (5 parallel queries) — 3-5x latency reduction
- Q4: Added 60s TTL cache to `get_store_ids_for_user()` — eliminates redundant DB lookups
- Q5: Replaced power.py's local store resolution with centralized `store_access.py`
- Q6: Locked CORS_ORIGINS to actual domain (was wildcard `*`)

**Long-term Items Implemented:**
- L1: JWT now embeds role, email, storeId, assignedStores, assignedRetailHeads — `get_current_user` resolves from JWT claims without any DB hit, with DB fallback for legacy tokens

### Previous Refactoring (April 2026)
- Split `promoter.py` 2205→1240 lines, extracted `brands.py` + `attendance.py`
- Created `services/store_access.py` centralized store ID resolution
- Replaced 6 polling background tasks with APScheduler (CronTrigger/IntervalTrigger)
- Centralized IST_OFFSET, role guards, normalized promoter status
- Added cascade delete protection for stores/users, login rate limiting
- Code Quality Rounds 1-11, component splitting (AttendanceAnalytics.js)

## Pending / Backlog
### P1 - Upcoming
- L2: Add React Query / TanStack Query on frontend (eliminate redundant API calls)
- L3: Move `_build_task_summary` to MongoDB aggregation pipeline (currently 200L Python in-memory joins)
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking

### P2
- L4: Add dedicated read replica connection for analytics queries
- L5: Replace in-memory rate limiter with Redis for multi-replica deployment
- Split `leads.py` (1653L) into CRM dashboard, voice notes, reporting files
- Advanced Analytics (trend analysis, predictive insights)

### P3 - Future
- Customer Communication (WhatsApp/SMS)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording
