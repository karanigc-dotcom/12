# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI
- **Backend**: FastAPI with Motor (async MongoDB)
- **Database**: MongoDB Atlas
- **Integrations**: OpenAI GPT-4o (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## User Roles (12)
Admin, Power User, CRM, Retail Head (General/Mobile/Marketing/Accounts), Store Manager (General/Mobile/Accounts), Promoter Incharge, Promoter

## What's Been Implemented (Complete)
- Full role-based authentication and routing for 12 roles
- Task template management, Store management, Submission workflow
- AI-powered mobile IMEI verification (GPT-4o OCR)
- Store Visit module, Hourly location tracking & push notifications
- SAP B1 HANA push integration (Inventory + Sales)
- Promoter module (self-attendance, requests, approvals, bulk ops)
- Incentive calculation engine
- Bulk upload engine (Users, Stores, Promoters, Brands, Incentives, Sales)
- PWA support, AI Retail Assistant chatbot, Newsflash alerts
- System-wide PDF export
- Head data isolation by reviewerHeadType
- Power User dashboard, Date picker/range filters
- AI CRM Module (Lead scoring, NLP updates, auto-assign, escalation, dashboards)
- **Push Notifications for Lead Routing**: Managers get notified when new leads are assigned; Promoters get notified when leads are forwarded to them
- **CRM Lead Forwarding to Promoters** (SM can forward leads, Promoters can return them)
- **Granular Reporting Filters** (Date Range + Retail Head filters on CRM/Power dashboards; Store + Promoter + Date filters on Head dashboard)
- **Promoter-wise Closures** in Lead Reports
- **Promoter Leads Tab** on Promoter Dashboard (Attendance / My Leads / Incentives tabs)
- **Lead Reports** tab on Power User Dashboard

## Code Quality Refactoring (April 2026)
### Backend (Python) — Phase 1 + 2
- Removed 37 unused imports, 40 f-string placeholders, 1639 whitespace issues
- Fixed 3 unused variables (ai_verification.py, test files)
- Fixed re-exports in models/__init__.py and services/__init__.py (explicit `as` syntax)
- Fixed 33 E712 comparisons in test files (`== True` → `is True`)
- Added type hints to pdf_service.py
- Extracted helper functions from complex admin/bulk routes
- Fixed `random` → `secrets` in tests

### Frontend (React) — Round 1 + 2 + 3
- Converted 15+ shadowed `fetch()` functions to proper `useCallback` hooks (including StoreVisitFlow, HeadPromoterMaster, NewsflashAdmin in Round 3)
- Fixed 50+ empty catch blocks → added `console.debug` / `toast.error` error handling
- Replaced nested ternaries with explicit if/else in NotificationSettings, MyIncentives, PromoterLeads, PromoterInchargeDashboard
- Fixed 10+ array index keys → stable identifiers (PromoterDashboard, VisitReports, NewsflashAdmin, SubmissionReviewDialog, BulkUploadStores, BulkUpdateCoordinates, AuditUploadDialog)
- Added `useMemo` for AuthContext value object to prevent unnecessary re-renders
- Removed all console.log/warn statements (replaced with console.debug where needed)
- Fixed React hook dependencies, array index keys
- Fixed Babel metadata plugin crash

## Bug Fixes (April 2026)
- **Analytics Zero Data Bug**: Fixed BSON Date vs String querying via shared `build_date_filter()` in `utils.py`
- **Empty Mobile Validation**: Added `field_validator` to `LeadCreate` model
- **CRM Role Missing**: Added 'crm' to admin create user modal and VALID_ROLES
- **Bulk Upload Store Linking**: Fixed SM Accounts/Mobile not linking to stores collection

## Pending / Backlog
### P1 - Upcoming
- Native mobile app (React Native/Flutter) for background location tracking
- Multi-language support (Hindi/regional)

### P2
- Advanced Analytics (trend analysis, predictive insights)
- Auto-email digest for scheduled PDF reports

### P3 - Future
- Customer Communication (WhatsApp/SMS for billing/lead notifications)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Call recording AI analysis for CRM
- Duplicate lead detection & fraud detection
