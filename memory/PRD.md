# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts + TanStack Query (30s staleTime caching, shared cache keys)
- **Backend**: FastAPI with Motor (async MongoDB), APScheduler, asyncio.gather for parallel queries
- **Database**: MongoDB Atlas with aggregation pipelines for heavy analytics
- **Auth**: JWT with embedded claims (role, email, storeId, assignedStores) — zero DB hits for auth
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA (Push API), Web Push (VAPID)

## Frontend Data Layer
| Hook | Purpose |
|------|---------|
| `useFetch(key, path, opts)` | Cached GET query with TanStack Query |
| `useFetchParams(key, path, params, opts)` | GET with auto-filtered query params |
| `useApiQuery` / `useApiMutation` | Lower-level TanStack wrappers |

**Migration Status**: 44 queries migrated to TanStack Query across 15 files. 76 mutations kept as direct axios (intentional — complex toast/dialog flows). Shared cache keys: `['admin','stores']`, `['admin','brands']`, `['admin','users']` — fetched once, shared across PromoterMaster, StoresManagement, NewsflashAdmin, etc.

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

## Pending / Backlog
### P1 - Upcoming
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter) for background location tracking

### P2
- Migrate remaining ~111 event-driven axios.get calls to useQuery where beneficial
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
