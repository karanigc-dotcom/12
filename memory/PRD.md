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
- Code Quality Refactoring (React hooks, ESLint, Python cleanup) — 3 rounds

### Retail Head Submissions View Fixes (April 2026)
- **Issue 1 Fix**: Submissions now filtered by period (daily/monthly) to match analytics — no stale/empty data on refresh
- **Issue 2 Fix**: Analytics cards (Total, Approved, Pending, Avg Rating) synced with submission list via shared period filter
- **Issue 3 Fix**: "Stores Pending Submission" section shows stores that haven't submitted for selected period
- **Issue 5 Fix**: Date+time displayed on every submission card (both Pending and Reviewed tabs)
- **Issue 6 Fix**: Monthly/daily toggle now updates both submissions list AND analytics cards consistently
- New backend endpoint: `GET /api/head/pending-stores?period=daily|monthly`
- Updated `GET /api/head/submissions` to accept `period` param
- Updated `GET /api/head/analytics` to use `build_date_filter` for BSON+string date compatibility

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
