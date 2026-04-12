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
- Push Notifications for Lead Routing
- CRM Lead Forwarding to Promoters
- Granular Reporting Filters (Date Range + Retail Head + Store + Promoter)
- Promoter-wise Closures in Lead Reports
- Promoter Leads Tab, Lead Reports on Power Dashboard
- Power User CRM Module (dashboard/power endpoint, scoped lead list/reports/filters)

### Retail Head Submissions View Fixes (April 2026)
- Issues 1, 2, 3, 5, 6: Period-synced submissions + analytics + pending stores + date/time

### Code Quality Refactoring (April 2026 — Round 3)
- **Critical #1**: Removed hardcoded secrets from test files — shared test_config.py + conftest.py
- **Critical #2**: Fixed 4 unused variable warnings in test files (ruff F841)
- **Critical #3**: Added eslint-disable comments to all intentionally-empty useCallback deps across ManagerDashboard, AdminDashboard, PromoterInchargeDashboard, HeadDashboard
- **Critical #4**: Added error logging to push notification subscribe/unsubscribe catch blocks
- **Important #5**: Extracted `_update_original_audit_on_approve()` helper from `admin_review_failed_audit`
- **Important #6**: Added type hints to `_parse_header_columns`, `_get_cell` in admin_bulk.py
- **Important #7**: Added type hints to `_build_submission_filters`, `_get_detailed_analytics`, `require_admin` in admin.py
- **Important #10**: Fixed 4 empty catch blocks (PowerMobileAudit, MobileAuditTask, LocationTracker, CrmLeadList) — added console.error with context
- **Important #11**: Added return type hints to key backend functions (admin.py, admin_bulk.py)
- **Items #8-9**: Large component splitting deferred — Babel visual-edits plugin crashes when extracting to new files. Helpers kept in same file.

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
