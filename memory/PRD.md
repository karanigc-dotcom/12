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
- Issue 1: Submissions now filtered by period (daily/monthly) to match analytics
- Issue 2: Analytics cards synced with submission list
- Issue 3: "Stores Pending Submission" section shows missing stores
- Issue 5: Date+time displayed on every submission card
- Issue 6: Monthly/daily toggle updates both submissions and analytics consistently
- New endpoint: `GET /api/head/pending-stores?period=daily|monthly`
- Fixed Daily/Monthly toggle re-render loop in HeadDashboard.js

### Power User CRM Module (April 2026)
- New `GET /api/leads/dashboard/power` endpoint with head/store/promoter/date filters
- Power user added to `ALL_LEAD_ROLES` for lead list and detail access
- `GET /api/leads/list` scoped to power user's visible stores
- `GET /api/leads/report/summary` scoped to power user's visible stores
- `GET /api/leads/filter-options` scoped to assigned heads + their stores only
- New `PowerLeads.js` component with:
  - Summary cards (Hot Leads, Overdue, Stores)
  - Retail Head Performance table (head-level aggregation)
  - Store Performance section (expandable store rows with lead details)
  - Filter dropdowns (Retail Head, Store, Promoter, Date range)
- Added "CRM Leads" nav item to Power User dashboard at `/power/leads`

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
