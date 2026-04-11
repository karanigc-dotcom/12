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

## Code Quality Refactoring (April 2026)
### Backend (Python)
- Extracted `_parse_header_columns`, `_get_cell`, `_validate_user_row`, `_build_user_doc` from `bulk_upload_users`
- Extracted `_resolve_store_roles` from `bulk_upload_stores`
- Split `_get_detailed_analytics` into `_aggregate_status_counts`, `_aggregate_store_summary`, `_aggregate_chart_data`, `_aggregate_audit_stats`
- Extracted `_build_submission_filters` from `get_all_submissions`
- Extracted `_compute_store_task_range`, `_compute_store_audit_range` from `_build_range_summary`
- Added type hints to `pdf_service.py`
- Fixed `random` → `secrets` in test_promoter_module.py
- Fixed `is True` → `== True` → `is True` in test assertions

### Frontend (React)
- Fixed React hook dependencies (useCallback with proper deps in AdminSubmissions, AdminAnalytics)
- Fixed empty catch blocks in AuthContext.js (added console.warn/debug)
- Replaced array index keys with unique IDs in 8+ components
- Extracted nested ternaries into helper functions (MobileAuditTask, PromoterVerification, PowerMobileAudit, MyIncentives)
- Extracted TaskCard and SubmitTaskDialog from ManagerDashboard (509→~350 lines)
- Extracted cell renderers in AdminAnalytics as named module components
- Removed 83 console.log/error/warn statements across codebase
- Fixed Babel metadata plugin crash (try-catch guard for cross-file prop resolution)

## Bug Fixes (April 2026)
- **Analytics Zero Data Bug**: Fixed BSON Date vs String querying via shared `build_date_filter()` in `utils.py`
- **Empty Mobile Validation**: Added `field_validator` to `LeadCreate` model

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
