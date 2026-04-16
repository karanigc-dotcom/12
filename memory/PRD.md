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
- Code Quality Refactoring Rounds 1-10

### Code Quality Round 10 (April 2026)
- **Security**: Removed hardcoded credentials from test_attendance_analytics.py → env vars with fallbacks
- **React Key Props**: Fixed index-as-key in AttendanceAnalytics chart Cell components → storeId/brand keys
- **Inline Objects**: Extracted 6 chart constants (CHART_MARGIN, TICK_SM, TICK_XS, TOOLTIP_STYLE, CHART_MARGIN_STORE, BAR_RADIUS)
- **Python Refactoring**: `bulk_upload_incentive_rules` (CC:35, 91L) split into `_parse_incentive_row`, `_build_slab_entry`, `_insert_per_unit_rules`, `_insert_slab_rules`
- **DB Indexes**: Added 3 new indexes for `promoter_attendance` (storeId+date, date+brand, date)

## Pending / Backlog
### P1 - Upcoming
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking
- PDF export for MIS reports

### P2
- Advanced Analytics (trend analysis, predictive insights)
- Auto-email digest for scheduled PDF reports

### P3 - Future
- Customer Communication (WhatsApp/SMS)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording
