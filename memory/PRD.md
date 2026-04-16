# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts
- **Backend**: FastAPI with Motor (async MongoDB), APScheduler for background tasks
- **Database**: MongoDB Atlas
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## Backend Route Structure (post-refactoring)
| File | Lines | Responsibility |
|------|-------|----------------|
| `routes/promoter.py` | 1240 | Promoter master CRUD, bulk ops, self-attendance, manager requests, head review |
| `routes/brands.py` | 120 | Brand CRUD, export, bulk upload |
| `routes/attendance.py` | 550 | Dashboard, analytics, drilldown, search, audit log for all roles |
| `routes/admin.py` | 1296 | User/task/store management, submissions, detailed analytics |
| `routes/leads.py` | 1653 | Lead CRM lifecycle, voice notes, AI scoring |
| `services/store_access.py` | 40 | Centralized store ID resolution by role |
| `services/background.py` | 230 | APScheduler with 6 cron/interval jobs |

## What's Been Implemented (Complete)
- Full role-based auth/routing (12 roles), Task/Store/Submission workflows
- AI mobile IMEI verification, Store Visits, Location tracking, Push notifications
- SAP B1 HANA integration, Promoter module, Incentive engine, Bulk upload
- PWA, AI Assistant, Newsflash, CRM Module, Voice Notes, Daily Tracker, Lead Excel Export
- Attendance Analytics Module (4 tabs, charts, drilldown, export)
- Daily Attendance Summary Notification (9 AM IST push to admins/heads)
- Code Quality Refactoring Rounds 1-11
- Full architectural refactoring (P0-P3)

### Route Split & APScheduler Migration (April 2026)
- Split `promoter.py` from 2205 lines → 1240 lines by extracting `brands.py` (120L) and `attendance.py` (550L)
- Created `services/store_access.py` — centralized `get_store_ids_for_user()` eliminating duplicated power_user store resolution
- Replaced 6 polling background tasks (`while True: sleep(60)`) with APScheduler using `CronTrigger` (daily jobs) and `IntervalTrigger` (5-min checks)
- Schedule: photo cleanup 2AM UTC, SAP sync 00:30 UTC, audit closure 15:30 UTC, attendance summary 03:30 UTC, deadline/location checks every 5min

### Architectural Refactoring (April 2026)
- Centralized `IST_OFFSET` into `core/config.py` (removed from 12 files)
- Centralized role guards into `core/security.py` (removed 7 duplicates from 8 route files)
- Normalized promoter status to lowercase `'active'`
- Added cascade delete protection for stores and users
- Added login rate limiting (10 attempts/5-min per IP+email)
- Capped all `.to_list()` to MAX_PAGE_SIZE

## Pending / Backlog
### P1 - Upcoming
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking
- PDF export for MIS reports

### P2
- Advanced Analytics (trend analysis, predictive insights)
- Auto-email digest for scheduled PDF reports
- Split `leads.py` (1653L) into CRM dashboard, voice notes, and reporting files

### P3 - Future
- Customer Communication (WhatsApp/SMS)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording
