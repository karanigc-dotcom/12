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
- Code Quality Refactoring Rounds 1-11

### Code Quality Round 11 (April 2026)
- **Component Splitting**: Split `AttendanceAnalytics.js` (686 lines) into 7 sub-components under `components/admin/attendance/`: constants, AttendanceFilters, AttendanceSummaryCards, AttendanceCharts, AttendanceDailyLog, PromoterDrilldown, AttendanceStoreView
- **Python Refactoring**: `ai_assistant.py:execute_intent()` refactored from 108-line monolith into 6 handler functions + dispatch table (`_handle_task_compliance`, `_handle_mobile_audit`, `_handle_promoter_absence`, `_handle_store_visit`, `_handle_sales_summary`, `_handle_promoter_incentive`)
- **Python Refactoring**: `admin_bulk.py:_process_store_update_row()` split into `_resolve_update_roles()` and `_parse_coordinates()` helpers
- **Performance**: Added `useMemo` for `sortedBrandStats` in AttendanceAnalytics, `timeline` in ManagerLeads, `pendingSubmissions` in HeadDashboard
- **Test Files**: Replaced `is`/`is not` with `==`/`!=` across 15 test files (44 lines) for strict CI/CD compliance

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
