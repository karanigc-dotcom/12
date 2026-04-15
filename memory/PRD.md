# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI
- **Backend**: FastAPI with Motor (async MongoDB)
- **Database**: MongoDB Atlas
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## User Roles (12)
Admin, Power User, CRM, Retail Head (General/Mobile/Marketing/Accounts), Store Manager (General/Mobile/Accounts), Promoter Incharge, Promoter

## What's Been Implemented (Complete)
- Full role-based authentication and routing for 12 roles
- Task template management, Store management, Submission workflow
- AI-powered mobile IMEI verification (GPT-4o OCR)
- Store Visit module, Hourly location tracking & push notifications
- SAP B1 HANA push integration (Inventory + Sales)
- Promoter module (self-attendance, requests, approvals, bulk ops)
- Incentive calculation engine, Bulk upload engine
- PWA support, AI Retail Assistant chatbot, Newsflash alerts
- Head data isolation by reviewerHeadType, Power User dashboard
- AI CRM Module (Lead scoring, NLP updates, auto-assign, escalation)
- Push Notifications for Lead Routing, CRM Lead Forwarding
- Voice Note Feature (Whisper + GPT-4o), Voice Notes Dashboard
- Contacted Leads, Daily Task Tracker, Lead Excel Export
- Production Submissions & Analytics Deep Fix ($expr date normalization)
- Code Quality Refactoring Rounds 1-9

### Code Quality Round 9 (April 2026)
- **Python Refactoring**:
  - `download_template()` 84L/nest:6 → data-driven `TEMPLATE_CONFIGS` dict + 20-line function
  - `bulk_update_stores()` CC:28 → extracted `_process_store_update_row()` + `STORE_UPDATE_ROLE_COLS` mapping
  - `_resolve_store_roles()` CC:14 → `STORE_ROLE_MAPPING` table-driven approach
- **React Component Splitting**:
  - `PendingResolutions.js` 336→191L (extracted `ResolutionSubmitDialog.js` — self-contained dialog)
  - `StoreVisitFlow.js` 327→287L (extracted `StoreVisitParts.js` — CheckoutStep + DoneStep)
- **Performance**: useMemo for HeadLeads filterOptions, PromoterDashboard brandStats sort/brand filter, DetailedAnalytics BAR_RADIUS const
- **Hook fixes**: DetailedAnalytics fetchDetailedAnalytics → useCallback
- Result: **Zero webpack warnings**

### Code Quality Round 8 (April 2026)
- Console Cleanup: 14 console.error → devLog. Zero console statements.
- App.js: 12-level nested ternary → ROLE_REDIRECT_MAP lookup
- Component Splitting: PromoterMaster 367→322L, UsersManagement 352→302L, TasksManagement 331→287L, HeadSubmissionsView 354→280L, HeadLeads 330→250L
- Python: _process_store_row, _validate_coordinate_row extracted

### Code Quality Round 7 (April 2026)
- Removed ALL eslint-disable-next-line from 7 files (19 suppressions)
- Component splitting: AdminAnalytics 404→196L, ManagerDashboard 363→291L
- Python: _sync_head_assignments, _resolve_role_names, _process_user_row

## Pending / Backlog
### P1 - Upcoming
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking
- PDF export for MIS reports

### P2
- Advanced Analytics (trend analysis, predictive insights)
- Auto-email digest for scheduled PDF reports

### P3 - Future
- Customer Communication (WhatsApp/SMS for billing/lead notifications)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording (Twilio/Exotel integration)
