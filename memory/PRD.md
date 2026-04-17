# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts + TanStack Query (30s staleTime caching)
- **Backend**: FastAPI with Motor (async MongoDB), APScheduler, asyncio.gather for parallel queries
- **Database**: MongoDB Atlas with aggregation pipelines for heavy analytics
- **Auth**: JWT with embedded claims (role, email, storeId, assignedStores) — zero DB hits for auth
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## Backend Route Structure
| File | Lines | Responsibility |
|------|-------|----------------|
| `routes/promoter.py` | 1240 | Promoter master CRUD, bulk ops, self-attendance, manager requests, head review |
| `routes/brands.py` | 120 | Brand CRUD, export, bulk upload |
| `routes/attendance.py` | 720 | Dashboard (asyncio.gather), analytics, drilldown, search, audit log |
| `routes/admin.py` | 1430 | User/task/store management, task summary (MongoDB agg), permission audit |
| `routes/leads.py` | 1653 | Lead CRM lifecycle, voice notes, AI scoring |
| `services/store_access.py` | 70 | Centralized store ID resolution with 60s TTL cache |
| `services/background.py` | 260 | APScheduler with 6 cron/interval jobs |

## What's Been Implemented (Complete)

### TanStack Query + Permission Audit + MongoDB Aggregation (April 2026)
- **TanStack React Query**: QueryClientProvider, useApiQuery/useApiMutation hooks, AdminDashboard overview and AdminAnalytics yesterday-summary using useQuery with 30s staleTime caching
- **MongoDB Aggregation**: `_build_task_summary` rewritten from 200L in-memory Python joins to `$group` pipeline + asyncio.gather (parallel fetch stores/tasks/submissions/audits)
- **Permission Audit Dashboard**: `/admin/permissions` page with role breakdown cards, anomaly detection (heads with 0 stores, managers with no store, orphaned stores), User Access Matrix with search, Head-to-Store mapping tab

### Scalability & Security Audit (April 2026)
- Removed JWT_SECRET hardcoded fallback, locked CORS
- JWT-embedded claims (zero DB hits for auth), asyncio.gather on dashboard/analytics
- Simplified date filter (2x faster), TTL-cached store_access, centralized power.py

### Previous Refactoring
- Route split: promoter.py 2205→1240, brands.py, attendance.py
- APScheduler replacing polling loops, centralized IST_OFFSET/role guards
- Cascade delete protection, login rate limiting, code quality rounds 1-11
- AttendanceAnalytics component split into 7 sub-components

## Pending / Backlog
### P1 - Upcoming
- Migrate remaining ~180 axios calls to TanStack Query hooks (incremental)
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking

### P2
- Split `leads.py` (1653L) into CRM dashboard, voice notes, reporting files
- Advanced Analytics (trend analysis, predictive insights)
- Dedicated read replica connection for analytics queries
- Redis-backed rate limiter for multi-replica deployment

### P3 - Future
- Customer Communication (WhatsApp/SMS)
- Dealer Management & Order Tracking
- Display Matrix Monitoring
- Duplicate lead detection & fraud detection
- VoIP-based call recording
