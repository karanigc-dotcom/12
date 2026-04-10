# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 11 distinct user roles across 350+ stores with SAP B1 HANA integration.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI
- **Backend**: FastAPI with Motor (async MongoDB)
- **Database**: MongoDB Atlas
- **Integrations**: OpenAI GPT-4o (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## User Roles (11)
Admin, Power User, Retail Head (General/Mobile/Marketing/Accounts), Store Manager (General/Mobile/Accounts), Promoter Incharge, Promoter

## What's Been Implemented (Complete)
- Full role-based authentication and routing for 11 roles
- Task template management (CRUD, deadlines, text-input tasks)
- Store management (CRUD, multi-head assignments, geo-coordinates)
- Submission workflow (photo capture with timestamp watermarks, review/approve/reject)
- AI-powered mobile IMEI verification (GPT-4o OCR)
- Mobile audit no-repeat algorithm
- Admin manual review for failed audits (direct approval)
- Store Visit module (geo-verified check-in/checkout, checklists)
- Hourly location tracking & push notifications
- SAP B1 HANA push integration (Inventory + Sales)
- Promoter module (self-attendance, manager requests, head approvals, bulk ops)
- Incentive calculation engine (per_unit/slab, flat/%, MOP1/MOP3 conditions)
- Bulk upload engine (Users, Stores, Promoters, Brands, Incentives, Sales)
- PWA support (manifest.json, service workers)
- AI Retail Assistant chatbot (natural language queries)
- Newsflash alert broadcasting
- System-wide PDF export (Task Summary, Analytics, Audit, Attendance)
- Head data isolation by reviewerHeadType
- Power User dashboard (read-only admin view)
- Date picker and date range filters for analytics

## Code Quality Improvements (April 2026)
- **Security**: Removed hardcoded secrets, improved AuthContext token handling
- **React Performance**: Added useMemo/useCallback hooks to FailedAuditResolutions.js
- **Anti-patterns Fixed**: Replaced `is True` with `== True` in Python tests, converted nested ternaries to helper functions across PromoterDashboard, PromoterAttendance, IncentiveManagement
- **Refactored database.py**: Split monolithic `create_indexes` (200+ lines) into 5 focused helpers: `_cleanup_corrupted_mobile_fields`, `_migrate_date_fields`, `_link_managers_to_stores`, `_create_collection_indexes`, `_seed_default_incentive_rules`
- **Extracted shared Excel helpers**: Created `/app/backend/routes/excel_helpers.py` with `create_styled_workbook`, `apply_status_style`, `set_column_widths`, `auto_column_widths`, `workbook_to_response` — used across admin.py and admin_bulk.py
- **Frontend component extraction**: Extracted `SystemOverviewCards` and `TaskSummaryFilters` from AdminAnalytics.js (reduced from 542 to ~350 lines)
- **Bug fix**: Removed stray `ulkUploadStores;` reference causing runtime crash in BulkUploadStores.js
- **Stable keys**: Fixed React array index keys across components
- **Hook dependencies**: Fixed exhaustive dependency warnings

## Pending / Backlog
### P1 - Upcoming
- Native mobile app (React Native/Flutter) for true background location tracking
- Multi-language support (Hindi/regional)

### P2
- Advanced Analytics (trend analysis, predictive insights)
- Auto-email digest for scheduled PDF reports

### P3 - Future
- Customer Communication (WhatsApp/SMS)
- Dealer Management & Order Tracking
- Display Matrix Monitoring

## Key API Endpoints
- `POST /api/auth/login` — JWT authentication
- `GET /api/admin/analytics` — System overview stats
- `GET /api/admin/detailed-analytics` — Aggregated analytics
- `GET /api/admin/yesterday-summary` — Task summary report
- `GET /api/admin/export-report` — Excel export
- `GET /api/pdf/task-summary`, `/analytics`, `/audit`, `/attendance` — PDF exports
- `POST /api/admin/sap/push-inventory`, `/push-sales` — SAP webhooks
- `POST /api/ai/chat` — AI retail assistant

## Test Credentials
- Admin: admin@retailflow.com / admin123
- Power User: power@retailflow.com / power123
- Head: head@retailflow.com / head123
- Manager: manager@retailflow.com / manager123
- Promoter Incharge: incharge@retailflow.com / incharge123
- Promoter: promoter@test.com / 123
