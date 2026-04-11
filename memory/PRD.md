# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Now includes an AI-powered Lead Management & CRM module.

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

## AI CRM Module (April 2026)
- **Backend**: `leads.py` routes (CRUD, dashboards, reporting), `lead_ai.py` service (GPT-4o scoring & NLP)
- **Frontend**: CrmDashboard page, CrmLeadList, LeadCreateForm, LeadDetailDrawer components
- **Features**: AI lead scoring (temperature, closure probability, priority), NLP update analysis, auto-assign to store manager, escalation detection, timeline tracking
- **Role Access**: CRM/Admin (full), Retail Head (store performance), Store Manager (assigned leads)
- **Validation**: Mobile number required (non-empty), Notes required for closing leads

## Recent Bug Fixes (April 2026)
- **Analytics Zero Data Bug (CRITICAL)**: Fixed BSON Date vs String querying via shared `build_date_filter()` in `utils.py`
- **Empty Mobile Validation**: Added `field_validator` to `LeadCreate` model rejecting empty/whitespace mobile numbers

## Code Quality Improvements (April 2026)
- Extracted Excel logic into `excel_helpers.py`, split massive admin functions
- Extracted SystemOverviewCards and TaskSummaryFilters from AdminAnalytics
- Replaced `is True` with `== True`, removed nested ternaries, added useMemo/useCallback

## Pending / Backlog
### P1 - Upcoming
- Native mobile app (React Native/Flutter) for true background location tracking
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
