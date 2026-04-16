# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts
- **Backend**: FastAPI with Motor (async MongoDB)
- **Database**: MongoDB Atlas
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## What's Been Implemented (Complete)
- Full role-based auth/routing (12 roles), Task/Store/Submission workflows
- AI mobile IMEI verification, Store Visits, Location tracking, Push notifications
- SAP B1 HANA integration, Promoter module, Incentive engine, Bulk upload
- PWA, AI Assistant, Newsflash, CRM Module, Voice Notes, Daily Tracker, Lead Excel Export
- Attendance Analytics Module (4 tabs, charts, drilldown, export)
- Daily Attendance Summary Notification (9 AM IST push to admins/heads)
- Code Quality Refactoring Rounds 1-11

### Architectural Refactoring (April 2026)
**P0 — Consistency & DRY:**
- Centralized `IST_OFFSET` into `core/config.py` (removed from 12 files)
- Centralized role guards (`require_admin`, `require_head`, `require_manager`, `require_head_or_incharge`, `require_promoter_incharge`) + role sets (`HEAD_ROLES`, `ADMIN_ROLES`, `MANAGER_ROLES`) into `core/security.py` (removed 7 duplicate definitions across 8 route files)
- Normalized promoter status to lowercase `'active'` across all creation paths; simplified queries from `{'$in': ['active', 'Active', 'ACTIVE']}` to `{'status': 'active'}`

**P1 — Data Safety & Scalability:**
- Capped all unbounded `.to_list(10000/50000)` to `MAX_PAGE_SIZE` (5000) across routes
- Added cascade delete protection for stores: blocks deletion if active promoters exist, cleans `assignedStores` from heads and `storeId` from managers
- Added cascade delete protection for users: cleans all store reference fields (`retailHeadId`, `storeManagerMobileId`, etc.)

**P2 — Security:**
- Added login rate limiting: 10 attempts per 5-minute window per IP+email combo, returns HTTP 429

### Code Quality Round 11 (April 2026)
- Split `AttendanceAnalytics.js` (686L) into 7 sub-components under `components/admin/attendance/`
- Refactored `ai_assistant.py:execute_intent()` into 6 handler functions + dispatch table
- Refactored `admin_bulk.py:_process_store_update_row()` into helpers
- Added `useMemo` for expensive operations; replaced `is`/`is not` with `==`/`!=` in test files

## Pending / Backlog
### P1 - Upcoming
- Split `promoter.py` (2205L, 80 endpoints) into 4 route files (brands, attendance, master, requests)
- Extract shared admin/power query logic into service layer
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking
- PDF export for MIS reports

### P2
- Advanced Analytics (trend analysis, predictive insights)
- Auto-email digest for scheduled PDF reports
- Replace polling background tasks with APScheduler for production-grade scheduling

### P3 - Future
- Customer Communication (WhatsApp/SMS)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording
