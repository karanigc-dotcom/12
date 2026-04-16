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
- Task management, Store management, Submission workflow
- AI-powered mobile IMEI verification (GPT-4o OCR)
- Store Visit module, Hourly location tracking & push notifications
- SAP B1 HANA push integration, Promoter module, Incentive engine, Bulk upload
- PWA, AI Retail Assistant chatbot, Newsflash alerts
- AI CRM Module, Voice Notes, Daily Task Tracker, Lead Excel Export
- Code Quality Refactoring Rounds 1-9

### Attendance Analytics Module (April 2026)
- 4-Tab Interface: Today | Analytics | Promoters | Stores
- Date Range Filtering, Multi-Level Filters, Charts (Recharts)
- Promoter Drilldown (calendar heatmap), Store View (daily grid)
- Daily Log Table (paginated), Excel/PDF Export
- 18 new backend endpoints (6 per role)
- Time In Fix: fallback to markedAt timestamp
- Mobile Audit Fix: re-upload replaces previous data

### Daily Attendance Summary Notification (April 2026)
- **Schedule**: 9:00 AM IST daily (background task)
- **Recipients**: All admins, power users, and retail heads (all types)
- **Content**: Yesterday's Present/Absent/WeekOff counts, attendance %, 7-day avg comparison, trend indicator, top 3 absent stores
- **Delivery**: Web Push notification via existing VAPID infrastructure
- **History**: Summaries stored in `attendance_summaries` collection for audit
- **Admin API**: `GET /api/admin/attendance-summary-history` to view past summaries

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
