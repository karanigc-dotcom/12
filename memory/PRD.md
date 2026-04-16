# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts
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
- AI CRM Module, Voice Notes, Daily Task Tracker, Lead Excel Export
- Code Quality Refactoring Rounds 1-9

### Attendance Analytics Module (April 2026)
**Rebuilt Promoter Dashboard into full BI-style Attendance Analytics:**
- **4-Tab Interface**: Today (snapshot) | Analytics (charts+trend) | Promoters (drilldown) | Stores (grid)
- **Date Range Filtering**: Today, Yesterday, Last 7 Days, Last 30 Days, Custom Range
- **Multi-Level Filters**: Brand, Store, Status (Present/Absent/Week Off)
- **Charts**: Attendance trend (line), Brand-wise % (bar), Store-wise % (horizontal bar) — powered by Recharts
- **Promoter Drilldown**: Search → Calendar heatmap, Present/Absent/WeekOff days, attendance %, last seen
- **Store View**: Daily attendance grid per promoter, per-day status badges, daily summary chart
- **Daily Log Table**: Paginated, sortable, filterable (Date, Promoter, Brand, Store, Category, Status, Time In, Marked By)
- **Export**: Excel export with all filters applied, PDF export
- **Backend**: 6 new endpoints per role (admin/power/head) × analytics, daily-log, promoter-drilldown, store-view, export-excel, promoter-search
- **Time In Fix**: Added fallback — derives timeIn from markedAt ISO timestamp when timeIn field is blank
- **Mobile Audit Fix**: Re-upload now replaces previous data (delete_many before insert_many), in-file IMEI dedup

### New Backend Endpoints
- `GET /{role}/attendance-analytics` — Date-range aggregated analytics
- `GET /{role}/attendance-daily-log` — Paginated daily attendance log
- `GET /{role}/attendance-promoter/{id}` — Individual promoter drilldown
- `GET /{role}/attendance-store/{id}` — Store daily grid view
- `GET /{role}/attendance-export-excel` — Excel export
- `GET /{role}/promoter-search` — Promoter name search for filters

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
