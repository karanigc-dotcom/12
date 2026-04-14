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
- Granular Reporting Filters, Promoter-wise Closures
- Power User CRM Module (scoped dashboard, lead list, reports, filters)
- Retail Head Submissions View Fixes (period sync, pending stores, date+time)
- Code Quality Refactoring Rounds 1-3

### Voice Note Feature (April 2026)
- **POST /api/leads/voice-note-upload/{lead_id}** — accepts audio blob from browser mic
- **OpenAI Whisper** transcribes audio to text
- **GPT-4o** extracts insights: summary, sentiment, action items, follow-up date, status suggestion
- Auto-updates lead status and follow-up date if AI recommends
- Saves transcript + AI insights to lead timeline
- **VoiceNoteRecorder component** with tap-to-record (MediaRecorder API), processing state, result display
- Available in Manager Lead Detail, CRM LeadDetailDrawer, and Promoter Lead Detail
- Timeline shows voice notes with green border + Mic icon + transcript preview
- Role-restricted: managers and promoters only (403 for admin/head/crm)

### Code Quality Fixes (April 2026 — Round 3)
- Hardcoded test secrets → env-based test_config.py + conftest.py
- Empty catch blocks → console.error with context (4 files)
- Hook deps → eslint-disable comments for stable-ref callbacks (4 dashboards + push hook)
- Type hints → admin.py, admin_bulk.py key functions
- Backend refactor → extracted _update_original_audit_on_approve helper

### Voice Notes Dashboard (April 2026)
- **GET /api/leads/voice-notes-dashboard** — aggregates voice note sentiment, trends, action items, recent notes
- Role-scoped: Admin sees all, Power User/Head scoped to assigned stores, Manager scoped to own store
- Supports filters: date_from, date_to, store_id, retail_head_id
- **Admin**: Sidebar nav link at /admin/voice-notes with retail head + store filters
- **Power User**: Top nav link at /power/voice-notes with retail head + store filters
- **Retail Head**: Tab toggle in HeadLeads (Leads / Voice Notes) with store filter
- **Store Manager**: Tab toggle in ManagerLeads (Today Actions / All Leads / Voice Notes)
- Dashboard shows: 4 summary cards, sentiment trend bar chart, top action items, recent voice notes list

### Promoter Lead Visibility Bug Fix (April 2026)
- **Root Cause:** `forward_to_promoter` stored `promoter.id` (promoters collection) as `assignedPromoterId`, but promoter queries used `current_user.id` (users collection) — two different IDs
- **Fix:** Added `_resolve_promoter_id()` helper mapping `user.id` → `promoter.id` via `promoters.userId` field
- **5 endpoints fixed:** list_leads, get_lead_detail, update_lead, return_to_manager, promoter_lead_dashboard

### Production Submissions & Analytics Deep Fix (April 2026)
- **Bug 1 — Images missing:** `all-submissions` endpoint excluded `images` field via `{'images': 0}`. Fixed to return `imageCount`, `thumbnail`, and first 3 images for grid preview
- **Bug 2 — Analytics blank:** `build_date_filter` returns `{$or: [...]}` which was spread via `**` into queries. In production MongoDB this creates invalid combinations. Fixed ALL aggregation `$match` stages in admin.py and head.py to use proper `{'$and': [date_filter, other_conditions]}` instead of `{**date_filter, **other}`
- **Bug 3 — Missing fields:** Added `onTimeCount`, `lateCount`, `notSubmittedCount` to analytics response. Added `onTimeSubmissions`, `pendingReviews` to store summary
- **Bug 4 — Date format robustness:** Enhanced `build_date_filter` to also match ISO datetime strings (`2026-04-12T10:30:00Z`)
- Fixed 8 instances of `**date_filter` spread in head.py and admin.py

### Code Quality Fixes Round 6 (April 2026)
- Fixed last 2 hook dependency warnings: ManagerDashboard timer, usePushNotifications checkSubscription
- Removed unused `StreamingResponse` import in admin.py
- Fixed 7+ `is True`/`is False` test comparisons to `==` across 5 test files
- Extracted nested ternaries: PromoterDashboard pctColor, IncentiveManagement PRICE_LABELS, LeadDetailDrawer TIMELINE_BORDERS, ManagerIncentives STATUS_COLORS, PromoterLeads EMPTY_MESSAGES + display lookup
- Added useMemo: UsersManagement headUsers, VisitReports filteredHeads
- Added Python type hints: head.py get_head_task_ids, audit.py generate_mobile_audit_tasks
- Component splitting: StoresManagement 391->150L (StoreFormDialog), MobileAuditTask 413->173L (AuditPhotoDialog), PowerLeads 377->163L (HeadBreakdownTable+StorePerformanceRow+StoreLeadRow)

### Code Quality Fixes Round 5 (April 2026)
- Fixed remaining hook dependency warnings: AdminVoiceNotes, PowerVoiceNotes, PromoterDashboard fetchToday, PowerUserDashboard fetchStats
- Refactored `daily_tracker()` 127L→10L route + 5 extracted helpers. Power user reuses same helpers.
- Extracted nested ternaries to lookup maps: LeadDetailDrawer, HeadMobileAudit, VisitReports, ManagerLeads
- Extracted inline arrays: AnalyticsCharts BAR_RADIUS constant
- Component splitting: AdminSubmissions 336→203L (extracted SubmissionDetailDialog), HeadMobileAudit 397→118L (extracted AuditStoreCard + AuditImageDialog)
- Added Python type hints: `_update_original_audit_on_approve`, `require_lead_access`, `require_crm`

### Daily Task Tracker (April 2026)
- New dedicated sidebar page for Admin and Power User
- Shows ALL head types (Retail Head, Head Mobile, Accounts Head, Marketing Head) — not just retail
- Tracks submissions at store level (tasks submitted per store vs expected), mobile audit status, attendance confirmation
- Fixed: submissions now correctly use `storeManagerId` field (was querying wrong `userId` field)
- Shows pending store manager names as red badges
- Click-to-expand store-level details with per-store task count, audit/attendance dots

### Lead Excel Export (April 2026)
- `GET /api/leads/export-excel` — Exports all leads as Excel with 15 columns (role-scoped, supports status/priority/store filters). Color-coded status & priority cells.
- `GET /api/leads/export-report-excel` — Exports lead report as 3-sheet Excel (Summary, By Store, By Promoter) with contacted%/won% metrics. Supports head/store/promoter/date filters.
- Export buttons added to: CRM Dashboard (Admin), Lead Reports (Admin/CRM), Head Leads, Power User Leads

### Promoter Visibility Bug Fix (April 2026)
- **Root Cause:** Production data stored promoter status as `'active'` (lowercase) but all queries used `'Active'` (uppercase) — case mismatch returned 0 results
- **Fix:** Added `ACTIVE_STATUS` constant using case-insensitive regex. Applied to 7 read queries across `promoter.py`: manager store-promoters, head promoters-for-verification, head promoters list, promoter dashboard, promoter detail list
- Also fixed frontend status badge comparison in PromoterMaster.js to be case-insensitive

### Manager Mobile Audit Declutter (April 2026)
- Verified audit items (green/AI-verified/manually approved) are hidden from the manager's mobile audit card
- When ALL mobiles are verified, shows a compact "Daily Mobile Audit Complete" card instead of the full list
- When partially verified, only shows items still needing action, with a verified count badge in the header

### Code Quality Fixes Round 4 (April 2026)
- Fixed empty catch blocks in HeadLeads, LeadReporting, CrmDashboardView (added error logging)
- Added eslint-disable for stable-ref hook deps in HeadDashboard, PromoterInchargeDashboard
- Fixed array index as key in VoiceNotesDashboard (used unique IDs)
- Extracted inline allowedRoles arrays to constants in App.js (prevents re-renders)
- Extracted nested ternaries to lookup maps (TIMELINE_BORDERS) in ManagerLeads, PromoterLeads
- Removed unnecessary try/catch re-throw in usePushNotifications
- Created dev-only logger utility (`devLog`) and replaced 53 console.debug calls across 35 files
- Extracted inline Tooltip styles and date formatters to constants in AnalyticsCharts.js
- Extracted 5 inline column array definitions to module-level constants in PromoterDashboard.js
- Refactored `_parse_header_columns` in admin_bulk.py — flattened nested conditionals with pattern dict
- Refactored `sap_push_inventory` in admin.py — extracted `_parse_sap_item` helper
- Added Python type hints to 15+ functions: admin.py helpers, admin_bulk.py helpers, leads.py helpers
- Component splitting: DetailedAnalytics 484→225L, FailedAuditResolutions 449→158L, QuickReview 412→189L (extracted AuditStatsPanel, StoreSummaryTable, AuditReviewDialog, RatingPickerOverlay, ReviewActionBar)

### Contacted Leads Feature (April 2026)
- **Manager/Promoter Tabs:** Added "Contacted" tab showing leads moved past "New" status (not closed). Today Actions now only shows New hot leads + any non-closed leads with follow-up due today
- **Backend:** All dashboards (CRM, Manager, Promoter, Head, Power) and Report Summary now return `contacted`, `contactedRate` fields
- **Reporting:** Head/Power/Admin CRM dashboards show Total / Contacted (%) / Won (%) summary cards. Store and Promoter tables include Contacted and Contacted% columns

## Pending / Backlog
### P1 - Upcoming
- PDF export for MIS reports
- Native mobile app (React Native/Flutter) for background location tracking
- Multi-language support (Hindi/regional)

### P2
- Advanced Analytics (trend analysis, predictive insights)
- Auto-email digest for scheduled PDF reports

### P3 - Future
- Customer Communication (WhatsApp/SMS for billing/lead notifications)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording (Twilio/Exotel integration for automatic recording)
