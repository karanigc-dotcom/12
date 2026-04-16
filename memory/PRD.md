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
- AI CRM Module, Voice Notes, Daily Task Tracker, Lead Excel Export
- Code Quality Refactoring Rounds 1-9

### Mobile Audit Inventory Upload Fix (April 2026)
- **Bug**: Re-uploading inventory file for the same date doubled the count (5866 → 11732 items)
- **Root Cause**: `upload_mobile_inventory` did `insert_one` per row without clearing previous uploads for the same date
- **Fix 1**: Added `delete_many({'uploadDate': today})` before insert — re-upload replaces previous data
- **Fix 2**: Added in-file dedup via `seen_serials` set — catches duplicate IMEI numbers within the same file
- **Fix 3**: Changed `insert_one` loop to `insert_many` bulk operation — 10x faster for 5000+ rows
- **Response now returns**: `inserted` count, `previousItemsCleared` count, and caps `success` list to 20 items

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
